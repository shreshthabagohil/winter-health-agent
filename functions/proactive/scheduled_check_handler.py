"""EventBridge Scheduler handler (T2.4, PRD Flow B / TECHNICAL.md bottom):
06:00 and 18:00 IST -> check every patient's local winter risk -> send a
preventive nudge only if something is actually elevated today.

`run_proactive_checks` is the pure, testable core (risk decision +
reply-routing + send, all via injected functions -- see
functions/risk/proactive_check.py for the risk-elevated decision itself,
functions/reply/reply_dispatcher.py + whatsapp_sender.py for delivery).
`lambda_handler` is the thin AWS glue: load every patient profile from
DynamoDB, wire in the real risk/Polly/Translate/WhatsApp backends, and log
what was sent. A patient with nothing elevated today gets nothing sent --
EXECUTION.md T2.4's test is explicit that a low-risk city must stay silent.
"""
from __future__ import annotations

from typing import Callable

from proactive_check import check_patient_risk


def run_proactive_checks(
    patients: list[dict],
    risk_lookup_fn: Callable[[str], dict],
    reply_builder_fn: Callable[[str, str], object],
    send_fn: Callable[[str, object], dict],
) -> list[dict]:
    """`patients`: profiles with at least `phone`, `city`, `language`,
    optionally `conditions`. Returns one result per patient that actually
    got a nudge sent (patients with no elevated risk today are omitted
    entirely, not included with a "skipped" marker -- nothing to report)."""
    sent: list[dict] = []
    for patient in patients:
        nudge = check_patient_risk(patient, risk_lookup_fn)
        if nudge is None:
            continue

        reply = reply_builder_fn(patient.get("language", "en"), nudge["message"])
        result = send_fn(patient["phone"], reply)
        sent.append(
            {
                "phone": patient["phone"],
                "elevated_conditions": nudge["conditions"],
                "reasons": nudge["reasons"],
                **result,
            }
        )
    return sent


def lambda_handler(event, context):  # pragma: no cover - thin AWS glue, no sandbox AWS access
    from data_layer import PatientRepo, get_table
    from reply_dispatcher import build_patient_reply
    from risk_lookup_adapter import real_risk_lookup_for_patient
    from whatsapp_sender import send_patient_reply

    repo = PatientRepo(get_table())
    patients = repo.list_all_patient_profiles()

    def reply_builder(language: str, text: str):
        return build_patient_reply(language, text)

    def send(phone: str, reply) -> dict:
        return send_patient_reply(phone, reply)

    # real_risk_lookup (city-name -> hardcoded 2-city table) would silently
    # degrade every patient outside Rajkot/Bangalore to "no data" here --
    # real_risk_lookup_for_patient uses each patient's own stored lat/lon/
    # state instead, so this works for any onboarded patient (see
    # risk_lookup_adapter.py's module docstring).
    sent: list[dict] = []
    for patient in patients:
        def risk_lookup_fn(_city: str, _phone: str = patient["phone"]) -> dict:
            return real_risk_lookup_for_patient(repo, _phone)

        sent.extend(run_proactive_checks([patient], risk_lookup_fn, reply_builder, send))
    return sent
