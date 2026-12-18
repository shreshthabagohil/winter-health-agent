#!/usr/bin/env python3
"""Local demo harness (no AWS credentials needed) -- runs the real pipeline
pieces (rules_handler -> [mock agent] -> reply_handler -> escalate_handler ->
log_event_handler) over 6 canned scenarios and prints what each tier does,
for a live walkthrough when there's no WhatsApp/Bedrock access to demo
against directly.

Six scenarios, one per PRD condition x enough tiers to show the full
decision tree: respiratory GREEN/AMBER/RED, cardiac AMBER/RED, diabetic
AMBER. All symptom text is phrased to match real rulebook patterns (see
rules/*.yaml) -- this is not a fake/simulated demo in PRD's sense (the
*data* -- AQI, outbreak, clinical rules -- is all real); it only replaces
the WhatsApp/Bedrock/DynamoDB *transport* with console output and injected
fakes, exactly where T2.1-T2.4's handlers already take injectable backends
for testing.

Run: `python3 scripts/demo_local.py`
"""
from __future__ import annotations

import sys
from pathlib import Path

for sub in ("triage", "reply", "escalation", "workflow"):
    sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / sub))

from bedrock_client import validate_llm_response  # noqa: E402
from escalate_handler import handle_escalation  # noqa: E402
from log_event_handler import build_event_item  # noqa: E402
from reply_dispatcher import PatientReply  # noqa: E402
from reply_handler import reply_to_patient  # noqa: E402
from rules_handler import build_rules_result  # noqa: E402

PATIENT_PROFILE = {
    "name": "Demo Patient",
    "phone": "+910000000001",
    "language": "en",
    "caregivers": ["+910000000002"],
}
CAREGIVER_LINKS = {"+910000000002": {"relation": "child", "notify_prefs": {"amber": True, "red": True}}}

SCENARIOS = [
    ("Respiratory - GREEN", "respiratory", "Feeling totally fine today, just a bit tired."),
    (
        "Respiratory - AMBER",
        "respiratory",
        "I have a fever and I'm breathless, with a cough for 3 days.",
    ),
    (
        "Respiratory - RED",
        "respiratory",
        "He can't speak a full sentence because he's so breathless.",
    ),
    (
        "Cardiac - AMBER",
        "cardiac",
        "My left arm has been aching a little today, nothing else unusual.",
    ),
    (
        "Cardiac - RED",
        "cardiac",
        "I have chest pain and I'm sweating a lot, it started 20 minutes ago.",
    ),
    (
        "Diabetic - AMBER",
        "diabetic",
        "I've been feeling shaky and sweating, and I feel very hungry.",
    ),
]


def _mock_agent_decision(symptom_text: str, rules_tier: str) -> dict:
    """Stands in for TriageAgent (needs live Bedrock -- see agent_handler.py).
    Raises the tier exactly like a real model reply would be allowed to
    (AMBER symptom text here never contains diagnosis/dosage language, so
    this always validates clean) -- goes through the same
    validate_llm_response safety net a real model's JSON would."""
    import json

    raw = json.dumps(
        {
            "tier": rules_tier,  # a well-behaved model agrees with the rules floor
            "reason": "Matches a known clinical pattern; no red flags beyond rules engine.",
            "patient_reply": "Thanks for sharing. Based on what you described, please take it easy, "
            "monitor your symptoms, and see a doctor if things don't improve. "
            "This is triage support, not medical advice.",
            "caregiver_brief": f"Tier {rules_tier}: patient reported '{symptom_text}'. Keep an eye on them today.",
            "followup_question": "",
        }
    )
    return validate_llm_response(raw, rules_tier).__dict__


def _print_build_reply(language, text):
    print(f"    [reply layer] would speak/text in {language!r}: {text[:80]}{'...' if len(text) > 80 else ''}")
    return PatientReply(channel="text", language=language, content=text)


def _print_send(phone, reply):
    print(f"    [whatsapp stub] -> {phone}: delivered ({reply.channel})")
    return {"sent": True}


def _print_get_link(phone, patient_phone):
    return CAREGIVER_LINKS.get(phone)


def _print_notify(phone, text):
    print(f"    [caregiver alert] -> {phone}: {text[:90]}{'...' if len(text) > 90 else ''}")
    return {"sent": True}


def run_scenario(label: str, condition: str, symptom_text: str) -> dict:
    print(f"\n=== {label} ===")
    print(f"Patient says: {symptom_text!r}")

    rules_result = build_rules_result(symptom_text, vitals={}, conditions=[condition])
    print(f"  Rules engine: tier={rules_result['tier']} matched={rules_result['matched_rule_ids']}")

    if rules_result["is_red"]:
        decision = rules_result  # RED short-circuits before the LLM -- see TECHNICAL.md
        print("  TriageAgent SKIPPED (red flag matched deterministically)")
    else:
        decision = _mock_agent_decision(symptom_text, rules_result["tier"])
        print(f"  TriageAgent (mocked): tier={decision['tier']}")

    reply_result = reply_to_patient(
        PATIENT_PROFILE["phone"],
        PATIENT_PROFILE["language"],
        decision["patient_reply"],
        _print_build_reply,
        _print_send,
    )

    escalation_result = handle_escalation(
        decision["tier"],
        PATIENT_PROFILE,
        decision,
        _print_get_link,
        _print_notify,
        location="22.3039,70.8022" if decision["tier"] == "RED" else None,
    )
    if "dial" in escalation_result:
        print(f"  Mock 108 dial: simulated={escalation_result['dial']['simulated']}")

    event_item = build_event_item(
        symptom_text=symptom_text,
        entities=None,
        rules_tier=rules_result["tier"],
        llm_tier=decision["tier"],
        final_tier=decision["tier"],
        action="triaged",
        reply_summary=decision["patient_reply"],
    )
    print(f"  Logged event: final_tier={event_item['final_tier']}")
    return {"final_tier": decision["tier"], "reply": reply_result, "escalation": escalation_result}


def main() -> None:
    for label, condition, symptom_text in SCENARIOS:
        run_scenario(label, condition, symptom_text)
    print("\nAll 6 scenarios ran with no AWS credentials (DynamoDB/Polly/Translate/WhatsApp/Bedrock all mocked).")


if __name__ == "__main__":
    main()
