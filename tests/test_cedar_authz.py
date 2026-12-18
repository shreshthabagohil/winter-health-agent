import sys
from pathlib import Path

import cedarpy

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "escalation"))

from cedar_authz import authorized_caregiver_links, is_authorized  # noqa: E402

_CEDAR_DIR = Path(__file__).parent.parent / "cedar"


def test_no_link_is_never_authorized():
    assert is_authorized(None, "RED") is False


def test_link_with_matching_pref_is_authorized():
    link = {"notify_prefs": {"amber": True, "red": False}}
    assert is_authorized(link, "AMBER") is True


def test_link_with_false_pref_is_not_authorized_for_amber():
    link = {"notify_prefs": {"amber": False, "red": True}}
    assert is_authorized(link, "AMBER") is False


def test_red_is_never_opt_out_even_with_pref_false():
    link = {"notify_prefs": {"amber": True, "red": False}}  # patient opted out of red
    assert is_authorized(link, "RED") is True


def test_red_is_never_opt_out_even_with_no_link():
    # A missing consent record (not yet linked) is still no-authorization --
    # this is about *existing* links with red=false never opting out of
    # RED, not about bypassing consent entirely.
    assert is_authorized(None, "RED") is False


def test_authorized_caregiver_links_filters_a_dict_of_phones_to_links():
    links_by_phone = {
        "+91111": {"notify_prefs": {"amber": True, "red": True}},
        "+91222": {"notify_prefs": {"amber": False, "red": True}},
        "+91333": None,  # somehow missing -- never authorized
    }
    result = authorized_caregiver_links(links_by_phone, "AMBER")
    assert set(result) == {"+91111"}


def test_a_real_dynamodb_link_item_with_pk_sk_is_authorized_by_phone():
    """get_caregiver_link's real return shape includes PK/SK -- not just notify_prefs."""
    link = {
        "PK": "CAREGIVER#+91999",
        "SK": "LINK#+91888",
        "notify_prefs": {"amber": True, "red": False, "daily_summary": False},
    }
    assert is_authorized(link, "AMBER") is True
    assert is_authorized(link, "GREEN") is False


def test_green_tier_still_requires_daily_summary_true():
    link = {"notify_prefs": {"amber": True, "red": True, "daily_summary": False}}
    assert is_authorized(link, "GREEN") is False
    link["notify_prefs"]["daily_summary"] = True
    assert is_authorized(link, "GREEN") is True


def test_decision_is_actually_driven_by_the_cedar_policy_file_not_hardcoded():
    """Prove the real engine reads cedar/caregiver_access.cedar: a policy that
    always denies ReceiveAlert must flip an otherwise-authorized case to False."""
    link = {"notify_prefs": {"amber": True, "red": False, "daily_summary": False}}
    assert is_authorized(link, "AMBER") is True  # sanity check against the real policy

    deny_all_policy = cedarpy.PolicySet.from_str('forbid (principal, action, resource);')
    schema = cedarpy.Schema.from_json_str((_CEDAR_DIR / "schema.cedar.json").read_text())
    caregiver_phone, patient_phone = "+910000000000", "+910000000001"
    request = {
        "principal": {"type": "Caregiver", "id": caregiver_phone},
        "action": {"type": "Action", "id": "ReceiveAlert"},
        "resource": {"type": "Patient", "id": patient_phone},
        "context": {
            "link": {
                "patient_phone": patient_phone,
                "caregiver_phone": caregiver_phone,
                "notify_prefs": {"amber": True, "red": False, "daily_summary": False},
            },
            "alert_tier": "amber",
        },
    }
    entities = [
        {"uid": {"type": "Caregiver", "id": caregiver_phone}, "attrs": {"phone": caregiver_phone}, "parents": []},
        {"uid": {"type": "Patient", "id": patient_phone}, "attrs": {"patient_phone": patient_phone}, "parents": []},
    ]
    result = cedarpy.is_authorized(request, deny_all_policy, entities, schema)
    assert result.decision == cedarpy.Decision.Deny


def test_green_alert_without_consent_is_denied_despite_daily_summary_true():
    """Regression for the &&/|| precedence bug found 2026-12-18: before the
    policy added parens around the tier-gate OR, a GREEN alert's
    daily_summary clause authorized ANY caregiver/patient pair, even with no
    matching consent link at all, because Cedar's && binds tighter than ||.
    Exercised directly against the engine since is_authorized() always
    builds an internally-consistent (matching) link/resource pair and so
    can't reproduce a real consent mismatch itself."""
    caregiver_phone, resource_patient_phone, link_patient_phone = "+91a", "+91p", "+91-other-patient"
    request = {
        "principal": {"type": "Caregiver", "id": caregiver_phone},
        "action": {"type": "Action", "id": "ReceiveAlert"},
        "resource": {"type": "Patient", "id": resource_patient_phone},
        "context": {
            "link": {
                "patient_phone": link_patient_phone,  # mismatched vs. resource
                "caregiver_phone": caregiver_phone,
                "notify_prefs": {"amber": False, "red": False, "daily_summary": True},
            },
            "alert_tier": "green",
        },
    }
    entities = [
        {"uid": {"type": "Caregiver", "id": caregiver_phone}, "attrs": {"phone": caregiver_phone}, "parents": []},
        {
            "uid": {"type": "Patient", "id": resource_patient_phone},
            "attrs": {"patient_phone": resource_patient_phone},
            "parents": [],
        },
    ]
    policies = cedarpy.PolicySet.from_str((_CEDAR_DIR / "caregiver_access.cedar").read_text())
    schema = cedarpy.Schema.from_json_str((_CEDAR_DIR / "schema.cedar.json").read_text())
    result = cedarpy.is_authorized(request, policies, entities, schema)
    assert result.decision == cedarpy.Decision.Deny
