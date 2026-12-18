"""T2.4 test requirement (EXECUTION.md): 'Trigger the schedule manually with
a high-AQI city -> patient gets a preventive nudge; low-risk city -> nothing
sent.' This tests the decision logic only (check_patient_risk); the actual
EventBridge schedule and WhatsApp send are T2.2/Plumbing's job.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "risk"))

from proactive_check import check_patient_risk  # noqa: E402


def _risk_lookup(aqi=None, temp_min_c=None, outbreak_level="normal"):
    return lambda city: {"city": city, "aqi": aqi, "temp_min_c": temp_min_c, "outbreak_level": outbreak_level}


def test_high_aqi_city_gets_a_nudge():
    profile = {"city": "Delhi", "conditions": ["respiratory"]}
    nudge = check_patient_risk(profile, _risk_lookup(aqi=310, temp_min_c=18))
    assert nudge is not None
    assert "respiratory" in nudge["conditions"]
    assert "AQI 310" in nudge["message"]


def test_low_risk_city_gets_nothing():
    profile = {"city": "Bangalore", "conditions": ["respiratory", "cardiac", "diabetic"]}
    nudge = check_patient_risk(profile, _risk_lookup(aqi=35, temp_min_c=22, outbreak_level="normal"))
    assert nudge is None


def test_defaults_to_all_conditions_when_profile_omits_them():
    profile = {"city": "Rajkot"}  # no "conditions" key
    nudge = check_patient_risk(profile, _risk_lookup(temp_min_c=8))  # cold enough for cardiac
    assert nudge is not None
    assert "cardiac" in nudge["conditions"]


def test_message_cites_every_elevated_reason():
    profile = {"city": "Rajkot", "conditions": ["respiratory", "cardiac"]}
    nudge = check_patient_risk(profile, _risk_lookup(aqi=250, temp_min_c=8))
    assert "AQI 250" in nudge["message"]
    assert "9\u00b0C" in nudge["message"] or "8\u00b0C" in nudge["message"]


def test_data_outage_sends_honest_unknown_notice_not_silence():
    # Both live signals missing (fetch_live failure) -> must NOT silently
    # return None, which would read as "all clear" to the patient/caregiver.
    profile = {"city": "Rajkot", "conditions": ["cardiac"]}
    nudge = check_patient_risk(profile, _risk_lookup(aqi=None, temp_min_c=None))
    assert nudge is not None
    assert nudge["conditions"] == []
    assert "cardiac" in nudge["unknown_conditions"]
    assert "unavailable" in nudge["message"]
