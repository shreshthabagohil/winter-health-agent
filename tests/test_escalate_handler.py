import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "escalation"))
sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "workflow"))

from escalate_handler import handle_escalation  # noqa: E402

PATIENT = {"name": "Dadaji", "phone": "+919000000001", "caregivers": ["+919000000002"]}
LINKS = {"+919000000002": {"notify_prefs": {"amber": True, "red": True}}}
EVENT = {"final_tier": "AMBER", "reason": "cough + fever", "caregiver_brief": "brief", "matched_rule_ids": []}


def _get_link_fn(phone, patient_phone):
    return LINKS.get(phone)


def test_amber_tier_notifies_caregiver_without_dialing():
    notified = []
    result = handle_escalation(
        "AMBER", PATIENT, EVENT, _get_link_fn, lambda phone, text: notified.append(phone) or {"sent": True}
    )
    assert notified == ["+919000000002"]
    assert "dial" not in result


def test_red_tier_dials_and_notifies():
    notified = []
    result = handle_escalation(
        "RED",
        PATIENT,
        {**EVENT, "final_tier": "RED"},
        _get_link_fn,
        lambda phone, text: notified.append(phone) or {"sent": True},
        location="22.3,70.8",
    )
    assert result["dial"]["simulated"] is True
    assert notified == ["+919000000002"]


def test_red_tier_with_no_caregivers_key_still_dials_and_never_crashes():
    patient_no_caregivers = {"name": "Dadaji", "phone": "+919000000001"}  # no "caregivers" key at all
    result = handle_escalation(
        "RED",
        patient_no_caregivers,
        {**EVENT, "final_tier": "RED"},
        lambda phone, patient_phone: None,
        lambda phone, text: {"sent": True},
    )
    assert result["dial"]["simulated"] is True
    assert result["caregiver_alerts"] == []


def test_green_tier_is_a_no_op():
    result = handle_escalation("GREEN", PATIENT, EVENT, _get_link_fn, lambda phone, text: {"sent": True})
    assert result == {"caregiver_alerts": []}
