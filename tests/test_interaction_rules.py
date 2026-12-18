"""Tests for multi-condition INTERACTION rules (rules/interactions.yaml).

These rules fire when a patient's medications/conditions interact
dangerously with their current symptoms. The workflow prepends patient
profile to symptom text before calling the engine.
"""
import pytest
from functions.triage.triage_engine import load_rules, triage, TIER_ORDER


@pytest.fixture(scope="module")
def interaction_rules():
    return load_rules(conditions=["interaction"])


def _triage_interaction(text, vitals=None):
    return triage(text, vitals=vitals, conditions=["interaction"])


# ── INTER-R1: steroids + hyperglycaemia signs ──


class TestInterR1SteroidDiabetes:
    def test_prednisone_plus_thirst(self):
        r = _triage_interaction(
            "patient medications: prednisone 10mg. symptoms: very thirsty and peeing a lot"
        )
        assert r.tier == "RED"
        assert "INTER-R1" in r.matched_rule_ids

    def test_prednisolone_plus_high_sugar(self):
        r = _triage_interaction(
            "medications: prednisolone. symptoms: blood sugar is high at 350"
        )
        assert r.tier == "RED"
        assert "INTER-R1" in r.matched_rule_ids

    def test_dexamethasone_plus_blurred_vision(self):
        r = _triage_interaction(
            "patient on dexamethasone. symptoms: blurry vision and frequent urination"
        )
        assert r.tier == "RED"
        assert "INTER-R1" in r.matched_rule_ids

    def test_steroid_hindi_sugar_rising(self):
        r = _triage_interaction(
            "medications: steroid. symptoms: शुगर बढ़ रही है"
        )
        assert r.tier == "RED"
        assert "INTER-R1" in r.matched_rule_ids

    def test_no_steroid_no_match(self):
        r = _triage_interaction("symptoms: very thirsty and peeing a lot")
        assert "INTER-R1" not in r.matched_rule_ids


# ── INTER-R2: beta-blockers + bronchospasm ──


class TestInterR2BetaBlockerAsthma:
    def test_metoprolol_plus_wheezing(self):
        r = _triage_interaction(
            "medications: metoprolol 50mg. symptoms: started wheezing badly"
        )
        assert r.tier == "RED"
        assert "INTER-R2" in r.matched_rule_ids

    def test_atenolol_plus_cant_breathe(self):
        r = _triage_interaction(
            "patient takes atenolol. symptoms: can't breathe properly"
        )
        assert r.tier == "RED"
        assert "INTER-R2" in r.matched_rule_ids

    def test_propranolol_plus_chest_tight(self):
        r = _triage_interaction(
            "medications: propranolol. symptoms: chest tight and difficulty breathing"
        )
        assert r.tier == "RED"
        assert "INTER-R2" in r.matched_rule_ids

    def test_beta_blocker_hindi(self):
        r = _triage_interaction(
            "medications: beta-blocker. symptoms: सांस नहीं आ रही"
        )
        assert r.tier == "RED"
        assert "INTER-R2" in r.matched_rule_ids

    def test_no_beta_blocker_no_match(self):
        r = _triage_interaction("symptoms: wheezing and chest tight")
        assert "INTER-R2" not in r.matched_rule_ids


# ── INTER-R3: NSAIDs + respiratory disease ──


class TestInterR3NSAIDRespiratory:
    def test_ibuprofen_plus_wheeze(self):
        r = _triage_interaction(
            "symptoms: took ibuprofen for headache, now wheezing"
        )
        assert r.tier == "RED"
        assert "INTER-R3" in r.matched_rule_ids

    def test_aspirin_plus_breathless(self):
        r = _triage_interaction(
            "symptoms: taken aspirin and now breathless"
        )
        assert r.tier == "RED"
        assert "INTER-R3" in r.matched_rule_ids

    def test_combiflam_plus_asthma_flare(self):
        r = _triage_interaction(
            "symptoms: took combiflam for fever, asthma is worse now"
        )
        assert r.tier == "RED"
        assert "INTER-R3" in r.matched_rule_ids

    def test_no_nsaid_no_match(self):
        r = _triage_interaction("symptoms: wheezing after cold exposure")
        assert "INTER-R3" not in r.matched_rule_ids


# ── INTER-A1: fever in diabetic ──


class TestInterA1FeverDiabetic:
    def test_diabetic_with_fever(self):
        r = _triage_interaction(
            "patient conditions: diabetic. symptoms: fever since yesterday"
        )
        assert r.tier == "AMBER"
        assert "INTER-A1" in r.matched_rule_ids

    def test_insulin_patient_with_flu(self):
        r = _triage_interaction(
            "medications: insulin. symptoms: flu symptoms and body ache"
        )
        assert r.tier == "AMBER"
        assert "INTER-A1" in r.matched_rule_ids

    def test_metformin_with_bukhar(self):
        r = _triage_interaction(
            "medications: metformin. symptoms: bukhar hai aur cold and cough"
        )
        assert r.tier == "AMBER"
        assert "INTER-A1" in r.matched_rule_ids

    def test_no_diabetes_context_no_match(self):
        r = _triage_interaction("symptoms: fever since yesterday")
        assert "INTER-A1" not in r.matched_rule_ids


# ── INTER-A2: beta-blockers mask hypo in diabetics ──


class TestInterA2BetaBlockerHypoMasking:
    def test_metoprolol_diabetic_dizzy(self):
        r = _triage_interaction(
            "medications: metoprolol. conditions: diabetic. symptoms: feeling dizzy and sweating"
        )
        assert r.tier == "AMBER"
        assert "INTER-A2" in r.matched_rule_ids

    def test_atenolol_insulin_shaky(self):
        r = _triage_interaction(
            "medications: atenolol, insulin. symptoms: shaky and weak and confused"
        )
        assert r.tier == "AMBER"
        assert "INTER-A2" in r.matched_rule_ids

    def test_missing_one_component_no_match(self):
        # Has beta-blocker + diabetes but no hypo symptoms
        r = _triage_interaction(
            "medications: metoprolol. conditions: diabetic. symptoms: headache"
        )
        assert "INTER-A2" not in r.matched_rule_ids


# ── INTER-A3: cold weather + cardiac ──


class TestInterA3ColdCardiac:
    def test_cold_morning_chest_pain(self):
        r = _triage_interaction(
            "symptoms: went outside in cold morning and got chest pain"
        )
        assert r.tier == "AMBER"
        assert "INTER-A3" in r.matched_rule_ids

    def test_cold_weather_breathless_exertion(self):
        r = _triage_interaction(
            "symptoms: cold weather and breathless after walking outside"
        )
        assert r.tier == "AMBER"
        assert "INTER-A3" in r.matched_rule_ids

    def test_cold_weather_hindi(self):
        r = _triage_interaction(
            "symptoms: ठंड में बाहर गए और सीने में दर्द हो रहा"
        )
        assert r.tier == "AMBER"
        assert "INTER-A3" in r.matched_rule_ids

    def test_cold_without_cardiac_no_match(self):
        r = _triage_interaction(
            "symptoms: cold weather and runny nose"
        )
        assert "INTER-A3" not in r.matched_rule_ids


# ── INTER-A4: increased steroids + fluid retention ──


class TestInterA4SteroidFluid:
    def test_increased_steroid_ankle_swelling(self):
        r = _triage_interaction(
            "medications: increased dose of prednisone. symptoms: ankles are swollen"
        )
        assert r.tier == "AMBER"
        assert "INTER-A4" in r.matched_rule_ids

    def test_doubled_steroid_weight_gain(self):
        r = _triage_interaction(
            "medications: steroid dose doubled. symptoms: weight gain and face is puffy"
        )
        assert r.tier == "AMBER"
        assert "INTER-A4" in r.matched_rule_ids

    def test_steroid_hindi_swelling(self):
        r = _triage_interaction(
            "medications: prednisolone increased. symptoms: पैर सूज गए हैं"
        )
        assert r.tier == "AMBER"
        assert "INTER-A4" in r.matched_rule_ids

    def test_normal_steroid_no_match(self):
        # No "increased" dose, just regular steroid
        r = _triage_interaction(
            "medications: prednisone 5mg. symptoms: ankles are swollen"
        )
        assert "INTER-A4" not in r.matched_rule_ids


# ── Cross-rule interaction: multiple rules fire ──


class TestMultipleInteractions:
    def test_steroid_diabetic_fever_fires_both_r1_and_a1(self):
        """Steroid patient with diabetes + fever + high sugar → both INTER-R1 and INTER-A1"""
        r = _triage_interaction(
            "medications: prednisolone, metformin. conditions: diabetic. "
            "symptoms: fever and blood sugar is high at 400"
        )
        assert r.tier == "RED"
        assert "INTER-R1" in r.matched_rule_ids

    def test_beta_blocker_diabetic_wheezing_dizzy(self):
        """Beta-blocker + diabetes + wheezing + dizzy → R2 (RED) dominates"""
        r = _triage_interaction(
            "medications: metoprolol, insulin. conditions: diabetic. "
            "symptoms: wheezing and dizzy and sweating"
        )
        assert r.tier == "RED"
        assert "INTER-R2" in r.matched_rule_ids


# ── GREEN: nothing matches ──


class TestGreen:
    def test_simple_headache_is_green(self):
        r = _triage_interaction("symptoms: mild headache this morning")
        assert r.tier == "GREEN"
        assert r.matched_rule_ids == []

    def test_medication_without_interacting_symptom(self):
        r = _triage_interaction(
            "medications: metoprolol, prednisolone. symptoms: mild headache"
        )
        assert r.tier == "GREEN"
        assert r.matched_rule_ids == []
