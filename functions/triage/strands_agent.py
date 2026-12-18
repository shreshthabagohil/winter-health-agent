"""Strands Agents wrapper for the triage agent loop (TECHNICAL.md row 17:
"Strands Agents (AWS open source, organiser-listed) - the triage agent loop:
Bedrock model + tools (risk lookup, rulebook, notify caregiver, escalate)").

The deterministic red-flag rules engine (triage_engine.py) still runs BEFORE
this agent, same as the raw Bedrock path in bedrock_client.py. This module
reuses bedrock_client.validate_llm_response() for the final step so the
safety net and the tier-never-lowered invariant
(final_tier = max(rules_tier, agent_tier)) stay a single, already-tested
implementation instead of a second copy of it.

No AWS credentials/Bedrock access exist in this sandbox (see
bedrock_client.py's module docstring), and the risk-lookup, caregiver-notify
and escalate backends (real AQI/weather fetch, WhatsApp send, ambulance
mock-dial) are owned by other build threads (T1.2 Data, T2.3 Plumbing) and
not built yet. The four tools below are real Strands @tool functions with
injectable backends, so this module is fully testable today - only the
injected backend needs to change once those other pieces and AWS access
exist.
"""
from __future__ import annotations

from typing import Callable, Optional

from strands import Agent, tool

from bedrock_client import PROMPT_PATH, TriageDecision, validate_llm_response
from triage_engine import triage as run_rules


# --- Injectable backends (stubs until T1.2/T2.3 are built) -----------------

def _stub_risk_lookup(city: str) -> dict:
    return {
        "city": city,
        "aqi": None,
        "temp_min_c": None,
        "outbreak_level": None,
        "note": "stub: real AQI/weather/outbreak fetch is T1.2 (Data thread), not wired yet",
    }


def _stub_notify_caregiver(caregiver_phone: str, brief: str) -> dict:
    return {
        "sent": False,
        "caregiver_phone": caregiver_phone,
        "brief": brief,
        "note": "stub: real WhatsApp send is T2.3 (Plumbing thread), not wired yet",
    }


def _stub_escalate(patient_id: str, location: Optional[str], reason: str) -> dict:
    return {
        "escalated": False,
        "patient_id": patient_id,
        "location": location,
        "reason": reason,
        "note": "stub: real 108 mock-dial is T2.3 (Plumbing thread), not wired yet",
    }


def make_tools(
    risk_lookup_fn: Callable[[str], dict] = _stub_risk_lookup,
    notify_caregiver_fn: Callable[[str, str], dict] = _stub_notify_caregiver,
    escalate_fn: Callable[[str, Optional[str], str], dict] = _stub_escalate,
) -> list:
    """Build the four Strands tools, with the given backends injected."""

    @tool
    def rulebook_check(symptom_text: str, conditions: Optional[list[str]] = None) -> dict:
        """Check symptom text against the deterministic triage rulebook.

        Use this to ground your reasoning in the same source-cited rules
        that already ran before you were invoked - do not invent your own
        clinical criteria.
        """
        result = run_rules(symptom_text, conditions=conditions)
        return {
            "tier": result.tier,
            "matched_rule_ids": result.matched_rule_ids,
            "sources": [r.source for r in result.matched_rules],
        }

    @tool
    def risk_lookup(city: str) -> dict:
        """Look up the patient's local winter risk (AQI, cold, outbreak level) for a city."""
        return risk_lookup_fn(city)

    @tool
    def notify_caregiver(caregiver_phone: str, brief: str) -> dict:
        """Send a structured brief to the patient's remote caregiver."""
        return notify_caregiver_fn(caregiver_phone, brief)

    @tool
    def escalate(patient_id: str, reason: str, location: Optional[str] = None) -> dict:
        """Escalate a RED-tier event: mock-dial the ambulance and alert the caregiver with location."""
        return escalate_fn(patient_id, location, reason)

    return [rulebook_check, risk_lookup, notify_caregiver, escalate]


def build_triage_agent(model=None, tools: Optional[list] = None) -> Agent:
    """Construct the Strands triage Agent.

    `model` is a strands Model (e.g. strands.models.BedrockModel(...)) -
    left for the caller to provide so this module never hard-codes a
    specific model/region/credential, none of which exist in this sandbox.
    Pass model=None to build/inspect the agent's wiring without AWS access
    (it cannot be invoked for real until a model is supplied).
    """
    system_prompt = PROMPT_PATH.read_text() + (
        "\n\nYou have tools: rulebook_check, risk_lookup, notify_caregiver, escalate. "
        "Use rulebook_check to ground your reasoning in the cited rules. Call "
        "notify_caregiver for AMBER/RED events and escalate for RED events before "
        "producing your final JSON answer."
    )
    return Agent(model=model, tools=tools or make_tools(), system_prompt=system_prompt)


def run_triage_agent(
    agent: Agent,
    symptom_text: str,
    rules_tier: str,
    agent_invoke_fn: Optional[Callable[[Agent, str], str]] = None,
) -> TriageDecision:
    """Invoke the agent and apply the same fail-safe validation as the raw
    Bedrock path: never lowers rules_tier, strips diagnosis/dosage/
    stop-medicine language, fails safe to AMBER on any error or malformed
    output (an exception or empty text fails validate_llm_response's JSON
    parse, which already fails safe - see bedrock_client.py).
    """
    invoke = agent_invoke_fn or (lambda a, text: str(a(text)))
    try:
        raw_text = invoke(agent, symptom_text)
    except Exception:
        raw_text = ""
    return validate_llm_response(raw_text, rules_tier)
