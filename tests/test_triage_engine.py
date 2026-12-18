"""Golden tests for the triage rule engine (T1.1).

Requirement (EXECUTION.md T1.1): >=25 golden cases, every RED rule has
>=2 positive cases + >=1 negative case, 100% RED-flag recall.

Run: pytest tests/test_triage_engine.py -v
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "triage"))
from triage_engine import TIER_ORDER, load_rules, triage  # noqa: E402

ALL_RULES = load_rules()
_PREFIX_TO_CONDITION = {"RESP": "respiratory", "CARD": "cardiac", "DIAB": "diabetic", "VIRAL": "viral", "INTER": "interaction"}

# Each case: (rule_id, text, vitals, should_match, expected_tier)
# `should_match` False = this rule must NOT fire on this input (negative case).
CASES = [
    # --- RESP-R1: can't speak full sentences --------------------------------
    ("RESP-R1", "He can't speak a full sentence, he's too breathless", {}, True, "RED"),
    ("RESP-R1", "She is only saying one word at a time now", {}, True, "RED"),
    ("RESP-R1", "He can speak normally, just a slight cough", {}, False, "GREEN"),

    # --- RESP-R2: no relief after reliever inhaler --------------------------
    ("RESP-R2", "The inhaler is not working at all tonight", {}, True, "RED"),
    ("RESP-R2", "No relief after using the inhaler twice", {}, True, "RED"),
    ("RESP-R2", "The inhaler usually works fine for him", {}, False, "GREEN"),

    # --- RESP-R3: cyanosis / drowsiness --------------------------------------
    ("RESP-R3", "His lips are turning blue", {}, True, "RED"),
    ("RESP-R3", "She seems very drowsy and is not responding properly", {}, True, "RED"),
    ("RESP-R3", "He is alert and his lips look normal", {}, False, "GREEN"),

    # --- RESP-R4: critical vitals (SpO2 / peak flow / resp rate) ------------
    ("RESP-R4", "", {"spo2": 88}, True, "RED"),
    ("RESP-R4", "", {"peak_flow_pct": 40}, True, "RED"),
    ("RESP-R4", "", {"spo2": 97, "peak_flow_pct": 80, "resp_rate": 18}, False, "GREEN"),

    # --- RESP-R5: silent chest ------------------------------------------------
    ("RESP-R5", "Silent chest noted, barely any air movement", {}, True, "RED"),
    ("RESP-R5", "I can't hear any wheezing and she's still breathless", {}, True, "RED"),
    ("RESP-R5", "Mild wheezing, breathing comfortably otherwise", {}, False, "AMBER"),

    # --- RESP-A1/A2/A3 (AMBER, breadth coverage) -----------------------------
    ("RESP-A1", "He has had a fever and is breathless, with a cough for 4 days", {}, True, "AMBER"),
    ("RESP-A2", "I have needed the inhaler many times today", {}, True, "AMBER"),
    ("RESP-A3", "My chest feels tight today, nothing else unusual", {}, True, "AMBER"),

    # --- CARD-R1: chest pain + accompanying red flag -------------------------
    ("CARD-R1", "I have chest pain and I'm sweating a lot", {}, True, "RED"),
    ("CARD-R1", "Severe chest pressure with pain radiating to the left arm", {}, True, "RED"),
    ("CARD-R1", "Mild chest discomfort only, no sweating, no breathlessness", {}, False, "GREEN"),

    # --- CARD-R2: prolonged chest pain ---------------------------------------
    ("CARD-R2", "I've had chest pain for the last 20 minutes", {}, True, "RED"),
    ("CARD-R2", "This is severe chest pain that hasn't stopped", {}, True, "RED"),
    ("CARD-R2", "I had brief chest pain for a few seconds that went away", {}, False, "GREEN"),

    # --- CARD-R3: chest pain + fainting ---------------------------------------
    ("CARD-R3", "Chest pain and then I fainted", {}, True, "RED"),
    ("CARD-R3", "Chest tightness and I blacked out", {}, True, "RED"),
    ("CARD-R3", "Chest tightness only, no other symptoms, feeling otherwise okay", {}, False, "GREEN"),

    # --- CARD-A1/A2 (AMBER) ---------------------------------------------------
    ("CARD-A1", "My left arm has been aching a little today, nothing else", {}, True, "AMBER"),
    ("CARD-A2", "Chest feels tight only when I walk, goes away when I rest", {}, True, "AMBER"),

    # --- DIAB-R1: confusion / unconscious / seizure ---------------------------
    ("DIAB-R1", "He suddenly became very confused", {}, True, "RED"),
    ("DIAB-R1", "She had a seizure and is not responding", {}, True, "RED"),
    ("DIAB-R1", "He is a bit tired but fully alert and conscious", {}, False, "GREEN"),

    # --- DIAB-R2: possible DKA --------------------------------------------------
    ("DIAB-R2", "He is vomiting and breathing very fast", {}, True, "RED"),
    ("DIAB-R2", "Throwing up repeatedly, breath smells sweet", {}, True, "RED"),
    ("DIAB-R2", "Feeling a little nauseous but breathing calmly and resting", {}, False, "GREEN"),

    # --- DIAB-A1/A2/A3 (AMBER) --------------------------------------------------
    ("DIAB-A1", "I'm shaking and sweating and feeling very hungry", {}, True, "AMBER"),
    ("DIAB-A2", "I am very thirsty and I keep urinating a lot and feel very tired", {}, True, "AMBER"),
    ("DIAB-A3", "I have blurred vision and a headache and I'm really thirsty", {}, True, "AMBER"),

    # --- VIRAL-R1: fever + breathing difficulty -----------------------------------
    ("VIRAL-R1", "I have fever and difficulty breathing", {}, True, "RED"),
    ("VIRAL-R1", "High temperature and can't breathe properly", {}, True, "RED"),
    ("VIRAL-R1", "Mild headache, no fever, breathing fine", {}, False, "GREEN"),

    # --- VIRAL-R2: persistent vomiting / dehydration ----------------------------
    ("VIRAL-R2", "Vomiting since morning and can't keep fluids down", {}, True, "RED"),
    ("VIRAL-R2", "Throwing up and not able to drink anything", {}, True, "RED"),
    ("VIRAL-R2", "Slight nausea but eating and drinking okay", {}, False, "GREEN"),

    # --- VIRAL-R3: fever + confusion / drowsiness --------------------------------
    ("VIRAL-R3", "High temperature and very drowsy, not responding", {}, True, "RED"),
    ("VIRAL-R3", "Fever and confused, won't wake up properly", {}, True, "RED"),
    ("VIRAL-R3", "Mild fever but fully alert and talking normally", {}, False, "GREEN"),

    # --- VIRAL-R4: fever in immunosuppressed patient ----------------------------
    ("VIRAL-R4", "Feeling feverish and I am on steroids for my asthma", {}, True, "RED"),
    ("VIRAL-R4", "Fever and taking immunosuppressant medication", {}, True, "RED"),
    ("VIRAL-R4", "Mild cough, no fever, not on any special medication", {}, False, "GREEN"),

    # --- VIRAL-R5: severe dehydration signs -------------------------------------
    ("VIRAL-R5", "Sunken eyes after two days of illness", {}, True, "RED"),
    ("VIRAL-R5", "No urine for 12 hours and very dry mouth", {}, True, "RED"),
    ("VIRAL-R5", "Drinking water regularly, urine is normal colour", {}, False, "GREEN"),

    # --- VIRAL-A1/A2/A3/A4 (AMBER) ------------------------------------------------
    ("VIRAL-A1", "Was getting better but now fever is back", {}, True, "AMBER"),
    ("VIRAL-A2", "Fever for the past 4 days and not going down", {}, True, "AMBER"),
    ("VIRAL-A3", "High temperature and red spots on the body", {}, True, "AMBER"),
    ("VIRAL-A4", "Body ache, high fever 103, and chills shivering", {}, True, "AMBER"),

    # --- INTER-R1: steroids + hyperglycaemia -----------------------------------
    ("INTER-R1", "medications: prednisone. symptoms: very thirsty and peeing a lot", {}, True, "RED"),
    ("INTER-R1", "on dexamethasone, blurry vision and frequent urination", {}, True, "RED"),
    ("INTER-R1", "symptoms: very thirsty and urinating a lot today", {}, False, "GREEN"),

    # --- INTER-R2: beta-blockers + bronchospasm --------------------------------
    ("INTER-R2", "takes metoprolol, started wheezing badly tonight", {}, True, "RED"),
    ("INTER-R2", "medications: atenolol. can't breathe properly", {}, True, "RED"),
    ("INTER-R2", "wheezing tonight, no medications", {}, False, "GREEN"),

    # --- INTER-R3: NSAIDs + respiratory disease --------------------------------
    ("INTER-R3", "took ibuprofen for headache, now wheezing badly", {}, True, "RED"),
    ("INTER-R3", "taken aspirin and now breathless", {}, True, "RED"),
    ("INTER-R3", "wheezing after cold exposure, no painkillers", {}, False, "GREEN"),

    # --- Pure GREEN baselines (no trigger words at all) -------------------------
    ("GREEN-1", "I just feel a little tired today, nothing else.", {}, False, "GREEN"),
    ("GREEN-2", "Feeling fine, just a routine check-in.", {}, False, "GREEN"),
]

RED_RULE_IDS = {r.id for r in ALL_RULES if r.tier == "RED"}


@pytest.mark.parametrize("rule_id,text,vitals,should_match,expected_tier", CASES)
def test_golden_case(rule_id, text, vitals, should_match, expected_tier):
    result = triage(text, vitals=vitals, rules=ALL_RULES)
    if should_match:
        # A rule may fire but be masked in matched_rule_ids by a higher-tier
        # rule from another condition. Check the rule actually matches by
        # running it in isolation when it's not in the top-tier list.
        if rule_id not in result.matched_rule_ids:
            prefix = rule_id.split("-")[0]
            solo = triage(text, vitals=vitals, conditions=[_PREFIX_TO_CONDITION[prefix]])
            assert rule_id in solo.matched_rule_ids, (
                f"{rule_id} expected to match on {text!r}/{vitals!r}, "
                f"got {result.matched_rule_ids} (all) / {solo.matched_rule_ids} (solo)"
            )
        assert TIER_ORDER[result.tier] >= TIER_ORDER[expected_tier]
    else:
        assert rule_id not in result.matched_rule_ids, (
            f"{rule_id} must NOT match on {text!r}/{vitals!r} (false positive)"
        )
        if expected_tier == "GREEN":
            assert result.tier == "GREEN", (
                f"expected GREEN (no accidental match) for {text!r}, got {result.tier} "
                f"via {result.matched_rule_ids}"
            )


def test_every_red_rule_has_at_least_one_positive_golden_case():
    tested_red_ids = {c[0] for c in CASES if c[3] and c[4] == "RED"}
    missing = RED_RULE_IDS - tested_red_ids
    assert not missing, f"RED rules with no positive golden case: {missing}"


def test_every_red_rule_has_at_least_two_positives_and_one_negative():
    from collections import Counter

    positives = Counter(c[0] for c in CASES if c[3] and c[4] == "RED")
    negatives = Counter(c[0] for c in CASES if not c[3] and c[0] in RED_RULE_IDS)
    for rid in RED_RULE_IDS:
        assert positives[rid] >= 2, f"{rid} needs >=2 positive cases, has {positives[rid]}"
        assert negatives[rid] >= 1, f"{rid} needs >=1 negative case, has {negatives[rid]}"


def test_at_least_25_golden_cases():
    assert len(CASES) >= 25


def test_tier_never_lowered_by_combining_conditions():
    # A red-flag match on one condition must dominate even when checking
    # a patient profiled with multiple conditions at once.
    result = triage(
        "He suddenly became very confused, also has a mild cough",
        conditions=["respiratory", "diabetic"],
    )
    assert result.tier == "RED"
    assert "DIAB-R1" in result.matched_rule_ids


def test_max_tier_helper():
    from triage_engine import max_tier

    assert max_tier("GREEN", "RED") == "RED"
    assert max_tier("RED", "GREEN") == "RED"
    assert max_tier("AMBER", "GREEN") == "AMBER"
    assert max_tier("GREEN", "GREEN") == "GREEN"


def test_malformed_vital_value_fails_safe_instead_of_crashing():
    # Upstream entity extraction could hand us a non-numeric vital (e.g. a
    # parse error). The whole deterministic rules engine must never crash on
    # that - it runs before the LLM, so a crash here means zero safety
    # checks happen at all for that message, which is worse than any single
    # rule just not matching.
    result = triage("feeling a bit tired", vitals={"spo2": "low"})
    assert result.tier == "GREEN"


def test_no_vitals_argument_defaults_safely():
    result = triage("feeling fine")
    assert result.tier == "GREEN"


def test_condition_filter_excludes_other_conditions_rules():
    # A cardiac-only patient's red-flag respiratory phrase must not be
    # matched when the caller restricts to their known condition(s).
    result = triage("He can't speak a full sentence, he's too breathless", conditions=["cardiac"])
    assert result.tier == "GREEN"
    assert result.matched_rule_ids == []
