"""Winter risk engine (T1.2): real AQI + cold + outbreak data -> a per-condition
risk score for any Indian city/pincode. Simple, explainable rule table, not ML --
matches TECHNICAL.md section 4 exactly, with cited reasons so the proactive nudge
("AQI 210 + cold morning -- use your preventer inhaler") can explain itself.

This module never calls the network itself (see risk_clients.py) and never
reads AWS (see risk_cache.py) -- it is pure and independently testable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

CONDITIONS = ("respiratory", "cardiac", "diabetic")

AQI_ELEVATED_THRESHOLD = 200  # PRD section 8 / TECHNICAL.md section 4: AQI > 200
COLD_RESPIRATORY_C = 10  # temp_min < 10ยฐC
COLD_CARDIAC_C = 12  # temp_min < 12ยฐC (early-morning cardiac risk window)


@dataclass
class ConditionRisk:
    condition: str
    level: str  # "elevated" | "normal" | "unknown"
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"condition": self.condition, "level": self.level, "reasons": self.reasons}


def _level_for(reasons: list[str], data_missing: bool) -> str:
    """Never report "normal" when we actually have no evidence either way --
    that would silently tell a vulnerable patient "all clear" when the truth
    is "we couldn't check". A live-data outage must surface as "unknown"."""
    if reasons:
        return "elevated"
    return "unknown" if data_missing else "normal"


def compute_condition_risk(
    condition: str,
    aqi: Optional[int],
    temp_min_c: Optional[float],
    outbreak_level: str,
) -> ConditionRisk:
    """outbreak_level must be 'elevated' or 'normal' (see outbreak_data.py)."""
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition: {condition!r}, expected one of {CONDITIONS}")

    reasons: list[str] = []
    data_missing = False

    if condition == "respiratory":
        if aqi is not None and aqi > AQI_ELEVATED_THRESHOLD:
            reasons.append(f"AQI {aqi} > {AQI_ELEVATED_THRESHOLD}")
        if temp_min_c is not None and temp_min_c < COLD_RESPIRATORY_C:
            reasons.append(f"overnight low {temp_min_c:.0f}\u00b0C < {COLD_RESPIRATORY_C}\u00b0C")
        if outbreak_level == "elevated":
            reasons.append("active winter-virus outbreak reported in this state (IDSP)")
        # outbreak_level always comes from the static IDSP table (never "unavailable"),
        # so this condition is only ever unknown when BOTH live signals are missing.
        data_missing = aqi is None and temp_min_c is None

    elif condition == "cardiac":
        if temp_min_c is not None and temp_min_c < COLD_CARDIAC_C:
            reasons.append(f"overnight low {temp_min_c:.0f}\u00b0C < {COLD_CARDIAC_C}\u00b0C (avoid early-morning exertion)")
        data_missing = temp_min_c is None  # cardiac's only signal is temp_min_c

    elif condition == "diabetic":
        # TECHNICAL.md section 4: "cold + outbreak (infection raises sugar)" -- both
        # must hold, since cold alone or an outbreak alone isn't the documented
        # mechanism for a diabetic patient.
        is_cold = temp_min_c is not None and temp_min_c < COLD_CARDIAC_C
        if is_cold and outbreak_level == "elevated":
            reasons.append(
                f"overnight low {temp_min_c:.0f}\u00b0C plus an active local outbreak "
                "(infection can raise blood sugar even in controlled diabetics)"
            )
        data_missing = temp_min_c is None  # can't evaluate "is it cold" without it

    return ConditionRisk(condition=condition, level=_level_for(reasons, data_missing), reasons=reasons)


def compute_all_risks(
    aqi: Optional[int],
    temp_min_c: Optional[float],
    outbreak_level: str,
    conditions: tuple[str, ...] = CONDITIONS,
) -> dict[str, ConditionRisk]:
    return {c: compute_condition_risk(c, aqi, temp_min_c, outbreak_level) for c in conditions}


def composite_summary(risks: dict[str, ConditionRisk]) -> dict:
    """Roll-up used by the proactive check-in (PRD section 4 Flow B) and caregiver
    daily brief: how many of the patient's conditions are at elevated risk
    today, plus every reason, de-duplicated, for a human-readable nudge.

    unknown_conditions lists conditions we could not assess (live data
    outage) -- callers must not treat "any_elevated: False" alone as "all
    clear" when this is non-empty; see proactive_check.py."""
    elevated = [r for r in risks.values() if r.level == "elevated"]
    unknown = [r for r in risks.values() if r.level == "unknown"]
    all_reasons: list[str] = []
    for r in risks.values():
        for reason in r.reasons:
            if reason not in all_reasons:
                all_reasons.append(reason)
    return {
        "any_elevated": bool(elevated),
        "elevated_conditions": [r.condition for r in elevated],
        "unknown_conditions": [r.condition for r in unknown],
        "reasons": all_reasons,
    }
