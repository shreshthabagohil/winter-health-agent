"""Seed script for demo patient/caregiver profiles (T1.3).

Phone numbers here are clearly-fake placeholders, not real numbers -- per
TECHNICAL.md section 8, real patient/family phone numbers must never land in the
repo (even a private one). Swap them for the real demo family's numbers via
environment variables right before the live demo, never by editing this file.

Structurally this mirrors the real demo (PRD section 2 / project memory): one
respiratory patient in one city, one remote caregiver (adult child) in
another -- the "parent in a different city" scenario s asked to be centred.
Run directly: `python seed_data.py` (uses DDB_TABLE_NAME env var, default
table name matches data_layer.DEFAULT_TABLE_NAME).
"""
from __future__ import annotations

import os
from decimal import Decimal

from data_layer import PatientRepo, get_table

DEMO_PATIENT_PHONE = os.environ.get("DEMO_PATIENT_PHONE", "+910000000001")
DEMO_CAREGIVER_PHONE = os.environ.get("DEMO_CAREGIVER_PHONE", "+910000000002")


def seed_demo_data(repo: PatientRepo) -> None:
    repo.put_profile(
        DEMO_PATIENT_PHONE,
        {
            "name": "Demo Patient",
            "language": "gu",
            "city": "Rajkot",
            "state": "Gujarat",  # needed for outbreak_level_for_state; see risk_lookup_adapter.py
            "lat": Decimal("22.3039"),
            "lon": Decimal("70.8022"),
            "conditions": ["respiratory"],
            "baseline": {"condition": "asthma", "usual_peak_flow": 400},
            "caregivers": [DEMO_CAREGIVER_PHONE],
        },
    )
    repo.put_caregiver_link(
        DEMO_CAREGIVER_PHONE,
        DEMO_PATIENT_PHONE,
        {"relation": "child", "notify_prefs": {"amber": True, "red": True, "daily_summary": True}},
    )


def main() -> None:
    table = get_table()
    repo = PatientRepo(table)
    seed_demo_data(repo)
    print(f"Seeded demo patient {DEMO_PATIENT_PHONE} and caregiver {DEMO_CAREGIVER_PHONE}.")


if __name__ == "__main__":
    main()
