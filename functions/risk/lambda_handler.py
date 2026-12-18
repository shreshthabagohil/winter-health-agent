"""Lambda entrypoint for T1.2's winter risk engine, per EXECUTION.md:
'Lambda that fetches WAQI AQI + OpenWeatherMap temp for a lat/lon, reads
data/outbreak_<week>.json, computes per-condition risk, caches 30 min in
DynamoDB.'

Wires together the pieces that were previously only library functions:
live_fetch (live AQI/weather) -> data_layer (30-min cache) -> outbreak_data
(static IDSP table) -> risk_engine (the rule table itself).

Event shape (from Step Functions, EventBridge, or a direct test invoke):
    {"city": "Rajkot", "lat": 22.3039, "lon": 70.8022, "state": "Gujarat",
     "conditions": ["respiratory"]}  # "conditions" optional, defaults to all three

Returns: {"city", "risks": {condition: {level, reasons}}, "cache_hit": bool}
"""
from __future__ import annotations

import os
from decimal import Decimal

from data_layer import PatientRepo, get_table
from live_fetch import fetch_live
from outbreak_data import outbreak_level_for_state
from risk_engine import CONDITIONS, compute_all_risks

WAQI_TOKEN = os.environ.get("WAQI_TOKEN")
OWM_API_KEY = os.environ.get("OWM_API_KEY")


def handler(event: dict, context=None, repo: PatientRepo | None = None) -> dict:
    city = event["city"]
    lat, lon, state = event["lat"], event["lon"], event["state"]
    conditions = tuple(event.get("conditions") or CONDITIONS)

    repo = repo or PatientRepo(get_table())

    cached = repo.get_risk_cache(city)
    if cached is not None:
        aqi, temp_min_c = cached.get("aqi"), cached.get("temp_min")
        cache_hit = True
    else:
        live = fetch_live(lat, lon, waqi_token=WAQI_TOKEN, owm_api_key=OWM_API_KEY)
        aqi, temp_min_c = live["aqi"], live["temp_min_c"]
        repo.put_risk_cache(
            city,
            {
                "aqi": aqi,
                # DynamoDB has no float type -- cache as Decimal, not float.
                "temp_min": Decimal(str(temp_min_c)) if temp_min_c is not None else None,
            },
        )
        cache_hit = False

    outbreak_level = outbreak_level_for_state(state)
    risks = compute_all_risks(aqi=aqi, temp_min_c=temp_min_c, outbreak_level=outbreak_level, conditions=conditions)

    return {
        "city": city,
        "cache_hit": cache_hit,
        "risks": {c: r.to_dict() for c, r in risks.items()},
    }
