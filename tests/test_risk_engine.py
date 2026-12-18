"""Unit tests for the winter risk engine (T1.2 test requirement, EXECUTION.md):
'Unit test with recorded API responses -> expected risk levels.'

These use fixed numbers standing in for recorded WAQI/OpenWeatherMap
responses (clients.py is untested here by design -- it has no logic, only
I/O; see its own module docstring for what still needs a manual live
spot-check this sandbox could not perform).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "risk"))

from outbreak_data import load_outbreak_report, outbreak_level_for_state, state_outbreak_levels  # noqa: E402
from risk_engine import compute_all_risks, compute_condition_risk, composite_summary  # noqa: E402


# --- Respiratory ---------------------------------------------------------

def test_respiratory_elevated_on_high_aqi():
    r = compute_condition_risk("respiratory", aqi=210, temp_min_c=18, outbreak_level="normal")
    assert r.level == "elevated"
    assert any("AQI 210" in reason for reason in r.reasons)


def test_respiratory_elevated_on_cold():
    r = compute_condition_risk("respiratory", aqi=50, temp_min_c=5, outbreak_level="normal")
    assert r.level == "elevated"


def test_respiratory_elevated_on_outbreak():
    r = compute_condition_risk("respiratory", aqi=50, temp_min_c=18, outbreak_level="elevated")
    assert r.level == "elevated"


def test_respiratory_normal_when_all_clear():
    r = compute_condition_risk("respiratory", aqi=50, temp_min_c=18, outbreak_level="normal")
    assert r.level == "normal"
    assert r.reasons == []


def test_respiratory_boundary_aqi_not_elevated_at_threshold():
    r = compute_condition_risk("respiratory", aqi=200, temp_min_c=18, outbreak_level="normal")
    assert r.level == "normal"  # strictly > 200, matches TECHNICAL.md section 4


# --- Cardiac ---------------------------------------------------------------

def test_cardiac_elevated_below_12c():
    r = compute_condition_risk("cardiac", aqi=50, temp_min_c=11, outbreak_level="normal")
    assert r.level == "elevated"


def test_cardiac_normal_at_12c_boundary():
    r = compute_condition_risk("cardiac", aqi=50, temp_min_c=12, outbreak_level="normal")
    assert r.level == "normal"


def test_cardiac_ignores_aqi_and_outbreak():
    r = compute_condition_risk("cardiac", aqi=400, temp_min_c=20, outbreak_level="elevated")
    assert r.level == "normal"


# --- Diabetic (cold AND outbreak, not either alone) -------------------------

def test_diabetic_elevated_needs_cold_and_outbreak():
    r = compute_condition_risk("diabetic", aqi=50, temp_min_c=8, outbreak_level="elevated")
    assert r.level == "elevated"


def test_diabetic_normal_cold_only():
    r = compute_condition_risk("diabetic", aqi=50, temp_min_c=8, outbreak_level="normal")
    assert r.level == "normal"


def test_diabetic_normal_outbreak_only():
    r = compute_condition_risk("diabetic", aqi=50, temp_min_c=20, outbreak_level="elevated")
    assert r.level == "normal"


# --- Missing data is "unknown", never silently "elevated" or "normal" ------

def test_missing_aqi_and_temp_is_unknown_not_normal():
    r = compute_condition_risk("respiratory", aqi=None, temp_min_c=None, outbreak_level="normal")
    assert r.level == "unknown"


def test_missing_data_still_flags_elevated_if_outbreak_alone_is_enough():
    # Respiratory only needs ONE elevated signal -- an active outbreak is still
    # real evidence even if AQI/weather happen to be unavailable.
    r = compute_condition_risk("respiratory", aqi=None, temp_min_c=None, outbreak_level="elevated")
    assert r.level == "elevated"


def test_cardiac_unknown_when_temp_missing():
    r = compute_condition_risk("cardiac", aqi=50, temp_min_c=None, outbreak_level="normal")
    assert r.level == "unknown"


def test_diabetic_unknown_when_temp_missing():
    r = compute_condition_risk("diabetic", aqi=50, temp_min_c=None, outbreak_level="elevated")
    assert r.level == "unknown"


def test_respiratory_normal_not_unknown_when_only_aqi_missing():
    # One live signal missing but the other present and clear -> we do have
    # evidence, so this is a genuine "normal", not "unknown".
    r = compute_condition_risk("respiratory", aqi=None, temp_min_c=18, outbreak_level="normal")
    assert r.level == "normal"


def test_unknown_condition_raises():
    try:
        compute_condition_risk("oncology", aqi=1, temp_min_c=1, outbreak_level="normal")
        assert False, "expected ValueError"
    except ValueError:
        pass


# --- Composite roll-up -------------------------------------------------------

def test_composite_summary_collects_elevated_conditions_and_reasons():
    risks = compute_all_risks(aqi=250, temp_min_c=5, outbreak_level="elevated")
    summary = composite_summary(risks)
    assert summary["any_elevated"] is True
    assert set(summary["elevated_conditions"]) == {"respiratory", "cardiac", "diabetic"}
    assert len(summary["reasons"]) >= 3


def test_composite_summary_all_clear():
    risks = compute_all_risks(aqi=20, temp_min_c=22, outbreak_level="normal")
    summary = composite_summary(risks)
    assert summary["any_elevated"] is False
    assert summary["elevated_conditions"] == []
    assert summary["unknown_conditions"] == []
    assert summary["reasons"] == []


def test_composite_summary_flags_unknown_conditions_on_data_outage():
    risks = compute_all_risks(aqi=None, temp_min_c=None, outbreak_level="normal")
    summary = composite_summary(risks)
    assert summary["any_elevated"] is False
    # respiratory and cardiac/diabetic are all unknown with zero live signal
    assert set(summary["unknown_conditions"]) == {"respiratory", "cardiac", "diabetic"}


# --- Outbreak data (real, static, cited IDSP snapshot) ----------------------

def test_outbreak_report_loads_and_is_cited():
    report = load_outbreak_report()
    assert report["source"].startswith("ICMR/NCDC")
    assert report["entries"], "report should have real entries, not be empty"
    assert "freshness_note" in report  # honesty about data lag is mandatory


def test_outbreak_level_elevated_for_state_with_active_measles():
    report = load_outbreak_report()
    levels = state_outbreak_levels(report)
    assert levels["Uttar Pradesh"] == "elevated"  # Fatehpur + Kasganj measles, both "Under Surveillance"


def test_outbreak_level_normal_for_state_with_only_non_winter_disease():
    report = load_outbreak_report()
    levels = state_outbreak_levels(report)
    assert levels["Gujarat"] == "normal"  # Dengue + food poisoning only, no winter-relevant disease


def test_outbreak_level_unknown_state_defaults_normal():
    assert outbreak_level_for_state("Puducherry") == "normal"


# --- End-to-end: real outbreak data feeding the respiratory risk rule ------

def test_end_to_end_respiratory_risk_for_city_in_outbreak_state():
    # Nagaland (Mon district, active measles) + mild AQI/temp: outbreak alone
    # should still flip respiratory to elevated.
    level = outbreak_level_for_state("Nagaland")
    r = compute_condition_risk("respiratory", aqi=40, temp_min_c=20, outbreak_level=level)
    assert level == "elevated"
    assert r.level == "elevated"
