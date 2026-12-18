"""Unit tests for the DynamoDB single-table access layer (T1.3 test
requirement, EXECUTION.md): 'Seed -> read back profile; write an event ->
query EVENT# returns it.' Uses moto to mock DynamoDB -- no AWS account needed.
"""
import sys
import time
from pathlib import Path

import boto3
import pytest

moto = pytest.importorskip("moto", reason="moto not installed in this sandbox (see functions/triage/requirements.txt)")
mock_aws = moto.mock_aws

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "common"))

from data_layer import PatientRepo, get_table  # noqa: E402
from seed_data import DEMO_CAREGIVER_PHONE, DEMO_PATIENT_PHONE, seed_demo_data  # noqa: E402

TABLE_NAME = "WinterHacksTriageTest"


@pytest.fixture
def table():
    with mock_aws():
        resource = boto3.resource("dynamodb", region_name="ap-south-1")
        resource.create_table(
            TableName=TABLE_NAME,
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        yield get_table(TABLE_NAME, resource=resource)


def test_seed_then_read_back_profile(table):
    repo = PatientRepo(table)
    seed_demo_data(repo)

    profile = repo.get_profile(DEMO_PATIENT_PHONE)
    assert profile is not None
    assert profile["city"] == "Rajkot"
    assert profile["conditions"] == ["respiratory"]
    assert profile["caregivers"] == [DEMO_CAREGIVER_PHONE]


def test_seed_creates_caregiver_link(table):
    repo = PatientRepo(table)
    seed_demo_data(repo)

    links = repo.list_caregivers_for_patient_links(DEMO_CAREGIVER_PHONE)
    assert len(links) == 1
    assert links[0]["relation"] == "child"
    assert links[0]["SK"] == f"LINK#{DEMO_PATIENT_PHONE}"


def test_get_caregiver_link_returns_the_specific_link(table):
    repo = PatientRepo(table)
    seed_demo_data(repo)

    link = repo.get_caregiver_link(DEMO_CAREGIVER_PHONE, DEMO_PATIENT_PHONE)
    assert link is not None
    assert link["relation"] == "child"
    assert link["notify_prefs"]["amber"] is True


def test_get_caregiver_link_missing_returns_none(table):
    repo = PatientRepo(table)
    assert repo.get_caregiver_link("+910000000009", "+910000000008") is None


def test_write_event_then_query_returns_it(table):
    repo = PatientRepo(table)
    phone = "+910000000099"
    repo.put_profile(phone, {"name": "Test Patient", "city": "Bangalore"})

    repo.put_event(phone, {"final_tier": "GREEN", "action": "self_care"}, ts_iso="2026-12-17T10:00:00+00:00")
    repo.put_event(phone, {"final_tier": "RED", "action": "escalate"}, ts_iso="2026-12-17T11:00:00+00:00")

    events = repo.list_events(phone)
    assert len(events) == 2
    # newest first
    assert events[0]["final_tier"] == "RED"
    assert events[1]["final_tier"] == "GREEN"


def test_risk_cache_round_trip(table):
    repo = PatientRepo(table)
    repo.put_risk_cache("Rajkot", {"aqi": 180, "temp_min": 9, "outbreak_level": "normal"})

    cached = repo.get_risk_cache("Rajkot")
    assert cached is not None
    assert cached["aqi"] == 180
    assert "expires_at" in cached  # TTL attribute present for DynamoDB's native TTL sweep


def test_risk_cache_treated_as_expired_past_ttl(table):
    repo = PatientRepo(table)
    repo.table.put_item(
        Item={
            "PK": "RISK#StaleCity",
            "SK": "LATEST",
            "aqi": 999,
            "expires_at": int(time.time()) - 10,  # already expired
        }
    )
    assert repo.get_risk_cache("StaleCity") is None


def test_list_all_patient_profiles_extracts_phone_from_pk(table):
    repo = PatientRepo(table)
    seed_demo_data(repo)
    repo.put_profile("+910000000099", {"name": "Second Patient", "city": "Bangalore"})

    profiles = repo.list_all_patient_profiles()
    phones = {p["phone"] for p in profiles}
    assert phones == {DEMO_PATIENT_PHONE, "+910000000099"}
    demo = next(p for p in profiles if p["phone"] == DEMO_PATIENT_PHONE)
    assert demo["city"] == "Rajkot"


def test_get_profile_missing_patient_returns_none(table):
    repo = PatientRepo(table)
    assert repo.get_profile("+910000000000") is None


def test_put_then_get_recent_checkins_roundtrips_by_date(table):
    repo = PatientRepo(table)
    phone = "+910000000099"
    repo.put_checkin(phone, "2026-12-16", {"daytime_symptoms": "some", "night_waking": "yes"})
    repo.put_checkin(phone, "2026-12-17", {"daytime_symptoms": "none", "night_waking": "no"})

    checkins = repo.get_recent_checkins(phone)
    assert set(checkins) == {"2026-12-16", "2026-12-17"}
    assert checkins["2026-12-17"]["daytime_symptoms"] == "none"


def test_get_recent_checkins_for_unknown_patient_is_empty(table):
    repo = PatientRepo(table)
    assert repo.get_recent_checkins("+910000000000") == {}
