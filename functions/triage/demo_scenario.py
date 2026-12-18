"""A single, clearly-labelled 7-day check-in sequence for a DEMO SCENARIO
REPLAY - a scripted example for showing drift_engine.detect_drift working
end to end. This is synthetic data written for this demo. It is NOT a real
patient, NOT real check-in data, and must never be presented as either.

Scenario: a slow control-worsening week. Days 1-3 establish a baseline of
1 reliever use/day with no symptoms. From day 5 the patient needs the
reliever more and more, until days 6-7 are double the baseline two days in
a row - the DRIFT-A1 pattern this product is meant to catch before the
family calls it serious.
"""
from __future__ import annotations

from drift_engine import CheckIn

SCENARIO_LABEL = "DEMO SCENARIO REPLAY - SYNTHETIC DATA, NOT A REAL PATIENT"

SLOW_DRIFT_SCENARIO: list[CheckIn] = [
    CheckIn(date="2026-12-01", reliever_uses_today=1, night_waking="no", daytime_symptoms="none", activity_limited="none"),
    CheckIn(date="2026-12-02", reliever_uses_today=1, night_waking="no", daytime_symptoms="none", activity_limited="none"),
    CheckIn(date="2026-12-03", reliever_uses_today=1, night_waking="no", daytime_symptoms="none", activity_limited="none"),
    CheckIn(date="2026-12-04", reliever_uses_today=2, night_waking="no", daytime_symptoms="some", activity_limited="none"),
    CheckIn(date="2026-12-05", reliever_uses_today=2, night_waking="yes", daytime_symptoms="some", activity_limited="none"),
    CheckIn(date="2026-12-06", reliever_uses_today=3, night_waking="yes", daytime_symptoms="some", activity_limited="some"),
    CheckIn(date="2026-12-07", reliever_uses_today=3, night_waking="no", daytime_symptoms="frequent", activity_limited="some"),
]
