"""Tests for viral illness triage rules (rules/viral.yaml)."""
import pytest
from functions.triage.triage_engine import load_rules, triage


@pytest.fixture(scope="module")
def viral_rules():
    return load_rules(conditions=["viral"])


class TestViralRedRules:
    def test_fever_with_breathing_difficulty(self, viral_rules):
        r = triage("I have fever and difficulty breathing", rules=viral_rules)
        assert r.tier == "RED"
        assert "VIRAL-R1" in r.matched_rule_ids

    def test_fever_chest_pain_hindi(self, viral_rules):
        r = triage("bukhar hai aur saans nahi aa rahi", rules=viral_rules)
        assert r.tier == "RED"

    def test_persistent_vomiting_dehydration(self, viral_rules):
        r = triage("vomiting and can't keep fluids down", rules=viral_rules)
        assert r.tier == "RED"
        assert "VIRAL-R2" in r.matched_rule_ids

    def test_fever_confusion(self, viral_rules):
        r = triage("high temperature and very drowsy", rules=viral_rules)
        assert r.tier == "RED"
        assert "VIRAL-R3" in r.matched_rule_ids

    def test_fever_on_steroids(self, viral_rules):
        r = triage("I have fever and I am on steroids for my condition", rules=viral_rules)
        assert r.tier == "RED"
        assert "VIRAL-R4" in r.matched_rule_ids

    def test_fever_immunosuppressed(self, viral_rules):
        r = triage("feeling feverish, taking immunosuppressant medication", rules=viral_rules)
        assert r.tier == "RED"

    def test_severe_dehydration_signs(self, viral_rules):
        r = triage("sunken eyes after two days of fever", rules=viral_rules)
        assert r.tier == "RED"
        assert "VIRAL-R5" in r.matched_rule_ids

    def test_no_urine_long(self, viral_rules):
        r = triage("no urine for 12 hours", rules=viral_rules)
        assert r.tier == "RED"


class TestViralAmberRules:
    def test_symptoms_return_worse(self, viral_rules):
        r = triage("was getting better but now fever is back and cough worse", rules=viral_rules)
        assert r.tier == "AMBER"
        assert "VIRAL-A1" in r.matched_rule_ids

    def test_persistent_fever(self, viral_rules):
        r = triage("fever for the past 4 days and not going down", rules=viral_rules)
        assert r.tier == "AMBER"

    def test_fever_with_rash(self, viral_rules):
        r = triage("fever and red spots on the body", rules=viral_rules)
        assert r.tier == "AMBER"
        assert "VIRAL-A3" in r.matched_rule_ids

    def test_fever_stiff_neck(self, viral_rules):
        r = triage("high temperature and can't move my neck", rules=viral_rules)
        assert r.tier == "AMBER"

    def test_classic_viral_fever(self, viral_rules):
        r = triage("body ache, high fever 103, and chills shivering", rules=viral_rules)
        assert r.tier == "AMBER"
        assert "VIRAL-A4" in r.matched_rule_ids

    def test_hindi_viral_fever(self, viral_rules):
        r = triage("badan dard hai, bahut bukhar, thandi lag rahi", rules=viral_rules)
        assert r.tier == "AMBER"


class TestViralGreen:
    def test_mild_cold(self, viral_rules):
        r = triage("I have a mild cold and runny nose", rules=viral_rules)
        assert r.tier == "GREEN"

    def test_mild_cough(self, viral_rules):
        r = triage("slight cough since yesterday", rules=viral_rules)
        assert r.tier == "GREEN"

    def test_headache_only(self, viral_rules):
        r = triage("mild headache today", rules=viral_rules)
        assert r.tier == "GREEN"
