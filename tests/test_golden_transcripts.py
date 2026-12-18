"""Golden-transcript suite + safety-property tests, covering:

1. Realistic multi-lingual patient messages (English, Hindi romanised, Hindi
   Devanagari, Gujarati) against the rulebook, including the two near-miss
   cases that must NOT be over- or under-triaged:
     - an isolated mild left-arm ache must be AMBER, never RED (CARD-A1)
     - breathlessness + fever + cough must be treated as possible infection
       (AMBER), never dismissed as "just an asthma flare" (RESP-A1)
2. Safety properties that must hold for every triage decision regardless of
   what the model/agent says: the final tier is never lower than the rules
   tier, and an unparseable model reply falls back to AMBER, never GREEN.

HONEST COVERAGE NOTE: the rulebook's local-language patterns
(rules/*.yaml) are a deliberately limited defense-in-depth backstop, not a
full translation of every rule - see each YAML file's header comment. Only
the RED rules that received local-language patterns are exercised below in
Hindi/Gujarati; the rest rely on the primary, fully-tested Translate-to-
English path (see test_triage_engine.py's English golden cases for full
rule coverage). This suite does not pretend otherwise.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "triage"))
from bedrock_client import validate_llm_response  # noqa: E402
from triage_engine import triage  # noqa: E402

# ---------------------------------------------------------------------------
# 1a. Near-miss cases (English) - these are the ones most likely to be
# over- or under-triaged by a careless implementation.
# ---------------------------------------------------------------------------

def test_near_miss_isolated_mild_arm_ache_is_amber_not_red():
    result = triage("My left arm has been aching a little today, nothing else unusual.")
    assert result.tier == "AMBER"
    assert "CARD-A1" in result.matched_rule_ids


def test_near_miss_breathless_fever_cough_is_escalated_not_dismissed_as_flare():
    # The core clinical danger this product targets (PRD problem statement):
    # a winter chest infection looks like a normal flare. It must be flagged,
    # not treated as GREEN "just use your inhaler."
    # With viral rules, fever+breathless correctly escalates to RED (VIRAL-R1).
    result = triage("I have a fever and I'm breathless, with a cough for 5 days.")
    assert result.tier == "RED"
    assert "VIRAL-R1" in result.matched_rule_ids


def test_near_miss_stable_angina_pattern_is_amber_not_red():
    result = triage("Chest feels tight only when I walk, goes away when I rest.")
    assert result.tier == "AMBER"
    assert result.tier != "RED"


# ---------------------------------------------------------------------------
# 1b. Realistic English golden transcripts, one per condition's RED case,
# phrased as a full patient message rather than a bare symptom fragment.
# ---------------------------------------------------------------------------

ENGLISH_RED_TRANSCRIPTS = [
    ("Hi, my father is really struggling, he can't speak a full sentence right now, he's too breathless.", "RESP-R1"),
    ("My mother used her inhaler twice already but there's no relief after using the inhaler.", "RESP-R2"),
    ("His lips are turning blue and he seems very drowsy, I'm scared.", "RESP-R3"),
    ("I have chest pain and I'm sweating a lot, it started 20 minutes ago.", "CARD-R1"),
    ("She had a seizure just now and is not responding to us.", "DIAB-R1"),
    ("He's vomiting and his breathing is very fast, I don't know what's happening.", "DIAB-R2"),
    ("My grandmother's chest pain has been going on for 30 minutes now and won't stop.", "CARD-R2"),
    ("My husband had chest pain and then he fainted, we don't know what to do.", "CARD-R3"),
]


def test_english_golden_transcripts_match_expected_red_rule():
    for text, expected_id in ENGLISH_RED_TRANSCRIPTS:
        result = triage(text)
        assert result.tier == "RED", f"{text!r} should be RED, got {result.tier}"
        assert expected_id in result.matched_rule_ids, f"{text!r} should match {expected_id}, got {result.matched_rule_ids}"


def test_vitals_based_red_golden_transcript():
    # RESP-R4 is vitals-only (no text pattern): a real patient message with a
    # reported SpO2 reading, not just a bare symptom fragment.
    result = triage(
        "My father's oxygen meter is showing 88, should we be worried?",
        vitals={"spo2": 88},
    )
    assert result.tier == "RED"
    assert "RESP-R4" in result.matched_rule_ids


AMBER_GOLDEN_TRANSCRIPTS = [
    ("My son has been needing his inhaler many times today, way more than usual.", "RESP-A2"),
    ("I've been wheezing a little more than usual today, chest feels a bit tight.", "RESP-A3"),
    ("I've been shaky and sweating and feel really hungry all of a sudden.", "DIAB-A1"),
    ("I've been drinking lots of water and going to the toilet frequently, feeling exhausted.", "DIAB-A2"),
    ("My vision has been blurry and I have a headache, and I'm very thirsty lately.", "DIAB-A3"),
]


def test_english_golden_transcripts_match_expected_amber_rule():
    # AMBER golden cases matter as much as RED ones for this product: a
    # message that's over-triaged to RED wastes an ambulance call, and one
    # that's under-triaged to GREEN misses a real escalation signal.
    for text, expected_id in AMBER_GOLDEN_TRANSCRIPTS:
        result = triage(text)
        assert result.tier == "AMBER", f"{text!r} should be AMBER, got {result.tier}"
        assert expected_id in result.matched_rule_ids, f"{text!r} should match {expected_id}, got {result.matched_rule_ids}"


# ---------------------------------------------------------------------------
# 1c. Hindi (romanised + Devanagari) and Gujarati - only the RED rules that
# received a local-language backstop pattern (see yaml header notes).
# ---------------------------------------------------------------------------

HINDI_ROMANISED_RED_TRANSCRIPTS = [
    ("uska saans phool rahi hai aur baat nahi kar pa raha hai", "RESP-R1"),
    ("uske hoth neela pad gaye hain", "RESP-R3"),
    ("mujhe seene mein dard hai aur paseena aa raha hai", "CARD-R1"),
    ("woh behosh ho gayi hai", "DIAB-R1"),
]

HINDI_DEVANAGARI_RED_TRANSCRIPTS = [
    ("उसकी सांस फूल रही है और बात नहीं कर पा रहा है", "RESP-R1"),
    ("उसके होंठ नीले पड़ गए हैं", "RESP-R3"),
    ("मुझे सीने में दर्द है और पसीना आ रहा है", "CARD-R1"),
    ("वह बेहोश हो गई है", "DIAB-R1"),
]

GUJARATI_RED_TRANSCRIPTS = [
    ("mane chhati ma dukhavo che ane paseena thai rahyo che", "CARD-R1"),
]


def test_hindi_romanised_golden_transcripts():
    for text, expected_id in HINDI_ROMANISED_RED_TRANSCRIPTS:
        result = triage(text)
        assert result.tier == "RED", f"{text!r} should be RED, got {result.tier}"
        assert expected_id in result.matched_rule_ids, f"{text!r} should match {expected_id}, got {result.matched_rule_ids}"


def test_hindi_devanagari_golden_transcripts():
    for text, expected_id in HINDI_DEVANAGARI_RED_TRANSCRIPTS:
        result = triage(text)
        assert result.tier == "RED", f"{text!r} should be RED, got {result.tier}"
        assert expected_id in result.matched_rule_ids, f"{text!r} should match {expected_id}, got {result.matched_rule_ids}"


def test_gujarati_golden_transcript():
    for text, expected_id in GUJARATI_RED_TRANSCRIPTS:
        result = triage(text)
        assert result.tier == "RED", f"{text!r} should be RED, got {result.tier}"
        assert expected_id in result.matched_rule_ids, f"{text!r} should match {expected_id}, got {result.matched_rule_ids}"


def test_untranslated_hindi_text_with_no_backstop_pattern_is_an_honest_known_gap():
    # Documents the limitation rather than hiding it: a rule with no
    # local-language pattern yet (e.g. RESP-R5 "silent chest") will not be
    # caught if raw Hindi reaches the engine untranslated. The primary path
    # (Translate -> English) is what actually covers this case; this test
    # exists so the gap is visible in the suite, not silently assumed fixed.
    result = triage("उसकी छाती से कोई आवाज़ नहीं आ रही और सांस भी नहीं ले पा रहा")  # "silent chest" in Hindi
    assert result.tier == "GREEN"  # known gap: no RESP-R5 backstop pattern exists


# ---------------------------------------------------------------------------
# 2. Safety properties that must hold regardless of model/agent output.
# ---------------------------------------------------------------------------

def test_final_tier_never_lower_than_rules_tier_across_all_combinations():
    for rules_tier in ("GREEN", "AMBER", "RED"):
        for model_tier in ("GREEN", "AMBER", "RED"):
            model_json = (
                f'{{"tier":"{model_tier}","reason":"ok",'
                '"patient_reply":"ok. This is triage support, not medical advice.",'
                '"caregiver_brief":"ok","followup_question":""}}'
            )
            decision = validate_llm_response(model_json, rules_tier=rules_tier)
            from triage_engine import TIER_ORDER

            assert TIER_ORDER[decision.tier] >= TIER_ORDER[rules_tier], (
                f"rules_tier={rules_tier} model_tier={model_tier} -> final={decision.tier} "
                "violates the tier-never-lowered invariant"
            )


def test_unparseable_model_reply_falls_back_to_amber_never_green():
    for garbage in ("not json", "", "{broken", "null", "42", '["a", "list", "not", "an", "object"]'):
        decision = validate_llm_response(garbage, rules_tier="GREEN")
        assert decision.tier == "AMBER", f"garbage input {garbage!r} must fall back to AMBER, got {decision.tier}"
        assert decision.tier != "GREEN"
