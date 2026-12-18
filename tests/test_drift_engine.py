"""Golden 7-day scenarios for the control-trend drift engine (T1.x), plus
the safety invariants that must hold regardless of the data:
  - drift can only ever raise a day's tier, never lower one
  - a missing check-in is never read as "stable" (nudge, not GREEN-by-default)
  - a noisy/invalid Bedrock extraction never crashes and never guesses
    "none"/"no" for an unclear answer
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "triage"))

from drift_engine import CheckIn, combine_with_daily_tier, detect_drift, load_drift_rules  # noqa: E402
from triage_engine import TIER_ORDER  # noqa: E402


def _stable_week():
    return [
        CheckIn(date=f"2026-12-0{i}", reliever_uses_today=1, night_waking="no",
                daytime_symptoms="none", activity_limited="none")
        for i in range(1, 8)
    ]


def test_stable_week_is_green_no_nudge():
    result = detect_drift(_stable_week())
    assert result.tier == "GREEN"
    assert result.matched_rule_ids == []
    assert result.nudge_caregiver is False


def test_slow_drift_week_fires_amber_reliever_and_night_waking():
    from demo_scenario import SLOW_DRIFT_SCENARIO

    result = detect_drift(SLOW_DRIFT_SCENARIO)
    assert result.tier == "AMBER"
    assert "DRIFT-A1" in result.matched_rule_ids
    assert "DRIFT-A2" in result.matched_rule_ids
    assert result.nudge_caregiver is False
    assert "worsening" in result.caregiver_brief.lower()


def test_sudden_red_from_daily_rules_always_wins_over_drift():
    # Drift itself says GREEN (a stable week), but that day's actual
    # symptom-text triage (triage_engine.triage, not drift) came back RED -
    # the combined tier must stay RED, never be pulled down by a calm week.
    drift_result = detect_drift(_stable_week())
    assert drift_result.tier == "GREEN"
    combined = combine_with_daily_tier(drift_result.tier, "RED")
    assert combined == "RED"


def test_missed_days_trigger_nudge_not_a_false_green_or_false_amber():
    week = _stable_week()[:5] + [
        CheckIn(date="2026-12-06", received=False),
        CheckIn(date="2026-12-07", received=False),
    ]
    result = detect_drift(week)
    assert result.nudge_caregiver is True
    # Missing data must not itself manufacture a drift rule match.
    assert result.matched_rule_ids == []
    assert "unknown" in result.caregiver_brief.lower() or "check in" in result.caregiver_brief.lower()


def test_single_missed_day_does_not_nudge():
    week = _stable_week()[:6] + [CheckIn(date="2026-12-07", received=False)]
    result = detect_drift(week)
    assert result.nudge_caregiver is False


def test_noisy_extraction_feeding_into_drift_does_not_cause_false_drift():
    # A week where every check-in was garbled/unclear must not manufacture
    # a drift match out of "unknown" values - absence of data is not
    # evidence of worsening control.
    week = [
        CheckIn(date=f"2026-12-0{i}") for i in range(1, 8)  # all defaults: unknown/None
    ]
    result = detect_drift(week)
    assert result.tier == "GREEN"
    assert result.matched_rule_ids == []


def test_reliever_doubling_needs_two_consecutive_days_not_scattered():
    # Day 1 and day 2 alone, each double baseline but not consecutive with
    # each other against a later single spike day, must not fire - only a
    # genuine 2-in-a-row does. Baseline=1 from the first 3 known days.
    week = [
        CheckIn(date="2026-12-01", reliever_uses_today=1),
        CheckIn(date="2026-12-02", reliever_uses_today=1),
        CheckIn(date="2026-12-03", reliever_uses_today=1),
        CheckIn(date="2026-12-04", reliever_uses_today=2),  # single spike
        CheckIn(date="2026-12-05", reliever_uses_today=1),  # back to normal
        CheckIn(date="2026-12-06", reliever_uses_today=2),  # single spike
        CheckIn(date="2026-12-07", reliever_uses_today=1),
    ]
    result = detect_drift(week)
    assert "DRIFT-A1" not in result.matched_rule_ids


def test_baseline_falls_back_to_profile_value_when_first_three_days_missing():
    week = [
        CheckIn(date="2026-12-01", received=False),
        CheckIn(date="2026-12-02", received=False),
        CheckIn(date="2026-12-03", received=False),
        CheckIn(date="2026-12-04", reliever_uses_today=4),
        CheckIn(date="2026-12-05", reliever_uses_today=4),
        CheckIn(date="2026-12-06", reliever_uses_today=1),
        CheckIn(date="2026-12-07", reliever_uses_today=1),
    ]
    result = detect_drift(week, profile_baseline=2)
    assert result.baseline_reliever_uses == 2
    assert "DRIFT-A1" in result.matched_rule_ids  # days 4-5 are 4 >= 2*2


def test_zero_or_missing_baseline_cannot_fire_reliever_rule():
    week = [
        CheckIn(date="2026-12-01", received=False),
        CheckIn(date="2026-12-02", received=False),
        CheckIn(date="2026-12-03", received=False),
        CheckIn(date="2026-12-04", reliever_uses_today=5),
        CheckIn(date="2026-12-05", reliever_uses_today=5),
        CheckIn(date="2026-12-06", reliever_uses_today=5),
        CheckIn(date="2026-12-07", reliever_uses_today=5),
    ]
    result = detect_drift(week, profile_baseline=None)
    assert "DRIFT-A1" not in result.matched_rule_ids
    assert result.baseline_reliever_uses is None


def test_drift_tier_never_lowers_a_higher_daily_tier():
    for drift_tier in ("GREEN", "AMBER"):
        for daily_tier in ("GREEN", "AMBER", "RED"):
            combined = combine_with_daily_tier(drift_tier, daily_tier)
            assert TIER_ORDER[combined] >= TIER_ORDER[daily_tier]
            assert TIER_ORDER[combined] >= TIER_ORDER[drift_tier]


def test_demo_scenario_is_clearly_labelled_as_not_a_real_patient():
    from demo_scenario import SCENARIO_LABEL

    assert "SYNTHETIC" in SCENARIO_LABEL.upper()
    assert "NOT A REAL PATIENT" in SCENARIO_LABEL.upper()


def test_night_waking_alone_fires_without_reliever_drift():
    # Isolate DRIFT-A2 so it's provably independent of DRIFT-A1, not just
    # exercised together in the combined slow-drift scenario.
    week = [
        CheckIn(date="2026-12-01", reliever_uses_today=1, night_waking="no"),
        CheckIn(date="2026-12-02", reliever_uses_today=1, night_waking="no"),
        CheckIn(date="2026-12-03", reliever_uses_today=1, night_waking="no"),
        CheckIn(date="2026-12-04", reliever_uses_today=1, night_waking="no"),
        CheckIn(date="2026-12-05", reliever_uses_today=1, night_waking="yes"),
        CheckIn(date="2026-12-06", reliever_uses_today=1, night_waking="no"),
        CheckIn(date="2026-12-07", reliever_uses_today=1, night_waking="yes"),
    ]
    result = detect_drift(week)
    assert result.matched_rule_ids == ["DRIFT-A2"]


def test_reliever_exactly_double_baseline_fires_boundary_inclusive():
    week = [
        CheckIn(date="2026-12-01", reliever_uses_today=2),
        CheckIn(date="2026-12-02", reliever_uses_today=2),
        CheckIn(date="2026-12-03", reliever_uses_today=2),
        CheckIn(date="2026-12-04", reliever_uses_today=2),
        CheckIn(date="2026-12-05", reliever_uses_today=2),
        CheckIn(date="2026-12-06", reliever_uses_today=4),  # exactly 2x baseline
        CheckIn(date="2026-12-07", reliever_uses_today=4),  # exactly 2x baseline
    ]
    result = detect_drift(week)
    assert "DRIFT-A1" in result.matched_rule_ids


def test_reliever_just_under_double_baseline_does_not_fire():
    week = [
        CheckIn(date="2026-12-01", reliever_uses_today=2),
        CheckIn(date="2026-12-02", reliever_uses_today=2),
        CheckIn(date="2026-12-03", reliever_uses_today=2),
        CheckIn(date="2026-12-04", reliever_uses_today=2),
        CheckIn(date="2026-12-05", reliever_uses_today=2),
        CheckIn(date="2026-12-06", reliever_uses_today=3),  # just under 2x
        CheckIn(date="2026-12-07", reliever_uses_today=3),
    ]
    result = detect_drift(week)
    assert "DRIFT-A1" not in result.matched_rule_ids


def test_short_history_under_a_week_does_not_crash():
    # Real usage during a patient's first few days won't have 7 days yet -
    # the engine must still produce a safe result, not crash on a short list.
    week = [CheckIn(date="2026-12-01", reliever_uses_today=1)]
    result = detect_drift(week)
    assert result.tier == "GREEN"
    assert result.nudge_caregiver is False


def test_empty_history_does_not_crash():
    result = detect_drift([])
    assert result.tier == "GREEN"
    assert result.matched_rule_ids == []
    assert result.nudge_caregiver is False


def test_load_drift_rules_has_all_three_ids_with_source_and_heuristic_flag():
    rules = load_drift_rules()
    assert set(rules.keys()) == {"DRIFT-A1", "DRIFT-A2", "DRIFT-NUDGE"}
    for rule_id, rule in rules.items():
        assert rule.get("heuristic") is True, f"{rule_id} must be marked heuristic"
        assert rule.get("source", "").strip(), f"{rule_id} is missing a source"
