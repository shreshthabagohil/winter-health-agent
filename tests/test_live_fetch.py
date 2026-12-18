"""Unit tests for the shared live_fetch helper (factored out of
risk_lookup_adapter.py and lambda_handler.py during code review to remove
duplication -- this is its one copy of tests, exercised by both callers'
own tests too via mocking, but this file checks live_fetch's own contract
directly: explicit args win over env vars, and failures never raise."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "risk"))

from live_fetch import fetch_live  # noqa: E402
from risk_clients import RiskDataUnavailable  # noqa: E402


def test_explicit_tokens_are_used_over_env_vars(monkeypatch):
    monkeypatch.setenv("WAQI_TOKEN", "env-token")
    monkeypatch.setenv("OWM_API_KEY", "env-key")
    with patch("live_fetch.fetch_aqi", return_value=42) as mock_aqi, patch(
        "live_fetch.fetch_weather", return_value={"temp_min_c": 7.0}
    ):
        result = fetch_live(1.0, 2.0, waqi_token="explicit-token", owm_api_key="explicit-key")
    mock_aqi.assert_called_once_with(1.0, 2.0, token="explicit-token")
    assert result == {"aqi": 42, "temp_min_c": 7.0, "note": ""}


def test_falls_back_to_env_vars_when_not_passed_explicitly(monkeypatch):
    monkeypatch.setenv("WAQI_TOKEN", "env-token")
    monkeypatch.delenv("OWM_API_KEY", raising=False)
    with patch("live_fetch.fetch_aqi", return_value=99) as mock_aqi:
        result = fetch_live(1.0, 2.0)
    mock_aqi.assert_called_once_with(1.0, 2.0, token="env-token")
    assert result["aqi"] == 99
    assert result["temp_min_c"] is None
    assert "OWM_API_KEY not set" in result["note"]


def test_provider_exception_degrades_to_none_with_a_note():
    with patch("live_fetch.fetch_aqi", side_effect=RiskDataUnavailable("timeout")):
        result = fetch_live(1.0, 2.0, waqi_token="x", owm_api_key=None)
    assert result["aqi"] is None
    assert "AQI unavailable" in result["note"]
