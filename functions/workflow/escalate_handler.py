"""Step Functions state: Escalate (T2.1/TECHNICAL.md step 8 Choice branches
AMBER/RED). Fetches each caregiver's consent link, then delegates to the
already-tested caregiver_escalation (which in turn applies cedar_authz).
GREEN never reaches this state in the ASL, but is handled here as a no-op
for safety if it ever does.
"""
from __future__ import annotations

from typing import Callable, Optional

from caregiver_escalation import handle_amber_escalation, handle_red_escalation


def handle_escalation(
    tier: str,
    patient_profile: dict,
    event: dict,
    get_caregiver_link_fn: Callable[[str, str], Optional[dict]],
    notify_fn: Callable[[str, str], dict],
    location: Optional[str] = None,
    dial_fn=None,
) -> dict:
    caregiver_phones = patient_profile.get("caregivers") or []
    patient_phone = patient_profile.get("phone", "")
    links = {phone: get_caregiver_link_fn(phone, patient_phone) for phone in caregiver_phones}

    if tier == "RED":
        dial_kwargs = {} if dial_fn is None else {"dial_fn": dial_fn}
        return handle_red_escalation(
            patient_profile, event, links, notify_fn, location=location, **dial_kwargs
        )
    if tier == "AMBER":
        return {"caregiver_alerts": handle_amber_escalation(patient_profile, event, links, notify_fn)}
    return {"caregiver_alerts": []}


def lambda_handler(event, context):  # pragma: no cover - thin AWS glue (real DynamoDB/WhatsApp/Connect)
    from data_layer import PatientRepo, get_table
    from whatsapp_sender import send_patient_reply
    from reply_dispatcher import PatientReply

    repo = PatientRepo(get_table())

    def notify_fn(phone: str, text: str) -> dict:
        return send_patient_reply(phone, PatientReply(channel="text", language="en", content=text))

    return handle_escalation(
        tier=event["tier"],
        patient_profile=event["patient_profile"],
        event=event["triage_result"],
        get_caregiver_link_fn=repo.get_caregiver_link,
        notify_fn=notify_fn,
        location=event.get("location"),
    )
