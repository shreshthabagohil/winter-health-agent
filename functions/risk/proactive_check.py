"""Proactive risk check-in (T2.4): decides whether a patient should get a
preventive nudge today, given their stored profile and a risk_lookup_fn
(the same `risk_lookup_fn(city) -> dict` shape used by
functions/triage/strands_agent.py and functions/risk/risk_lookup_adapter.py).

Scope: this only *decides* whether and what to nudge about. Actually sending
it over WhatsApp (and the EventBridge 06:00/18:00 IST schedule that calls
this) are T2.2/Plumbing's job, not this module's -- see TECHNICAL.md's
Flow B and repo structure note for the thread split.
"""
from __future__ import annotations

from typing import Callable, Optional

from risk_engine import CONDITIONS, compute_all_risks, composite_summary


def check_patient_risk(profile: dict, risk_lookup_fn: Callable[[str], dict]) -> Optional[dict]:
    """profile: a PATIENT#/PROFILE item (data_layer.py) -- needs 'city' and
    optionally 'conditions' (defaults to all three if the profile omits it).
    Returns None if nothing is elevated today (send nothing); otherwise a
    dict with the elevated conditions, cited reasons, and ready nudge text."""
    risk_data = risk_lookup_fn(profile["city"])
    conditions = tuple(profile.get("conditions") or CONDITIONS)
    risks = compute_all_risks(
        aqi=risk_data.get("aqi"),
        temp_min_c=risk_data.get("temp_min_c"),
        outbreak_level=risk_data.get("outbreak_level") or "normal",
        conditions=conditions,
    )
    summary = composite_summary(risks)
    if summary["any_elevated"]:
        return {
            "conditions": summary["elevated_conditions"],
            "unknown_conditions": [],
            "reasons": summary["reasons"],
            "message": _build_nudge_message(summary),
        }
    if summary["unknown_conditions"]:
        # Live AQI/weather data was unavailable -- never stay silent and let
        # that read as "all clear" when we actually don't know.
        return {
            "conditions": [],
            "unknown_conditions": summary["unknown_conditions"],
            "reasons": [],
            "message": _build_unknown_message(summary["unknown_conditions"]),
        }
    return None


def _build_nudge_message(summary: dict) -> str:
    reasons = "; ".join(summary["reasons"])
    return f"Winter risk is elevated today ({reasons}). Please take extra care and keep an eye on symptoms."


def _build_unknown_message(unknown_conditions: list[str]) -> str:
    conditions = ", ".join(unknown_conditions)
    return (
        f"Could not check today's winter risk for: {conditions} (AQI/weather data "
        "unavailable). This is not a clean bill of health -- please check again later."
    )
