"""Daily check-in extraction via Bedrock, into the four GINA symptom-control
domains (daytime symptoms, night waking, reliever-inhaler use, activity
limitation), adapted to a daily check-in instead of GINA's own 4-week recall.

Same fail-safe shape as bedrock_client.py: never raises, and - importantly -
never guesses "none"/"no" for an unclear or missing answer. Everything
unclear becomes "unknown" (or None for the numeric fields), because this
feeds drift_engine.detect_drift, where reading an unclear answer as "no
symptoms" could hide real worsening control. No AWS credentials exist in
this sandbox (same T0.3 gate as bedrock_client.py); `call_bedrock_fn` is
injected so this is fully testable offline.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

CHECKIN_PROMPT_PATH = Path(__file__).parent / "bedrock" / "checkin_system_prompt.txt"

VALID_SYMPTOM_LEVELS = {"none", "some", "frequent", "unknown"}
VALID_YES_NO_UNKNOWN = {"yes", "no", "unknown"}


def load_checkin_system_prompt() -> str:
    """The prompt the real Bedrock call (not yet wired - see bedrock_client.py's
    module docstring, same T0.3 gate) should send alongside the patient's
    free text, before passing the model's raw JSON text to validate_checkin_extraction."""
    return CHECKIN_PROMPT_PATH.read_text()


@dataclass
class CheckInExtraction:
    date: str
    daytime_symptoms: str
    night_waking: str
    reliever_uses_today: Optional[int]
    activity_limited: str
    peak_flow: Optional[int]
    source: str  # "llm" | "fallback_invalid_json" | "fallback_timeout"


def _unknown_fallback(date: str, source: str) -> CheckInExtraction:
    return CheckInExtraction(
        date=date,
        daytime_symptoms="unknown",
        night_waking="unknown",
        reliever_uses_today=None,
        activity_limited="unknown",
        peak_flow=None,
        source=source,
    )


def _valid_count(value, valid_set) -> str:
    # value may be any JSON type (a list/dict where a string was expected) -
    # `in` on a set needs a hashable value, so check that first rather than
    # let an unhashable value crash validation instead of failing safe.
    if not isinstance(value, str):
        return "unknown"
    return value if value in valid_set else "unknown"


def _valid_nonneg_int(value) -> Optional[int]:
    # bool is a subclass of int in Python - exclude it explicitly, or
    # True/False would silently pass as 1/0.
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def validate_checkin_extraction(raw_text: str, date: str) -> CheckInExtraction:
    """Parse + validate the model's JSON output. Always returns a safe
    CheckInExtraction - never raises, never turns an unclear answer into a
    confident "none"/"no"."""
    try:
        obj = json.loads(raw_text)
    except (json.JSONDecodeError, TypeError):
        return _unknown_fallback(date, "fallback_invalid_json")

    if not isinstance(obj, dict):
        return _unknown_fallback(date, "fallback_invalid_json")

    return CheckInExtraction(
        date=date,
        daytime_symptoms=_valid_count(obj.get("daytime_symptoms"), VALID_SYMPTOM_LEVELS),
        night_waking=_valid_count(obj.get("night_waking"), VALID_YES_NO_UNKNOWN),
        reliever_uses_today=_valid_nonneg_int(obj.get("reliever_uses_today")),
        activity_limited=_valid_count(obj.get("activity_limited"), VALID_SYMPTOM_LEVELS),
        peak_flow=_valid_nonneg_int(obj.get("peak_flow")),
        source="llm",
    )


def extract_checkin(
    raw_text_input: str,
    date: str,
    call_bedrock_fn,
    timed_out: bool = False,
) -> CheckInExtraction:
    """Orchestrates one check-in extraction call with fail-safe handling,
    same shape as bedrock_client.triage_with_bedrock."""
    if timed_out:
        return _unknown_fallback(date, "fallback_timeout")
    try:
        raw_text = call_bedrock_fn(raw_text_input=raw_text_input, date=date)
    except Exception:
        return _unknown_fallback(date, "fallback_timeout")
    return validate_checkin_extraction(raw_text, date)
