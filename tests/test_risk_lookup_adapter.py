"""Unit test for the risk_lookup_adapter that bridges T1.2 (this) to T1.4's
Strands agent tools (functions/triage/strands_agent.py's `risk_lookup_fn`
injection point). No network/API keys needed: without WAQI_TOKEN/OWM_API_KEY
set, it must still return the stub's shape with real outbreak data.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "risk"))

from risk_lookup_adapter import real_risk_lookup, real_risk_lookup_for_patient  # noqa: E402


def test_unknown_city_defaults_safely():
    result = real_risk_lookup("Timbuktu")
    assert result["city"] == "Timbuktu"
    assert result["aqi"] is None
    assert result["temp_min_c"] is None
    assert result["outbreak_level"] == "normal"


def test_known_city_without_api_keys_still_returns_real_outbreak_level(monkeypatch):
    monkeypatch.delenv("WAQI_TOKEN", raising=False)
    monkeypatch.delenv("OWM_API_KEY", raising=False)
    result = real_risk_lookup("Rajkot")
    assert result["city"] == "Rajkot"
    assert result["aqi"] is None
    assert result["temp_min_c"] is None
    assert result["outbreak_level"] in ("elevated", "normal")  # real IDSP-derived value, not fabricated
    assert "WAQI_TOKEN not set" in result["note"]
    assert "OWM_API_KEY not set" in result["note"]


def test_matches_stub_shape_from_strands_agent():
    # Keys must match functions/triage/strands_agent.py's _stub_risk_lookup
    # exactly, since it's a drop-in replacement for that callable.
    result = real_risk_lookup("Bangalore")
    assert set(result.keys()) == {"city", "aqi", "temp_min_c", "outbreak_level", "note"}


class _FakeRepo:
    def __init__(self, profile):
        self._profile = profile

    def get_profile(self, phone):
        return self._profile


def test_for_patient_unknown_phone_returns_safe_default():
    result = real_risk_lookup_for_patient(_FakeRepo(None), "+910000000000")
    assert result == {"city": None, "aqi": None, "temp_min_c": None, "outbreak_level": "normal", "note": "no profile found"}


def test_for_patient_with_no_lat_lon_degrades_gracefully():
    repo = _FakeRepo({"city": "SomeTown", "state": "Uttar Pradesh"})  # no lat/lon on this profile
    result = real_risk_lookup_for_patient(repo, "+910000000001")
    assert result["city"] == "SomeTown"
    assert result["aqi"] is None
    assert result["temp_min_c"] is None
    assert result["outbreak_level"] == "elevated"  # UP has active measles this week (see tests/test_risk_engine.py)
    assert "no lat/lon" in result["note"]


def test_for_patient_works_for_a_city_not_in_the_hardcoded_table(monkeypatch):
    # The whole point of real_risk_lookup_for_patient: no CITY_INFO lookup
    # needed, unlike real_risk_lookup(city) above.
    monkeypatch.delenv("WAQI_TOKEN", raising=False)
    monkeypatch.delenv("OWM_API_KEY", raising=False)
    repo = _FakeRepo({"city": "Nagpur", "lat": "21.1458", "lon": "79.0882", "state": "Maharashtra"})
    result = real_risk_lookup_for_patient(repo, "+910000000002")
    assert result["city"] == "Nagpur"
    assert result["outbreak_level"] == "normal"  # Maharashtra has no winter-relevant entry this week


def test_for_patient_without_state_defaults_outbreak_to_normal_and_says_so():
    repo = _FakeRepo({"city": "X", "lat": 10.0, "lon": 10.0})  # no "state" key
    result = real_risk_lookup_for_patient(repo, "+910000000003")
    assert result["outbreak_level"] == "normal"
    assert "no 'state'" in result["note"]
