"""Step Functions / scheduled hook for the Brain thread's 7-day control-trend
drift detector (functions/triage/drift_engine.py + checkin_extractor.py).
Strictly additive to, and separate from, the per-message triage workflow in
this same package (rules_handler.py etc.) -- this only runs once a day per
patient, on that day's free-text check-in, never on an inbound symptom
message.

Pipeline: extract today's check-in from free text (checkin_extractor.py,
Bedrock-backed, fails safe to "unknown" fields) -> persist it
(data_layer.put_checkin) -> build a full 7-day window with `received=False`
placeholders for any missing day (drift_engine never reads a missing day as
"stable") -> detect_drift -> combine with today's real symptom-triage tier
(RED always wins, same invariant as everywhere else in this codebase) ->
if the combined tier is above GREEN, or the drift engine says to nudge the
caregiver even with no tier change, notify every caregiver authorized for
that tier (cedar_authz.authorized_caregiver_links -- same consent gate as
escalate_handler.py, so a caregiver who opted out of amber/daily_summary
alerts still doesn't get drift ones).

Trigger (resolved with the Brain thread 2026-12-18): proactive, piggybacked
on the same 06:00/18:00 IST EventBridge Scheduler mechanism T2.4's risk
check already uses, not a second schedule and not purely reactive to an
inbound message (a reactive-only trigger can never produce today's
`received=False` placeholder, which is the whole point of `run_daily_checkin`
accepting `raw_text_input=None`). Two modes, same Lambda, same Scheduler
pattern, selected via `event["mode"]`:
  - "ask" (06:00): send every patient today's fixed check-in question.
  - "sweep" (18:00): for every patient who hasn't already answered today
    (an inbound reply handler, once T0.2 lands, would persist their
    check-in before 18:00 and this sweep leaves them alone), call
    `run_daily_checkin(raw_text_input=None)` to record the miss and let
    drift detection decide whether a 2-day-missing nudge is due.
"""
from __future__ import annotations

import sys
from datetime import date as _date, timedelta
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).parent.parent / "triage"))
sys.path.insert(0, str(Path(__file__).parent.parent / "escalation"))

from drift_engine import CheckIn, combine_with_daily_tier, detect_drift  # noqa: E402
from checkin_extractor import extract_checkin  # noqa: E402
from cedar_authz import authorized_caregiver_links  # noqa: E402

_CHECKIN_FIELDS = ("daytime_symptoms", "night_waking", "reliever_uses_today", "activity_limited", "peak_flow")


def build_checkin_window(as_of_date: str, checkins_by_date: dict[str, dict]) -> list[CheckIn]:
    """7 consecutive calendar days ending at (and including) `as_of_date`,
    oldest first. A date with no entry in `checkins_by_date` becomes a
    `received=False` placeholder, never a silently-skipped day."""
    end = _date.fromisoformat(as_of_date)
    window = []
    for offset in range(6, -1, -1):
        day = (end - timedelta(days=offset)).isoformat()
        raw = checkins_by_date.get(day)
        if raw is None:
            window.append(CheckIn(date=day, received=False))
        else:
            # Only pass fields actually present, so a field missing from an
            # older/partial item falls back to CheckIn's own "unknown"
            # default instead of becoming a literal None.
            kwargs = {k: raw[k] for k in _CHECKIN_FIELDS if k in raw}
            window.append(CheckIn(date=day, received=True, **kwargs))
    return window


def run_daily_checkin(
    phone: str,
    date: str,
    raw_text_input: Optional[str],
    call_bedrock_fn: Callable[..., str],
    get_recent_checkins_fn: Callable[[str], dict[str, dict]],
    put_checkin_fn: Callable[[str, str, dict], dict],
    get_caregiver_link_fn: Callable[[str, str], Optional[dict]],
    notify_fn: Callable[[str, str], dict],
    caregiver_phones: list[str],
    profile_baseline: Optional[float] = None,
    daily_rules_tier: str = "GREEN",
) -> dict:
    """`raw_text_input=None` means today's check-in simply never arrived --
    a scheduled run can still call this to evaluate drift/missing-checkin
    status for "today" without having anything to extract or persist; today
    then becomes its own `received=False` placeholder in the window, which
    is the only way the 2-missing-days-in-a-row nudge can ever fire (it
    can't fire on a day that *did* just check in)."""
    extraction = None
    checkins_by_date = dict(get_recent_checkins_fn(phone))
    if raw_text_input is not None:
        extraction = extract_checkin(raw_text_input, date, call_bedrock_fn)
        checkin_fields = {
            "daytime_symptoms": extraction.daytime_symptoms,
            "night_waking": extraction.night_waking,
            "reliever_uses_today": extraction.reliever_uses_today,
            "activity_limited": extraction.activity_limited,
            "peak_flow": extraction.peak_flow,
        }
        put_checkin_fn(phone, date, {**checkin_fields, "source": extraction.source})
        checkins_by_date[date] = checkin_fields

    window = build_checkin_window(date, checkins_by_date)

    drift_result = detect_drift(window, profile_baseline=profile_baseline)
    combined_tier = combine_with_daily_tier(drift_result.tier, daily_rules_tier)

    caregiver_alerts: list[str] = []
    if drift_result.nudge_caregiver or combined_tier != "GREEN":
        links = {p: get_caregiver_link_fn(p, phone) for p in caregiver_phones}
        notify_tier = combined_tier if combined_tier != "GREEN" else "AMBER"  # a nudge is worth an amber-level ping
        for caregiver_phone in authorized_caregiver_links(links, notify_tier):
            notify_fn(caregiver_phone, drift_result.caregiver_brief)
            caregiver_alerts.append(caregiver_phone)

    return {
        "checkin": extraction,
        "drift_tier": drift_result.tier,
        "matched_rule_ids": drift_result.matched_rule_ids,
        "nudge_caregiver": drift_result.nudge_caregiver,
        "combined_tier": combined_tier,
        "caregiver_alerts": caregiver_alerts,
    }


CHECKIN_QUESTION_EN = (
    "Daily check-in: how are your symptoms today? Any daytime symptoms, trouble "
    "sleeping, reliever inhaler use, or activity limits? Reply in your own words."
)


def ask_checkin_question(patients: list[dict], reply_builder_fn: Callable[[str, str], object],
                          send_fn: Callable[[str, object], dict]) -> list[dict]:
    """06:00 job: send every patient the day's fixed check-in question, in
    their own language via the same reply_dispatcher path every other
    patient-facing message uses. No drift logic here -- this only asks."""
    sent = []
    for patient in patients:
        phone = patient.get("phone")
        if not phone:
            continue
        reply = reply_builder_fn(patient.get("language", "en"), CHECKIN_QUESTION_EN)
        sent.append({"phone": phone, **send_fn(phone, reply)})
    return sent


def run_daily_checkin_sweep(
    patients: list[dict],
    as_of_date: str,
    has_checkin_fn: Callable[[str, str], bool],
    run_daily_checkin_fn: Callable[[dict, str], dict],
) -> list[dict]:
    """18:00 job: for every patient with no CHECKIN# item for `as_of_date`
    yet (an inbound reply, once built, would already have persisted one),
    run `run_daily_checkin_fn(patient, as_of_date)` -- the caller closes
    over `run_daily_checkin(raw_text_input=None, ...)` with that patient's
    real backends. Never touches a patient who already answered today."""
    results = []
    for patient in patients:
        phone = patient.get("phone")
        if not phone or has_checkin_fn(phone, as_of_date):
            continue
        results.append(run_daily_checkin_fn(patient, as_of_date))
    return results


def lambda_handler(event, context):  # pragma: no cover - thin AWS glue, needs real Bedrock/DynamoDB/WhatsApp
    import datetime

    from data_layer import PatientRepo, get_table
    from whatsapp_sender import send_patient_reply
    from reply_dispatcher import build_patient_reply, PatientReply

    repo = PatientRepo(get_table())
    mode = event.get("mode", "sweep")

    if mode == "ask":
        patients = repo.list_all_patient_profiles()
        return ask_checkin_question(
            patients,
            reply_builder_fn=build_patient_reply,
            send_fn=lambda phone, reply: send_patient_reply(phone, reply),
        )

    def call_bedrock_fn(raw_text_input: str, date: str) -> str:
        import boto3
        import checkin_extractor

        # Same T0.3 gate as bedrock_client.triage_with_bedrock: no real
        # bedrock-runtime call exists anywhere in this codebase yet (no AWS
        # access in this sandbox), so this is the one real boto3 call to
        # wire in once that access exists -- the prompt + response
        # validation (checkin_extractor.validate_checkin_extraction) are
        # already written and tested.
        system_prompt = checkin_extractor.load_checkin_system_prompt()
        client = boto3.client("bedrock-runtime")
        response = client.converse(
            modelId="anthropic.claude-sonnet-5-5-v1:0",  # placeholder -- confirm the real model ID with T0.3
            system=[{"text": system_prompt}],
            messages=[{"role": "user", "content": [{"text": raw_text_input}]}],
        )
        return response["output"]["message"]["content"][0]["text"]

    def notify_fn(caregiver_phone: str, brief: str) -> dict:
        return send_patient_reply(caregiver_phone, PatientReply(channel="text", language="en", content=brief))

    def has_checkin_fn(phone: str, date: str) -> bool:
        return date in repo.get_recent_checkins(phone, days=1)

    def run_daily_checkin_fn(patient: dict, date: str) -> dict:
        return run_daily_checkin(
            phone=patient["phone"],
            date=date,
            raw_text_input=None,
            call_bedrock_fn=call_bedrock_fn,
            get_recent_checkins_fn=repo.get_recent_checkins,
            put_checkin_fn=repo.put_checkin,
            get_caregiver_link_fn=repo.get_caregiver_link,
            notify_fn=notify_fn,
            caregiver_phones=patient.get("caregivers") or [],
            profile_baseline=None,
            daily_rules_tier="GREEN",  # no per-message tier available on a missed-day sweep
        )

    today = event.get("date") or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    patients = repo.list_all_patient_profiles()
    return run_daily_checkin_sweep(patients, today, has_checkin_fn, run_daily_checkin_fn)
