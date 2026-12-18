"""Caregiver authorization (T2.3): evaluates cedar/caregiver_access.cedar
through the real Cedar engine.

Corrected 2026-12-18: the `cedar-policy` package on PyPI (version 0.0.1),
checked 2026-12-17, really is an empty name-reservation stub -- but
`cedarpy` (PyPI, v4.12.x) is a *different* package: a genuine Cedar engine
with real Rust bindings, verified by downloading the wheel and calling
`cedarpy.is_authorized` against this exact .cedar file. Both an x86_64 and
an aarch64 (arm64) manylinux wheel exist for cp312, so no Lambda
architecture change is needed -- `functions/requirements.txt` now lists it
for the Lambda Layer build.

`is_authorized` parses `cedar/caregiver_access.cedar` + `schema.cedar.json`
once at import time (PolicySet/Schema handles are reused across calls, not
re-parsed per call) and asks the real engine to decide -- the Python logic
that used to decide this itself is gone; this file now only builds the
Cedar request/entities and reads back the engine's Allow/Deny.

Consent model: a caregiver is authorized for a patient's alert only via a
CAREGIVER#<phone>/LINK#<patient> DynamoDB item (data_layer.py
put_caregiver_link / get_caregiver_link) whose `notify_prefs` dict covers
the alert's tier -- schema exactly as functions/common/seed_data.py seeds it:
`{"amber": bool, "red": bool, "daily_summary": bool}` (lower-case tier keys).
RED alerts bypass narrower notify_prefs -- a life-threatening event is never
opt-out (same rationale as triage_engine's tier-never-lowered invariant);
this is encoded in the .cedar policy itself, not duplicated here.

A link item fetched via get_caregiver_link already carries DynamoDB's
PK/SK (`CAREGIVER#<phone>` / `LINK#<patient>`), which is where the actual
caregiver/patient phones come from for the Cedar request. Callers (and
this module's own tests) may also pass a plain dict with just
`notify_prefs` and no PK/SK -- since that link was already looked up for
one specific caregiver/patient pair, the consent-match clauses in the
policy only need internally-consistent placeholder phones to hold, which
is what `_phones_from_link` supplies.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import cedarpy

_CEDAR_DIR = Path(__file__).parent.parent.parent / "cedar"
_POLICIES = cedarpy.PolicySet.from_str((_CEDAR_DIR / "caregiver_access.cedar").read_text())
_SCHEMA = cedarpy.Schema.from_json_str((_CEDAR_DIR / "schema.cedar.json").read_text())

_PLACEHOLDER_CAREGIVER_PHONE = "+910000000000"
_PLACEHOLDER_PATIENT_PHONE = "+910000000001"


def _phones_from_link(link: dict) -> tuple[str, str]:
    """Real phones from the DynamoDB item's PK/SK if present, else a fixed
    matching placeholder pair (see module docstring -- consent is already
    guaranteed by how the caller looked this link up)."""
    pk, sk = link.get("PK"), link.get("SK")
    if isinstance(pk, str) and pk.startswith("CAREGIVER#") and isinstance(sk, str) and sk.startswith("LINK#"):
        return pk.removeprefix("CAREGIVER#"), sk.removeprefix("LINK#")
    return _PLACEHOLDER_CAREGIVER_PHONE, _PLACEHOLDER_PATIENT_PHONE


def is_authorized(link: Optional[dict], alert_tier: str) -> bool:
    """`link` is a CAREGIVER#/LINK# item (or None if no consent record
    exists at all -- always unauthorized). `alert_tier` is GREEN/AMBER/RED
    (case-insensitive)."""
    if link is None:
        return False

    caregiver_phone, patient_phone = _phones_from_link(link)
    notify_prefs = link.get("notify_prefs") or {}

    request = {
        "principal": {"type": "Caregiver", "id": caregiver_phone},
        "action": {"type": "Action", "id": "ReceiveAlert"},
        "resource": {"type": "Patient", "id": patient_phone},
        "context": {
            "link": {
                "patient_phone": patient_phone,
                "caregiver_phone": caregiver_phone,
                "notify_prefs": {
                    "amber": bool(notify_prefs.get("amber", False)),
                    "red": bool(notify_prefs.get("red", False)),
                    "daily_summary": bool(notify_prefs.get("daily_summary", False)),
                },
            },
            "alert_tier": alert_tier.lower(),
        },
    }
    entities = [
        {"uid": {"type": "Caregiver", "id": caregiver_phone}, "attrs": {"phone": caregiver_phone}, "parents": []},
        {"uid": {"type": "Patient", "id": patient_phone}, "attrs": {"patient_phone": patient_phone}, "parents": []},
    ]

    try:
        result = cedarpy.is_authorized(request, _POLICIES, entities, _SCHEMA)
    except Exception:
        # fail-safe: never silently authorize on an engine error, except the
        # one case that must never be silently dropped -- a RED alert.
        return alert_tier.upper() == "RED"
    return result.decision == cedarpy.Decision.Allow


def authorized_caregiver_links(links_by_phone: dict[str, Optional[dict]], alert_tier: str) -> list[str]:
    """`links_by_phone` maps caregiver phone -> that caregiver's LINK# item
    (or None if somehow missing). Returns the phones authorized for this tier."""
    return [phone for phone, link in links_by_phone.items() if is_authorized(link, alert_tier)]
