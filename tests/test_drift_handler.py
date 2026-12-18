import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "workflow"))
sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "triage"))
sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "escalation"))

from drift_handler import (  # noqa: E402
    ask_checkin_question,
    build_checkin_window,
    run_daily_checkin,
    run_daily_checkin_sweep,
)

PHONE = "+919000000001"
CAREGIVER = "+919000000002"
AUTHORIZED_LINKS = {CAREGIVER: {"notify_prefs": {"amber": True, "red": True, "daily_summary": True}}}


def _get_link_fn(links):
    return lambda caregiver_phone, patient_phone: links.get(caregiver_phone)


def _bedrock_json(daytime="none", night="no", reliever=0, activity="none", peak_flow=None):
    import json

    return lambda raw_text_input, date: json.dumps(
        {
            "daytime_symptoms": daytime,
            "night_waking": night,
            "reliever_uses_today": reliever,
            "activity_limited": activity,
            "peak_flow": peak_flow,
        }
    )


def test_build_checkin_window_fills_missing_days_as_not_received():
    checkins_by_date = {"2026-12-17": {"daytime_symptoms": "none", "night_waking": "no"}}
    window = build_checkin_window("2026-12-17", checkins_by_date)
    assert len(window) == 7
    assert window[-1].date == "2026-12-17"
    assert window[-1].received is True
    assert window[-1].daytime_symptoms == "none"
    assert all(not c.received for c in window[:-1])
    # oldest first
    assert window[0].date == "2026-12-11"


def test_no_drift_no_nudge_means_no_caregiver_notified():
    notified = []
    result = run_daily_checkin(
        phone=PHONE,
        date="2026-12-17",
        raw_text_input="feeling fine",
        call_bedrock_fn=_bedrock_json(),
        get_recent_checkins_fn=lambda phone: {},
        put_checkin_fn=lambda phone, date, item: item,
        get_caregiver_link_fn=_get_link_fn(AUTHORIZED_LINKS),
        notify_fn=lambda phone, text: notified.append(phone) or {"sent": True},
        caregiver_phones=[CAREGIVER],
    )
    assert result["combined_tier"] == "GREEN"
    assert result["nudge_caregiver"] is False
    assert notified == []


def test_reliever_double_baseline_two_days_notifies_authorized_caregiver():
    # Baseline comes from the window's first 3 days (11/12/13): median 1/day.
    # 16th and today (17th) both at >=2x that baseline -> DRIFT-A1.
    history = {
        "2026-12-11": {"reliever_uses_today": 1, "daytime_symptoms": "none", "night_waking": "no"},
        "2026-12-12": {"reliever_uses_today": 1, "daytime_symptoms": "none", "night_waking": "no"},
        "2026-12-13": {"reliever_uses_today": 1, "daytime_symptoms": "none", "night_waking": "no"},
        "2026-12-16": {"reliever_uses_today": 2, "daytime_symptoms": "none", "night_waking": "no"},
    }
    notified = []
    result = run_daily_checkin(
        phone=PHONE,
        date="2026-12-17",
        raw_text_input="used my inhaler a lot today",
        call_bedrock_fn=_bedrock_json(reliever=2),
        get_recent_checkins_fn=lambda phone: history,
        put_checkin_fn=lambda phone, date, item: item,
        get_caregiver_link_fn=_get_link_fn(AUTHORIZED_LINKS),
        notify_fn=lambda phone, text: notified.append(phone) or {"sent": True},
        caregiver_phones=[CAREGIVER],
    )
    assert "DRIFT-A1" in result["matched_rule_ids"]
    assert result["combined_tier"] == "AMBER"
    assert notified == [CAREGIVER]


def test_red_daily_rules_tier_always_wins_over_green_drift():
    result = run_daily_checkin(
        phone=PHONE,
        date="2026-12-17",
        raw_text_input="feeling fine",
        call_bedrock_fn=_bedrock_json(),
        get_recent_checkins_fn=lambda phone: {},
        put_checkin_fn=lambda phone, date, item: item,
        get_caregiver_link_fn=_get_link_fn(AUTHORIZED_LINKS),
        notify_fn=lambda phone, text: {"sent": True},
        caregiver_phones=[CAREGIVER],
        daily_rules_tier="RED",
    )
    assert result["combined_tier"] == "RED"


def test_two_missing_checkins_in_a_row_nudges_caregiver_even_with_green_tier():
    # raw_text_input=None means today's own check-in never arrived either --
    # a scheduled run finding nothing for today AND yesterday (16th) missing
    # from history -> 2 days in a row missing -> nudge, even with no drift.
    history = {
        "2026-12-14": {"reliever_uses_today": 0, "daytime_symptoms": "none", "night_waking": "no"},
    }
    notified = []
    result = run_daily_checkin(
        phone=PHONE,
        date="2026-12-17",
        raw_text_input=None,
        call_bedrock_fn=_bedrock_json(),
        get_recent_checkins_fn=lambda phone: history,
        put_checkin_fn=lambda phone, date, item: item,
        get_caregiver_link_fn=_get_link_fn(AUTHORIZED_LINKS),
        notify_fn=lambda phone, text: notified.append(phone) or {"sent": True},
        caregiver_phones=[CAREGIVER],
    )
    assert result["nudge_caregiver"] is True
    assert result["checkin"] is None
    assert notified == [CAREGIVER]


def test_unauthorized_caregiver_is_not_notified_even_on_drift():
    history = {
        "2026-12-11": {"reliever_uses_today": 1, "daytime_symptoms": "none", "night_waking": "no"},
        "2026-12-12": {"reliever_uses_today": 1, "daytime_symptoms": "none", "night_waking": "no"},
        "2026-12-13": {"reliever_uses_today": 1, "daytime_symptoms": "none", "night_waking": "no"},
        "2026-12-16": {"reliever_uses_today": 2, "daytime_symptoms": "none", "night_waking": "no"},
    }
    not_authorized = {CAREGIVER: {"notify_prefs": {"amber": False, "red": True, "daily_summary": False}}}
    notified = []
    result = run_daily_checkin(
        phone=PHONE,
        date="2026-12-17",
        raw_text_input="used my inhaler a lot today",
        call_bedrock_fn=_bedrock_json(reliever=2),
        get_recent_checkins_fn=lambda phone: history,
        put_checkin_fn=lambda phone, date, item: item,
        get_caregiver_link_fn=_get_link_fn(not_authorized),
        notify_fn=lambda phone, text: notified.append(phone) or {"sent": True},
        caregiver_phones=[CAREGIVER],
    )
    assert result["combined_tier"] == "AMBER"
    assert notified == []


def test_ask_checkin_question_sends_to_every_patient():
    sent = []
    patients = [{"phone": "+91a", "language": "en"}, {"phone": "+91b", "language": "hi"}]
    result = ask_checkin_question(
        patients,
        reply_builder_fn=lambda language, text: (language, text),
        send_fn=lambda phone, reply: sent.append((phone, reply)) or {"sent": True},
    )
    assert [r["phone"] for r in result] == ["+91a", "+91b"]
    assert sent[0][0] == "+91a" and sent[0][1][0] == "en"
    assert sent[1][1][0] == "hi"


def test_sweep_skips_patients_who_already_checked_in_today():
    patients = [{"phone": "+91a"}, {"phone": "+91b"}]
    already_answered = {"+91a"}
    swept = []

    def has_checkin_fn(phone, date):
        return phone in already_answered

    def run_daily_checkin_fn(patient, date):
        swept.append(patient["phone"])
        return {"phone": patient["phone"]}

    result = run_daily_checkin_sweep(patients, "2026-12-18", has_checkin_fn, run_daily_checkin_fn)
    assert swept == ["+91b"]
    assert len(result) == 1


def test_sweep_skips_a_patient_with_no_phone_without_crashing():
    result = run_daily_checkin_sweep(
        [{"name": "no phone"}], "2026-12-18", lambda phone, date: False, lambda patient, date: {}
    )
    assert result == []
