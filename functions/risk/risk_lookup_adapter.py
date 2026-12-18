"""Two risk-lookup entrypoints, both fail-open (see live_fetch.py):

- `real_risk_lookup(city)` matches the `risk_lookup_fn(city) -> dict` shape
  functions/triage/strands_agent.py's `_stub_risk_lookup` stands in for --
  a drop-in for `make_tools(risk_lookup_fn=real_risk_lookup)`. Limited to a
  small hardcoded CITY_INFO table (see below), since a bare city *name*
  mentioned in conversation has no lat/lon/state without a geocoding API
  this project doesn't have access to.

- `real_risk_lookup_for_patient(repo, patient_phone)` has no such limit: a
  known patient's PROFILE already stores lat/lon (TECHNICAL.md section3), so
  this works for any onboarded patient/city, not just the demo list --
  closing the gap PRD.md section5's "any Indian city/pincode" requirement
  leaves in the city-name-only lookup above. Add "state" to a patient's
  profile at signup (seed_data.py shows the field) to get a real
  outbreak_level too; without it this still returns aqi/temp_min_c.
"""
from __future__ import annotations

from live_fetch import fetch_live
from outbreak_data import outbreak_level_for_state

# Hackathon-scope: only the demo cities need real coordinates + state names
# wired up for the *free-text* lookup; add more here as new demo patients
# are seeded, or use real_risk_lookup_for_patient instead for any onboarded
# patient (no hardcoded list needed there).
CITY_INFO = {
    "Rajkot": {"lat": 22.3039, "lon": 70.8022, "state": "Gujarat"},
    "Bangalore": {"lat": 12.9716, "lon": 77.5946, "state": "Karnataka"},
}


def real_risk_lookup(city: str) -> dict:
    info = CITY_INFO.get(city)
    if info is None:
        return {
            "city": city,
            "aqi": None,
            "temp_min_c": None,
            "outbreak_level": "normal",
            "note": f"no known lat/lon/state for {city!r}; add it to CITY_INFO",
        }

    live = fetch_live(info["lat"], info["lon"])
    outbreak_level = outbreak_level_for_state(info["state"])

    return {
        "city": city,
        "aqi": live["aqi"],
        "temp_min_c": live["temp_min_c"],
        "outbreak_level": outbreak_level,
        "note": live["note"] or "live AQI + weather + IDSP outbreak data",
    }


def real_risk_lookup_for_patient(repo, patient_phone: str) -> dict:
    """repo: a data_layer.PatientRepo. Works for any patient the profile
    already has lat/lon for, regardless of city -- see module docstring."""
    profile = repo.get_profile(patient_phone)
    if profile is None:
        return {"city": None, "aqi": None, "temp_min_c": None, "outbreak_level": "normal", "note": "no profile found"}

    city = profile.get("city")
    lat, lon = profile.get("lat"), profile.get("lon")
    state = profile.get("state")

    if lat is None or lon is None:
        return {
            "city": city,
            "aqi": None,
            "temp_min_c": None,
            "outbreak_level": outbreak_level_for_state(state) if state else "normal",
            "note": "profile has no lat/lon; add them at signup for live AQI/weather",
        }

    live = fetch_live(float(lat), float(lon))
    outbreak_level = outbreak_level_for_state(state) if state else "normal"
    note = live["note"]
    if not state:
        note = (note + "; " if note else "") + "profile has no 'state'; outbreak_level defaults to normal"

    return {
        "city": city,
        "aqi": live["aqi"],
        "temp_min_c": live["temp_min_c"],
        "outbreak_level": outbreak_level,
        "note": note or "live AQI + weather + IDSP outbreak data",
    }
