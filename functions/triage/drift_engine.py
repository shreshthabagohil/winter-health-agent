"""Control-trend early-warning engine: a 7-day drift detector over daily
check-ins, separate from (and strictly additive to) the per-message
red-flag rules in triage_engine.py.

Key safety rules, same spirit as triage_engine.py / bedrock_client.py:
  - This module only ever RAISES a day's tier (via triage_engine.max_tier).
    A RED from the per-message rules always wins - see combine_with_daily_tier.
  - A missing check-in is never read as "stable". It surfaces as
    `nudge_caregiver=True`, not as evidence of no symptoms.
  - Thresholds here are a project heuristic adapted from GINA's own
    symptom-control domains, not a validated clinical score - see
    rules/drift.yaml's header comment and each rule's `source`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
from typing import Optional

import yaml

from triage_engine import max_tier

DRIFT_RULES_PATH = Path(__file__).resolve().parent.parent.parent / "rules" / "drift" / "drift.yaml"
UNKNOWN = "unknown"

# How many days in a row reliever use must be >=2x baseline (DRIFT-A1).
_RELIEVER_DOUBLE_DAYS_IN_A_ROW = 2
_RELIEVER_MULTIPLIER = 2
# Night waking anchored to the trailing N days (DRIFT-A2).
_NIGHT_WAKING_WINDOW_DAYS = 3
_NIGHT_WAKING_THRESHOLD = 2
# Missing check-in anchored to the trailing N days (DRIFT-NUDGE).
_MISSING_CHECKIN_DAYS_IN_A_ROW = 2


@dataclass
class CheckIn:
    """One day's check-in. `received=False` marks a day with no check-in at
    all (a placeholder the caller inserts for a missing date) - this is
    deliberately a different state from "answered but unclear", which the
    extractor represents as the string "unknown" / None, not as a missing
    CheckIn."""

    date: str  # "YYYY-MM-DD"
    received: bool = True
    daytime_symptoms: str = UNKNOWN  # "none" | "some" | "frequent" | "unknown"
    night_waking: str = UNKNOWN  # "yes" | "no" | "unknown"
    reliever_uses_today: Optional[int] = None  # None = unknown/not reported
    activity_limited: str = UNKNOWN  # "none" | "some" | "unknown"
    peak_flow: Optional[int] = None


@dataclass
class DriftResult:
    tier: str
    matched_rule_ids: list[str]
    nudge_caregiver: bool
    caregiver_brief: str
    baseline_reliever_uses: Optional[float]


def load_drift_rules() -> dict[str, dict]:
    data = yaml.safe_load(DRIFT_RULES_PATH.read_text())
    return {r["id"]: r for r in data["rules"]}


def _compute_baseline(checkins: list[CheckIn], profile_baseline: Optional[float]) -> Optional[float]:
    """Median of the first 3 days' known reliever use, or the patient's
    profile baseline if the first 3 days don't have enough data. Never
    guesses a baseline from nothing - returns None if neither is available,
    and the double-baseline rule simply can't fire in that case."""
    first_three_known = [
        c.reliever_uses_today
        for c in checkins[:3]
        if c.received and c.reliever_uses_today is not None
    ]
    if first_three_known:
        return median(first_three_known)
    return profile_baseline


def _check_reliever_double_baseline_2_days(checkins: list[CheckIn], baseline: Optional[float]) -> bool:
    # A baseline of 0 (or unknown) makes "at least double" meaningless (any
    # use would technically be ">= 0"), so require a positive baseline -
    # documented known limitation: a patient who never used their reliever
    # before cannot trigger this rule from reliever use alone.
    if not baseline or baseline <= 0:
        return False
    for i in range(len(checkins) - _RELIEVER_DOUBLE_DAYS_IN_A_ROW + 1):
        window = checkins[i : i + _RELIEVER_DOUBLE_DAYS_IN_A_ROW]
        if all(
            c.received and c.reliever_uses_today is not None
            and c.reliever_uses_today >= _RELIEVER_MULTIPLIER * baseline
            for c in window
        ):
            return True
    return False


def _check_night_waking_2_of_3_days(checkins: list[CheckIn]) -> bool:
    window = checkins[-_NIGHT_WAKING_WINDOW_DAYS:]
    yes_count = sum(1 for c in window if c.received and c.night_waking == "yes")
    return yes_count >= _NIGHT_WAKING_THRESHOLD


def _check_missing_checkin_2_days(checkins: list[CheckIn]) -> bool:
    window = checkins[-_MISSING_CHECKIN_DAYS_IN_A_ROW:]
    return len(window) == _MISSING_CHECKIN_DAYS_IN_A_ROW and all(not c.received for c in window)


def _build_caregiver_brief(matched_ids: list[str], nudge: bool, baseline: Optional[float]) -> str:
    parts = []
    if "DRIFT-A1" in matched_ids:
        baseline_text = f"{baseline:.0f}" if baseline else "their usual"
        parts.append(
            f"Reliever inhaler use has been about double the usual amount "
            f"(baseline ~{baseline_text}/day) for 2 days in a row - control may be worsening."
        )
    if "DRIFT-A2" in matched_ids:
        parts.append("Woken at night by symptoms on 2 of the last 3 days - control may be worsening.")
    if nudge:
        parts.append("No check-in for the last 2 days - please check in directly, status is unknown.")
    if not parts:
        return "No concerning trend in the last 7 days."
    return " ".join(parts)


def detect_drift(checkins: list[CheckIn], profile_baseline: Optional[float] = None) -> DriftResult:
    """`checkins` must be a full window of consecutive calendar days, oldest
    first, with a `received=False` placeholder for any day with no check-in -
    never just the days that happened to be answered, or the missing-days
    and windowed rules below silently see the wrong days."""
    baseline = _compute_baseline(checkins, profile_baseline)

    matched_ids = []
    if _check_reliever_double_baseline_2_days(checkins, baseline):
        matched_ids.append("DRIFT-A1")
    if _check_night_waking_2_of_3_days(checkins):
        matched_ids.append("DRIFT-A2")

    nudge = _check_missing_checkin_2_days(checkins)
    tier = "AMBER" if matched_ids else "GREEN"

    return DriftResult(
        tier=tier,
        matched_rule_ids=matched_ids,
        nudge_caregiver=nudge,
        caregiver_brief=_build_caregiver_brief(matched_ids, nudge, baseline),
        baseline_reliever_uses=baseline,
    )


def combine_with_daily_tier(drift_tier: str, daily_rules_tier: str) -> str:
    """A RED from the per-message rules (triage_engine.triage) always wins -
    drift can only raise a tier, never lower one. Reuses triage_engine's
    own max_tier rather than a second copy of the same invariant."""
    return max_tier(drift_tier, daily_rules_tier)
