"""DynamoDB single-table access layer (T1.3). Schema exactly as TECHNICAL.md section 3:

    PK                  SK                  Holds
    PATIENT#<phone>     PROFILE             name, language, city, state, lat/lon, conditions[], baseline, caregivers[]
    PATIENT#<phone>     EVENT#<iso-ts>      transcript, entities, rules_tier, llm_tier, final_tier, action, reply
    RISK#<city>         LATEST              aqi, pm25, temp_min, cold_wave, outbreak_level, fetched_at (TTL 30 min)
    CAREGIVER#<phone>   LINK#<patient>      relation, notify_prefs

Table creation (attribute defs, GSIs if ever needed, TTL on `expires_at`) is
CDK's job (T0.4 / infra), not this module's -- this is only the runtime access
layer a Lambda imports. Pass in a boto3 DynamoDB Table resource (or let
`get_table()` build one from the DDB_TABLE_NAME env var) so tests can swap in
a moto-mocked table -- see tests/test_data_layer.py.
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import Optional

import boto3

DEFAULT_TABLE_NAME = os.environ.get("DDB_TABLE_NAME", "WinterHacksTriage")
RISK_CACHE_TTL_SECONDS = 30 * 60


def get_table(table_name: str = DEFAULT_TABLE_NAME, resource=None):
    resource = resource or boto3.resource("dynamodb")
    return resource.Table(table_name)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class PatientRepo:
    """One repo per request/invocation; pass in the table (real or moto-mocked)."""

    def __init__(self, table):
        self.table = table

    # --- Patient profile -------------------------------------------------

    def put_profile(self, phone: str, profile: dict) -> None:
        item = {"PK": f"PATIENT#{phone}", "SK": "PROFILE", **profile}
        self.table.put_item(Item=item)

    def get_profile(self, phone: str) -> Optional[dict]:
        resp = self.table.get_item(Key={"PK": f"PATIENT#{phone}", "SK": "PROFILE"})
        return resp.get("Item")

    # --- Triage events -----------------------------------------------------

    def put_event(self, phone: str, event: dict, ts_iso: Optional[str] = None) -> dict:
        ts_iso = ts_iso or _now_iso()
        item = {"PK": f"PATIENT#{phone}", "SK": f"EVENT#{ts_iso}", **event}
        self.table.put_item(Item=item)
        return item

    def list_events(self, phone: str, limit: int = 50) -> list[dict]:
        resp = self.table.query(
            KeyConditionExpression="PK = :pk AND begins_with(SK, :sk_prefix)",
            ExpressionAttributeValues={":pk": f"PATIENT#{phone}", ":sk_prefix": "EVENT#"},
            Limit=limit,
            ScanIndexForward=False,  # newest first
        )
        return resp.get("Items", [])

    # --- Risk cache (TTL 30 min, per TECHNICAL.md section 3) -----------------------

    def put_risk_cache(self, city: str, risk: dict) -> dict:
        # DynamoDB has no float type: callers must pass Decimal for any
        # numeric field (e.g. aqi, temp_min) here, not a Python float.
        now = int(time.time())
        item = {
            "PK": f"RISK#{city}",
            "SK": "LATEST",
            **risk,
            "fetched_at": _now_iso(),
            "expires_at": now + RISK_CACHE_TTL_SECONDS,  # DynamoDB TTL attribute
        }
        self.table.put_item(Item=item)
        return item

    def get_risk_cache(self, city: str) -> Optional[dict]:
        resp = self.table.get_item(Key={"PK": f"RISK#{city}", "SK": "LATEST"})
        item = resp.get("Item")
        if item is None:
            return None
        if item.get("expires_at", 0) < int(time.time()):
            return None  # expired; caller should re-fetch (belt-and-braces vs real TTL sweep lag)
        return item

    # --- Listing all patients (T2.4 proactive check-in) --------------------

    def list_all_patient_profiles(self) -> list[dict]:
        """Scan for every PATIENT#.../PROFILE item, with `phone` extracted
        from the PK (profiles don't store their own phone -- see
        seed_data.py). Fine at hackathon-demo scale (a handful of patients);
        swap for a GSI-backed query before this table has many patients."""
        resp = self.table.scan(
            FilterExpression="SK = :sk",
            ExpressionAttributeValues={":sk": "PROFILE"},
        )
        profiles = []
        for item in resp.get("Items", []):
            phone = item["PK"].removeprefix("PATIENT#")
            profiles.append({**item, "phone": phone})
        return profiles

    # --- Caregiver links -----------------------------------------------------

    def put_caregiver_link(self, caregiver_phone: str, patient_phone: str, link: dict) -> None:
        item = {
            "PK": f"CAREGIVER#{caregiver_phone}",
            "SK": f"LINK#{patient_phone}",
            **link,
        }
        self.table.put_item(Item=item)

    def get_caregiver_link(self, caregiver_phone: str, patient_phone: str) -> Optional[dict]:
        resp = self.table.get_item(
            Key={"PK": f"CAREGIVER#{caregiver_phone}", "SK": f"LINK#{patient_phone}"}
        )
        return resp.get("Item")

    def list_caregivers_for_patient_links(self, caregiver_phone: str) -> list[dict]:
        resp = self.table.query(
            KeyConditionExpression="PK = :pk AND begins_with(SK, :sk_prefix)",
            ExpressionAttributeValues={":pk": f"CAREGIVER#{caregiver_phone}", ":sk_prefix": "LINK#"},
        )
        return resp.get("Items", [])

    # --- Daily check-ins (Brain thread's drift_engine.py hook) ----------------

    def put_checkin(self, phone: str, date: str, checkin: dict) -> dict:
        """`date` is "YYYY-MM-DD". `checkin` is a dict of drift_engine.CheckIn's
        fields (daytime_symptoms, night_waking, reliever_uses_today,
        activity_limited, peak_flow) -- never store `date`/`received`
        themselves as item attributes, both are derivable (from SK, and
        from the item simply existing)."""
        item = {"PK": f"PATIENT#{phone}", "SK": f"CHECKIN#{date}", **checkin}
        self.table.put_item(Item=item)
        return item

    def get_recent_checkins(self, phone: str, days: int = 7) -> dict[str, dict]:
        """Returns up to the most recent `days` CHECKIN# items for this
        patient, keyed by date ("YYYY-MM-DD") -- a date with no item simply
        has no key here. Caller (drift_handler.py) turns this into a full
        7-day window with `received=False` placeholders for gaps; this
        method never invents a placeholder itself, so it stays a plain
        DynamoDB read."""
        resp = self.table.query(
            KeyConditionExpression="PK = :pk AND begins_with(SK, :sk_prefix)",
            ExpressionAttributeValues={":pk": f"PATIENT#{phone}", ":sk_prefix": "CHECKIN#"},
            ScanIndexForward=False,
            Limit=days,
        )
        return {item["SK"].removeprefix("CHECKIN#"): item for item in resp.get("Items", [])}
