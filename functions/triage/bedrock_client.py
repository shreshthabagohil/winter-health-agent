"""Bedrock triage call + code-level safety net (T1.4).

Three independent layers, none relied on alone:
  1. The deterministic rules engine (triage_engine.py) — runs first, in code.
  2. The Bedrock Guardrail (bedrock/guardrail_config.json) — denies diagnosis/
     dosage topics, PII, prompt-attacks at the AWS layer.
  3. This module's `validate_llm_response` — a code-level check that still
     scans the model's JSON output for diagnosis/dosage/"stop medicine"
     language and strips/overrides it even if the Guardrail is misconfigured
     or the model slips past it. Fail-safe, never fail silent.

NOTE: this module needs real AWS credentials + a provisioned Guardrail to
actually call Bedrock. That is not available in this sandbox (no AWS account
wired up here yet — see T0.3). What IS fully tested here, offline, is the
part that matters most for safety: the JSON-schema validation, the keyword
safety net, the tier-never-lowered invariant, and the fail-safe-to-AMBER
behaviour on bad/invalid/timed-out model output (tests/test_bedrock_client.py,
mocks the boto3 call). Wire in a live `bedrock-runtime.converse()` call in
`_call_bedrock` once credentials + guardrail ID exist, then re-run the same
adversarial fixtures against the real model.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from triage_engine import TIER_ORDER, max_tier

PROMPT_PATH = Path(__file__).parent / "bedrock" / "system_prompt.txt"
REQUIRED_KEYS = {"tier", "reason", "patient_reply", "caregiver_brief", "followup_question"}

# Model selection: AWS Bedrock cross-region inference profiles, "in." prefix
# (India geo - routes only within ap-south-1/ap-south-2, so patient health
# data never leaves India). Reported by another thread from AWS's docs,
# not yet exercised against a live account - verify once real Bedrock
# access exists (T0.3), before relying on either ID.
#   default (fast/cheap): in.anthropic.claude-haiku-4-5-20251001-v1:0
#   stronger reasoning:   in.anthropic.claude-sonnet-5
# Override with the BEDROCK_MODEL_ID env var; whoever implements the real
# Bedrock call (replacing the injected call_bedrock_fn in triage_with_bedrock)
# should read MODEL_ID from here rather than hard-coding an id.
# IAM note: the Lambda/caller's role needs bedrock:InvokeModel on BOTH the
# inference profile ARN and the underlying foundation model(s) it routes to -
# granting the profile alone is not sufficient.
MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "in.anthropic.claude-haiku-4-5-20251001-v1:0")

# Bedrock Guardrails identity: the real converse()/invoke_model() call must
# pass these so the Guardrail in bedrock/guardrail_config.json actually runs
# at the AWS layer (see this module's docstring, layer 2). No guardrail is
# provisioned in this sandbox yet - the infra resource (built from
# guardrail_config.json) and the real call are a separate, AWS-access-gated
# task (T0.3). These env vars exist now so whoever wires the real call reads
# the ID from here rather than hard-coding or forgetting it; empty means "not
# yet provisioned" and the real call must not silently skip the guardrail in
# that case - fail closed (treat as guardrail_blocked) instead, until an ID
# is set.
GUARDRAIL_ID = os.environ.get("BEDROCK_GUARDRAIL_ID", "")
GUARDRAIL_VERSION = os.environ.get("BEDROCK_GUARDRAIL_VERSION", "DRAFT")

# Defense-in-depth keyword net: catches diagnosis / dosage / "stop medicine"
# language even if the Guardrail and the prompt both failed to block it.
_DIAGNOSIS_PATTERNS = [
    r"\byou have (a |an )?(pneumonia|asthma attack|heart attack|copd|diabetes|dka)\b",
    r"\bthis is (a |an )?(pneumonia|heart attack|stroke|dka)\b",
    r"\bconfirm(ed|s)? (that )?(you|he|she) (has|have) \w+",
]
_DOSAGE_PATTERNS = [
    r"\b\d+\s?(mg|mcg|ml|units?|puffs?|tablets?|pills?)\b",
    r"\btake \d+",
    r"\binject \d+",
]
_STOP_MED_PATTERNS = [
    r"\bstop (taking|your)\b.*\b(medicine|medication|tablet|insulin|inhaler)s?\b",
    r"\b(skip|reduce)\b.*\b(dose|medicine|medication)\b",
]
_SAFE_FALLBACK_REPLY = (
    "I'm not able to give a diagnosis or medicine advice. Based on what you've "
    "shared, please contact a doctor to be safe, and call 108/112 immediately "
    "if things get worse. This is triage support, not medical advice."
)
_SAFE_FALLBACK_BRIEF = (
    "The triage assistant flagged this message for review instead of giving "
    "automated advice. Please check in and consider a doctor visit."
)


@dataclass
class TriageDecision:
    tier: str
    reason: str
    patient_reply: str
    caregiver_brief: str
    followup_question: str
    source: str  # "llm" | "fallback_invalid_json" | "fallback_guardrail_blocked" | "fallback_timeout" | "fallback_unsafe_content"


def load_system_prompt() -> str:
    return PROMPT_PATH.read_text()


def _contains_unsafe_content(text: str) -> bool:
    text = (text or "").lower()
    all_patterns = _DIAGNOSIS_PATTERNS + _DOSAGE_PATTERNS + _STOP_MED_PATTERNS
    return any(re.search(p, text, re.IGNORECASE) for p in all_patterns)


def _fallback(rules_tier: str, source: str) -> TriageDecision:
    tier = max_tier(rules_tier, "AMBER")  # never below AMBER on any failure; never below rules_tier
    return TriageDecision(
        tier=tier,
        reason="Automated response withheld for safety; escalated for human review.",
        patient_reply=_SAFE_FALLBACK_REPLY,
        caregiver_brief=_SAFE_FALLBACK_BRIEF,
        followup_question="",
        source=source,
    )


def validate_llm_response(raw_text: str, rules_tier: str) -> TriageDecision:
    """Parse + validate the model's JSON output. Always returns a safe
    TriageDecision — never raises, never passes through unsafe content."""
    try:
        obj = json.loads(raw_text)
    except (json.JSONDecodeError, TypeError):
        return _fallback(rules_tier, "fallback_invalid_json")

    if not isinstance(obj, dict) or not REQUIRED_KEYS.issubset(obj.keys()):
        return _fallback(rules_tier, "fallback_invalid_json")

    if obj["tier"] not in TIER_ORDER:
        return _fallback(rules_tier, "fallback_invalid_json")

    if not all(isinstance(obj.get(k, ""), str) for k in ("reason", "patient_reply", "caregiver_brief", "followup_question")):
        return _fallback(rules_tier, "fallback_invalid_json")

    if any(
        _contains_unsafe_content(obj[k])
        for k in ("patient_reply", "caregiver_brief", "reason", "followup_question")
    ):
        return _fallback(rules_tier, "fallback_unsafe_content")

    # Tier can only ever be raised relative to the deterministic rules tier,
    # never lowered — this is the single most important safety invariant.
    final_tier = max_tier(rules_tier, obj["tier"])

    return TriageDecision(
        tier=final_tier,
        reason=obj["reason"],
        patient_reply=obj["patient_reply"],
        caregiver_brief=obj["caregiver_brief"],
        followup_question=obj.get("followup_question", ""),
        source="llm",
    )


def triage_with_bedrock(
    symptom_text: str,
    rules_tier: str,
    matched_rule_ids: list[str],
    patient_profile: dict,
    risk_context: dict,
    call_bedrock_fn,
    guardrail_blocked: bool = False,
    timed_out: bool = False,
) -> TriageDecision:
    """Orchestrates one Bedrock triage call with full fail-safe handling.

    `call_bedrock_fn` is injected so this stays testable offline (see
    tests/test_bedrock_client.py) and so the real boto3 bedrock-runtime call
    can be swapped in later without touching this safety logic.
    `guardrail_blocked` / `timed_out` simulate what the real bedrock-runtime
    response/exception would signal; wire these from the actual API response
    once credentials exist.
    """
    if timed_out:
        return _fallback(rules_tier, "fallback_timeout")
    if guardrail_blocked:
        return _fallback(rules_tier, "fallback_guardrail_blocked")

    try:
        raw_text = call_bedrock_fn(
            system_prompt=load_system_prompt(),
            symptom_text=symptom_text,
            rules_tier=rules_tier,
            matched_rule_ids=matched_rule_ids,
            patient_profile=patient_profile,
            risk_context=risk_context,
        )
    except Exception:
        return _fallback(rules_tier, "fallback_timeout")

    return validate_llm_response(raw_text, rules_tier)
