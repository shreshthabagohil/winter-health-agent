import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "triage"))
sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "workflow"))

from rules_handler import RED_PATIENT_REPLY, build_rules_result  # noqa: E402


def test_red_symptom_text_sets_is_red_true():
    result = build_rules_result(
        "She had a seizure and is not responding", vitals={}, conditions=["diabetic"]
    )
    assert result["tier"] == "RED"
    assert result["is_red"] is True
    assert result["matched_rule_ids"]


def test_red_result_includes_a_fixed_patient_reply_never_model_generated():
    result = build_rules_result(
        "She had a seizure and is not responding", vitals={}, conditions=["diabetic"]
    )
    assert result["patient_reply"] == RED_PATIENT_REPLY
    assert "caregiver_brief" in result


def test_green_result_has_no_patient_reply_key_leaving_it_to_the_agent():
    result = build_rules_result("Feeling a bit tired today", vitals={}, conditions=["respiratory"])
    assert "patient_reply" not in result


def test_green_symptom_text_sets_is_red_false():
    result = build_rules_result("Feeling a bit tired today", vitals={}, conditions=["respiratory"])
    assert result["tier"] == "GREEN"
    assert result["is_red"] is False
    assert result["matched_rule_ids"] == []
