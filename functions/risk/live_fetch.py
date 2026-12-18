"""Shared live-fetch helper, factored out of risk_lookup_adapter.py and
lambda_handler.py (code review flagged the duplicated WAQI/OWM-wrapping
logic between them -- this is the single copy both now use).

Fail-open by design: a missing env var or a provider outage returns None
fields with a note, never an exception -- callers (the triage agent's tool,
the proactive check-in, the Lambda handler) all need "no evidence of
elevated risk" on failure, never a crash.
"""
from __future__ import annotations

import os
from typing import Optional

from risk_clients import RiskDataUnavailable, fetch_aqi, fetch_weather


def fetch_live(lat: float, lon: float, waqi_token: Optional[str] = None, owm_api_key: Optional[str] = None) -> dict:
    """waqi_token/owm_api_key default to the WAQI_TOKEN/OWM_API_KEY env vars
    (read at call time, not import time, so tests can monkeypatch env vars
    freely without reloading this module)."""
    waqi_token = waqi_token if waqi_token is not None else os.environ.get("WAQI_TOKEN")
    owm_api_key = owm_api_key if owm_api_key is not None else os.environ.get("OWM_API_KEY")

    aqi = None
    temp_min_c = None
    notes: list[str] = []

    if waqi_token:
        try:
            aqi = fetch_aqi(lat, lon, token=waqi_token)
        except RiskDataUnavailable as exc:
            notes.append(f"AQI unavailable: {exc}")
    else:
        notes.append("WAQI_TOKEN not set; aqi is None")

    if owm_api_key:
        try:
            temp_min_c = fetch_weather(lat, lon, api_key=owm_api_key)["temp_min_c"]
        except RiskDataUnavailable as exc:
            notes.append(f"weather unavailable: {exc}")
    else:
        notes.append("OWM_API_KEY not set; temp_min_c is None")

    return {"aqi": aqi, "temp_min_c": temp_min_c, "note": "; ".join(notes)}
