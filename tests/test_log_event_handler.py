import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "workflow"))

from log_event_handler import build_event_item  # noqa: E402


def test_build_event_item_shapes_schema_correctly():
    item = build_event_item(
        symptom_text="cough and fever",
        entities={"symptom": "cough"},
        rules_tier="AMBER",
        llm_tier="AMBER",
        final_tier="AMBER",
        action="notify_caregiver",
        reply_summary="Please rest and monitor your fever.",
    )
    assert item["transcript"] == "cough and fever"
    assert item["final_tier"] == "AMBER"
    assert item["entities"] == {"symptom": "cough"}


def test_build_event_item_defaults_entities_to_empty_dict():
    item = build_event_item(
        symptom_text="x",
        entities=None,
        rules_tier="GREEN",
        llm_tier="GREEN",
        final_tier="GREEN",
        action="self_care",
        reply_summary="",
    )
    assert item["entities"] == {}
