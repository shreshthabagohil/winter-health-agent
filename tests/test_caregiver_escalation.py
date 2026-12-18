import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "escalation"))

from caregiver_escalation import (  # noqa: E402
    ESANJEEVANI_OPD_URL,
    handle_amber_escalation,
    handle_red_escalation,
)

PATIENT = {
    "name": "Dadaji",
    "phone": "+919000000001",
    "caregivers": ["+919000000002", "+919000000003"],
}

CAREGIVER_LINKS = {
    "+919000000002": {"relation": "son", "notify_prefs": {"amber": True, "red": True}},
    "+919000000003": {"relation": "daughter", "notify_prefs": {"amber": False, "red": False}},
}

EVENT = {
    "tier": "AMBER",
    "final_tier": "AMBER",
    "reason": "possible winter chest infection",
    "caregiver_brief": "Dadaji has a cough and mild fever; advised rest and fluids.",
    "matched_rule_ids": ["RESP-A1"],
}


def test_amber_notifies_only_authorized_caregivers_with_opd_link():
    sent = []

    def notify_fn(phone, text):
        sent.append((phone, text))
        return {"sent": True}

    results = handle_amber_escalation(PATIENT, EVENT, CAREGIVER_LINKS, notify_fn)

    phones = {phone for phone, _ in sent}
    assert phones == {"+919000000002"}  # daughter's link has amber=False
    assert len(results) == 1
    assert ESANJEEVANI_OPD_URL in sent[0][1]
    assert "possible winter chest infection" in sent[0][1] or "RESP-A1" in sent[0][1]


def test_amber_with_no_authorized_caregivers_notifies_nobody():
    links = {"+919000000003": {"notify_prefs": {"amber": False, "red": False}}}
    sent = []
    results = handle_amber_escalation(
        PATIENT, EVENT, links, lambda phone, text: sent.append((phone, text)) or {"sent": True}
    )

    assert sent == []
    assert results == []


def test_red_dials_mock_108_and_alerts_even_opted_out_caregiver():
    sent = []

    def notify_fn(phone, text):
        sent.append((phone, text))
        return {"sent": True}

    red_event = {**EVENT, "tier": "RED", "final_tier": "RED", "reason": "crushing chest pain"}
    result = handle_red_escalation(
        PATIENT, red_event, CAREGIVER_LINKS, notify_fn, location="22.3039,70.8022"
    )

    assert result["dial"]["simulated"] is True
    assert result["dial"]["location"] == "22.3039,70.8022"

    phones = {phone for phone, _ in sent}
    # RED is never opt-out: the daughter (notify_prefs.red=False) still gets it
    assert phones == {"+919000000002", "+919000000003"}
    assert any("URGENT" in text for _, text in sent)
    assert any("22.3039,70.8022" in text for _, text in sent)


def test_red_with_no_caregivers_at_all_still_dials_and_never_crashes():
    patient_with_no_caregivers = {"name": "Dadaji", "phone": "+919000000001"}  # no "caregivers" key
    red_event = {**EVENT, "tier": "RED", "final_tier": "RED", "reason": "crushing chest pain"}

    result = handle_red_escalation(
        patient_with_no_caregivers, red_event, {}, lambda phone, text: {"sent": True}
    )

    assert result["dial"]["simulated"] is True
    assert result["caregiver_alerts"] == []
