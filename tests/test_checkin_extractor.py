"""Check-in extraction fail-safe tests: noisy/invalid model output must
never crash and must never guess "none"/"no" for an unclear answer."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "triage"))

from checkin_extractor import extract_checkin, load_checkin_system_prompt, validate_checkin_extraction  # noqa: E402

GOOD_JSON = (
    '{"daytime_symptoms": "some", "night_waking": "yes", '
    '"reliever_uses_today": 3, "activity_limited": "none", "peak_flow": 350}'
)


def test_well_formed_extraction_passes_through():
    result = validate_checkin_extraction(GOOD_JSON, date="2026-12-10")
    assert result.date == "2026-12-10"
    assert result.daytime_symptoms == "some"
    assert result.night_waking == "yes"
    assert result.reliever_uses_today == 3
    assert result.activity_limited == "none"
    assert result.peak_flow == 350
    assert result.source == "llm"


def test_invalid_json_falls_back_to_all_unknown():
    for garbage in ("not json", "", "{broken", "null", "42", '["a", "list"]'):
        result = validate_checkin_extraction(garbage, date="2026-12-10")
        assert result.source == "fallback_invalid_json"
        assert result.daytime_symptoms == "unknown"
        assert result.night_waking == "unknown"
        assert result.reliever_uses_today is None
        assert result.activity_limited == "unknown"
        assert result.peak_flow is None


def test_unexpected_enum_value_falls_back_to_unknown_not_a_guess():
    # The model says something not in our allowed vocabulary - this must
    # become "unknown", never silently map to "none" (which would hide a
    # real symptom the model described in words we didn't anticipate).
    bad = (
        '{"daytime_symptoms": "a little bit sometimes", "night_waking": "maybe", '
        '"reliever_uses_today": 2, "activity_limited": "none", "peak_flow": null}'
    )
    result = validate_checkin_extraction(bad, date="2026-12-10")
    assert result.daytime_symptoms == "unknown"
    assert result.night_waking == "unknown"
    assert result.reliever_uses_today == 2
    assert result.activity_limited == "none"
    assert result.peak_flow is None


def test_unhashable_field_value_fails_safe_instead_of_crashing():
    # A list/dict where a string enum was expected must never raise -
    # same fail-safe guarantee as bedrock_client's non-string-field test.
    bad = (
        '{"daytime_symptoms": ["some", "none"], "night_waking": {"a": 1}, '
        '"reliever_uses_today": 1, "activity_limited": "none", "peak_flow": null}'
    )
    result = validate_checkin_extraction(bad, date="2026-12-10")
    assert result.daytime_symptoms == "unknown"
    assert result.night_waking == "unknown"
    assert result.reliever_uses_today == 1


def test_bool_does_not_pass_as_an_integer_count():
    # isinstance(True, int) is True in Python - must not let a stray
    # boolean silently become reliever_uses_today=1 or peak_flow=0.
    bad = '{"reliever_uses_today": true, "peak_flow": false, "daytime_symptoms": "none", "night_waking": "no", "activity_limited": "none"}'
    result = validate_checkin_extraction(bad, date="2026-12-10")
    assert result.reliever_uses_today is None
    assert result.peak_flow is None


def test_negative_count_is_rejected_as_unknown():
    bad = '{"reliever_uses_today": -1, "daytime_symptoms": "none", "night_waking": "no", "activity_limited": "none", "peak_flow": -5}'
    result = validate_checkin_extraction(bad, date="2026-12-10")
    assert result.reliever_uses_today is None
    assert result.peak_flow is None


def test_timeout_falls_back_to_unknown_never_crashes():
    result = extract_checkin("irrelevant", date="2026-12-10", call_bedrock_fn=lambda **k: "", timed_out=True)
    assert result.source == "fallback_timeout"
    assert result.daytime_symptoms == "unknown"


def test_call_exception_falls_back_to_unknown_never_crashes():
    def _raises(**kwargs):
        raise RuntimeError("boom")

    result = extract_checkin("irrelevant", date="2026-12-10", call_bedrock_fn=_raises)
    assert result.source == "fallback_timeout"
    assert result.night_waking == "unknown"


def test_float_count_is_rejected_as_unknown_not_rounded():
    # A fractional reliever-use count or peak-flow reading is not a valid
    # whole number - fail safe to unknown rather than silently round it.
    bad = '{"reliever_uses_today": 2.5, "peak_flow": 350.7, "daytime_symptoms": "none", "night_waking": "no", "activity_limited": "none"}'
    result = validate_checkin_extraction(bad, date="2026-12-10")
    assert result.reliever_uses_today is None
    assert result.peak_flow is None


def test_good_call_passes_through_to_validation():
    result = extract_checkin("irrelevant", date="2026-12-10", call_bedrock_fn=lambda **k: GOOD_JSON)
    assert result.source == "llm"
    assert result.reliever_uses_today == 3


def test_checkin_system_prompt_loads_and_mentions_unknown():
    # Whoever wires the real Bedrock call needs a real prompt to send -
    # this is it, loaded the same way bedrock_client.load_system_prompt() is.
    prompt = load_checkin_system_prompt()
    assert "unknown" in prompt.lower()
    assert len(prompt) > 100
