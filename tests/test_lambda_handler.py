"""Tests for the T1.2 Lambda entrypoint (functions/risk/lambda_handler.py):
cache hit/miss, live-fetch failure (missing API keys), and the real,
outbreak-derived risk the handler returns end to end.
"""
import sys
from pathlib import Path
from unittest.mock import patch

import boto3
import pytest

moto = pytest.importorskip("moto", reason="moto not installed in this sandbox")
mock_aws = moto.mock_aws

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "common"))
sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "risk"))

from data_layer import PatientRepo, get_table  # noqa: E402
import lambda_handler  # noqa: E402

TABLE_NAME = "WinterHacksTriageLambdaTest"


@pytest.fixture
def repo():
    with mock_aws():
        resource = boto3.resource("dynamodb", region_name="ap-south-1")
        resource.create_table(
            TableName=TABLE_NAME,
            KeySchema=[{"AttributeName": "PK", "KeyType": "HASH"}, {"AttributeName": "SK", "KeyType": "RANGE"}],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        yield PatientRepo(get_table(TABLE_NAME, resource=resource))


EVENT = {"city": "Rajkot", "lat": 22.3039, "lon": 70.8022, "state": "Gujarat", "conditions": ["respiratory"]}


def test_no_api_keys_still_returns_real_outbreak_derived_risk(repo):
    # No WAQI_TOKEN/OWM_API_KEY patched in -- must degrade to aqi/temp_min
    # None, never raise. With zero live signal and no Gujarat outbreak this
    # week, we honestly don't know (never silently "normal").
    with patch.object(lambda_handler, "WAQI_TOKEN", None), patch.object(lambda_handler, "OWM_API_KEY", None):
        result = lambda_handler.handler(EVENT, repo=repo)
    assert result["city"] == "Rajkot"
    assert result["cache_hit"] is False
    assert result["risks"]["respiratory"]["level"] == "unknown"


def test_second_call_is_a_cache_hit(repo):
    with patch.object(lambda_handler, "WAQI_TOKEN", None), patch.object(lambda_handler, "OWM_API_KEY", None):
        first = lambda_handler.handler(EVENT, repo=repo)
        second = lambda_handler.handler(EVENT, repo=repo)
    assert first["cache_hit"] is False
    assert second["cache_hit"] is True


def test_live_aqi_and_cold_feed_into_elevated_risk(repo):
    with patch("live_fetch.fetch_aqi", return_value=250), patch(
        "live_fetch.fetch_weather", return_value={"temp_min_c": 5.0, "temp_c": 10.0}
    ), patch.object(lambda_handler, "WAQI_TOKEN", "fake-token"), patch.object(lambda_handler, "OWM_API_KEY", "fake-key"):
        result = lambda_handler.handler(EVENT, repo=repo)
    assert result["risks"]["respiratory"]["level"] == "elevated"
    assert any("AQI 250" in r for r in result["risks"]["respiratory"]["reasons"])


def test_provider_failure_degrades_to_none_not_an_exception(repo):
    from risk_clients import RiskDataUnavailable

    with patch("live_fetch.fetch_aqi", side_effect=RiskDataUnavailable("down")), patch.object(
        lambda_handler, "WAQI_TOKEN", "fake-token"
    ), patch.object(lambda_handler, "OWM_API_KEY", None):
        result = lambda_handler.handler(EVENT, repo=repo)
    # Both signals ended up missing (AQI fetch failed, weather key absent) --
    # must degrade to "unknown", not crash and not silently "normal".
    assert result["risks"]["respiratory"]["level"] == "unknown"


def test_defaults_to_all_three_conditions_when_event_omits_them(repo):
    event = {k: v for k, v in EVENT.items() if k != "conditions"}
    with patch.object(lambda_handler, "WAQI_TOKEN", None), patch.object(lambda_handler, "OWM_API_KEY", None):
        result = lambda_handler.handler(event, repo=repo)
    assert set(result["risks"].keys()) == {"respiratory", "cardiac", "diabetic"}
