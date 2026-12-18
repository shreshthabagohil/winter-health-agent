"""Step Functions state: RulesCheck (T2.1/TECHNICAL.md step 6).

Thin wrapper around the already-tested deterministic triage_engine.triage --
this module's only job is shaping the Step Functions event in/out so the
ASL's Choice state ("IsRed?") can branch on a plain `tier` string without
reaching into a dataclass.
"""
from __future__ import annotations

from triage_engine import triage

# Shown only when RulesCheck matches RED: the ASL's IsRed Choice state sends
# this straight to Escalate, skipping the LLM entirely (TECHNICAL.md "Key
# safety design"). A RED patient reply must never depend on model output,
# so this is a fixed, pre-reviewed safe message, not a template the LLM fills in.
RED_PATIENT_REPLY = (
    "This sounds serious. Please stay calm, sit upright if you can breathe "
    "easier that way, and keep your phone nearby. We are alerting your "
    "emergency contact now and arranging help. If you can, call 108/112 "
    "yourself right away too."
)
RED_CAREGIVER_BRIEF_PREFIX = "RED alert: "


def build_rules_result(symptom_text: str, vitals: dict, conditions: list[str]) -> dict:
    result = triage(symptom_text, vitals=vitals, conditions=conditions)
    is_red = result.tier == "RED"
    output = {
        "tier": result.tier,
        "matched_rule_ids": result.matched_rule_ids,
        "is_red": is_red,
    }
    if is_red:
        output["patient_reply"] = RED_PATIENT_REPLY
        output["caregiver_brief"] = (
            f"{RED_CAREGIVER_BRIEF_PREFIX}matched rules {result.matched_rule_ids} "
            f"on: {symptom_text!r}"
        )
        output["reason"] = "Deterministic red-flag rule matched; escalating immediately."
    return output


def lambda_handler(event, context):  # pragma: no cover - thin AWS glue (loads YAML rulebooks from disk)
    return build_rules_result(
        symptom_text=event["symptom_text_en"],
        vitals=event.get("vitals", {}),
        conditions=event.get("conditions"),
    )
