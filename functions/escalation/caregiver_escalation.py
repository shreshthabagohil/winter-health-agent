"""Caregiver loop + escalation (T2.3, PRD Flow C / TECHNICAL.md step 8):

  AMBER -> caregiver brief + eSanjeevani OPD link + referral summary
  RED   -> mock 108 dial (ambulance_mock.py) + caregiver alert w/ location
           + first-aid steps stay with the patient (handled by the reply
           layer / Bedrock's patient_reply, not this module)

Only caregivers authorized for this event's tier (cedar_authz.py, mirroring
cedar/caregiver_access.cedar) are notified. `patient_profile["caregivers"]`
is the phone-number list TECHNICAL.md section 3 / seed_data.py put on the
PATIENT#/PROFILE item; `caregiver_links` is `{caregiver_phone: LINK# item}`
for those phones, as fetched via data_layer.get_caregiver_link -- fetching
is the Lambda handler's job (needs DynamoDB), kept out of this module so it
stays testable without AWS.

eSanjeevani is the real public government OPD portal (esanjeevaniopd.in);
PRD.md section 4 notes there is no real booking API, so this only deep-links
to the portal's home page plus a generated referral summary -- never claims
to book an appointment itself. Verify the URL is still live before the demo.
"""
from __future__ import annotations

from typing import Callable, Optional

from ambulance_mock import mock_dial_108
from cedar_authz import authorized_caregiver_links

ESANJEEVANI_OPD_URL = "https://esanjeevaniopd.in/"


def _build_amber_brief(patient_name: str, event: dict) -> str:
    return (
        f"Update on {patient_name}: tier AMBER. {event.get('caregiver_brief', '')} "
        f"Book a free government teleconsultation: {ESANJEEVANI_OPD_URL} "
        f"Referral summary: {_referral_summary(event)}"
    )


def _build_red_alert(patient_name: str, event: dict, location: Optional[str]) -> str:
    location_text = f" Location: {location}." if location else " Location not available."
    return (
        f"URGENT -- {patient_name} has a RED-tier alert and an ambulance has "
        f"been (simulated) dialed.{location_text} {event.get('caregiver_brief', '')} "
        f"Referral summary: {_referral_summary(event)}"
    )


def _referral_summary(event: dict) -> str:
    rule_ids = ", ".join(event.get("matched_rule_ids", [])) or "none"
    tier = event.get("final_tier", event.get("tier", "?"))
    return f"tier={tier}; matched_rules=[{rule_ids}]; reason={event.get('reason', '')}"


def handle_amber_escalation(
    patient_profile: dict,
    event: dict,
    caregiver_links: dict[str, Optional[dict]],
    notify_fn: Callable[[str, str], dict],
) -> list[dict]:
    """Notify every AMBER-authorized caregiver with a brief + OPD link."""
    authorized_phones = authorized_caregiver_links(caregiver_links, "AMBER")
    patient_name = patient_profile.get("name", "your family member")

    results = []
    for phone in authorized_phones:
        brief = _build_amber_brief(patient_name, event)
        result = notify_fn(phone, brief)
        results.append({"caregiver_phone": phone, **result})
    return results


def handle_red_escalation(
    patient_profile: dict,
    event: dict,
    caregiver_links: dict[str, Optional[dict]],
    notify_fn: Callable[[str, str], dict],
    location: Optional[str] = None,
    dial_fn=None,
    demo_number: str = "+910000000000",
) -> dict:
    """Mock-dial 108 and alert every RED-authorized caregiver (never opt-out)."""
    dial_kwargs = {"demo_number": demo_number}
    if dial_fn is not None:
        dial_kwargs["dial_fn"] = dial_fn
    dial_result = mock_dial_108(
        patient_id=patient_profile.get("phone", "unknown"),
        reason=event.get("reason", ""),
        location=location,
        **dial_kwargs,
    )

    authorized_phones = authorized_caregiver_links(caregiver_links, "RED")
    patient_name = patient_profile.get("name", "your family member")

    alert_results = []
    for phone in authorized_phones:
        alert = _build_red_alert(patient_name, event, location)
        result = notify_fn(phone, alert)
        alert_results.append({"caregiver_phone": phone, **result})

    return {"dial": dial_result, "caregiver_alerts": alert_results}
