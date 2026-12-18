"""Thin HTTP clients for the two live winter-risk data sources.

WAQI (api.waqi.info) gives current AQI; OpenWeatherMap gives current + forecast
temperature (used as a proxy for "temp_min today"). Both are free-tier, real
(no simulation), per PRD.md section 8. Network calls are isolated here so engine.py
and its tests never need a real network -- see tests/test_risk_engine.py,
which replays recorded responses instead of hitting these hosts.

Not independently verified: I could not make a live call to either API from
this environment (api.waqi.info / openweathermap.org are outside this
sandbox's network allowlist, and no API tokens were available). Whoever has
AWS/API access should run scripts in this file manually once, spot-check a
couple of cities against aqicn.org, and keep the recorded JSON for tests
in sync -- per EXECUTION.md T1.2's test requirement.
"""
from __future__ import annotations

from typing import Optional

import requests

WAQI_BASE_URL = "https://api.waqi.info/feed"
OWM_BASE_URL = "https://api.openweathermap.org/data/2.5/weather"
REQUEST_TIMEOUT_S = 8


class RiskDataUnavailable(Exception):
    """Raised when a provider call fails or returns an unusable payload.
    Callers must treat this as 'unknown', never as 'low risk' (see engine.py)."""


def fetch_aqi(lat: float, lon: float, token: str) -> Optional[int]:
    """Current AQI (US EPA scale) for a lat/lon via WAQI's geo feed."""
    url = f"{WAQI_BASE_URL}/geo:{lat};{lon}/"
    try:
        resp = requests.get(url, params={"token": token}, timeout=REQUEST_TIMEOUT_S)
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        raise RiskDataUnavailable(f"WAQI request failed: {exc}") from exc

    if payload.get("status") != "ok":
        raise RiskDataUnavailable(f"WAQI returned status={payload.get('status')!r}")

    aqi = payload.get("data", {}).get("aqi")
    if not isinstance(aqi, (int, float)):
        raise RiskDataUnavailable(f"WAQI response had no numeric aqi: {payload.get('data')!r}")
    return int(aqi)


def fetch_weather(lat: float, lon: float, api_key: str) -> dict:
    """Current temp + OpenWeatherMap's `main.temp_min` for this call's moment.

    Caution for callers: on the free /weather endpoint, `main.temp_min` is
    documented as the minimum temperature observed right now at nearby
    stations (local variance), NOT tonight's forecast overnight low. It is a
    reasonable free-tier proxy, used as such in TECHNICAL.md section4, but a
    real "overnight low" needs the forecast/One Call endpoint's daily min
    instead -- swap this out before trusting "cold wave" alerts in production.
    """
    # shortcut: uses the instant main.temp_min, not a true overnight forecast
    # low; upgrade to the One Call daily endpoint before the live demo if time allows.
    try:
        resp = requests.get(
            OWM_BASE_URL,
            params={"lat": lat, "lon": lon, "appid": api_key, "units": "metric"},
            timeout=REQUEST_TIMEOUT_S,
        )
        resp.raise_for_status()
        payload = resp.json()
    except requests.RequestException as exc:
        raise RiskDataUnavailable(f"OpenWeatherMap request failed: {exc}") from exc

    main = payload.get("main")
    if not isinstance(main, dict) or "temp_min" not in main:
        raise RiskDataUnavailable(f"OpenWeatherMap response missing main.temp_min: {payload!r}")

    return {
        "temp_min_c": float(main["temp_min"]),
        "temp_c": float(main.get("temp", main["temp_min"])),
    }
