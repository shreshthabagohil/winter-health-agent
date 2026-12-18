"""Unit tests for risk_clients.py error handling, via mocked HTTP responses
(no network, no API keys needed) -- added during code review to close a test
gap: the success path's shape is trivial, but failure handling is exactly
where a Lambda silently returning 'low risk' would be dangerous.
"""
import sys
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "risk"))

import pytest
import requests

from risk_clients import RiskDataUnavailable, fetch_aqi, fetch_weather  # noqa: E402


def _mock_response(json_body, status_ok=True):
    resp = Mock()
    resp.json.return_value = json_body
    if status_ok:
        resp.raise_for_status.return_value = None
    else:
        resp.raise_for_status.side_effect = requests.HTTPError("boom")
    return resp


# --- fetch_aqi ---------------------------------------------------------

def test_fetch_aqi_happy_path():
    with patch("risk_clients.requests.get", return_value=_mock_response({"status": "ok", "data": {"aqi": 187}})):
        assert fetch_aqi(12.9, 77.6, token="x") == 187


def test_fetch_aqi_raises_on_non_ok_status():
    with patch("risk_clients.requests.get", return_value=_mock_response({"status": "error"})):
        with pytest.raises(RiskDataUnavailable):
            fetch_aqi(12.9, 77.6, token="x")


def test_fetch_aqi_raises_on_missing_aqi_field():
    with patch("risk_clients.requests.get", return_value=_mock_response({"status": "ok", "data": {}})):
        with pytest.raises(RiskDataUnavailable):
            fetch_aqi(12.9, 77.6, token="x")


def test_fetch_aqi_raises_on_network_error():
    with patch("risk_clients.requests.get", side_effect=requests.ConnectionError("down")):
        with pytest.raises(RiskDataUnavailable):
            fetch_aqi(12.9, 77.6, token="x")


def test_fetch_aqi_raises_on_http_error_status():
    with patch("risk_clients.requests.get", return_value=_mock_response({}, status_ok=False)):
        with pytest.raises(RiskDataUnavailable):
            fetch_aqi(12.9, 77.6, token="x")


# --- fetch_weather -------------------------------------------------------

def test_fetch_weather_happy_path():
    body = {"main": {"temp": 18.5, "temp_min": 9.2}}
    with patch("risk_clients.requests.get", return_value=_mock_response(body)):
        result = fetch_weather(12.9, 77.6, api_key="x")
    assert result == {"temp_min_c": 9.2, "temp_c": 18.5}


def test_fetch_weather_raises_on_missing_main():
    with patch("risk_clients.requests.get", return_value=_mock_response({})):
        with pytest.raises(RiskDataUnavailable):
            fetch_weather(12.9, 77.6, api_key="x")


def test_fetch_weather_raises_on_network_error():
    with patch("risk_clients.requests.get", side_effect=requests.Timeout("slow")):
        with pytest.raises(RiskDataUnavailable):
            fetch_weather(12.9, 77.6, api_key="x")
