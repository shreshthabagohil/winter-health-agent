"""Tests for the Strands Agents triage wrapper.

No AWS/Bedrock access in this sandbox, so the Agent is built with
model=None and its real tool-calling loop is never invoked here. What IS
tested: the four tools work standalone (rulebook_check against the real
rule engine; risk_lookup/notify_caregiver/escalate with their injectable
backends), the agent/tool wiring builds without error, and
run_triage_agent's fail-safe behaviour (reusing bedrock_client's already
-tested validate_llm_response) holds for this call path too.
"""
import sys
from pathlib import Path

import pytest

pytest.importorskip("strands", reason="strands-agents not installed in this sandbox (see functions/triage/requirements.txt)")

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "triage"))
from strands_agent import (  # noqa: E402
    build_triage_agent,
    make_tools,
    run_triage_agent,
)


def test_rulebook_check_tool_matches_a_red_rule():
    tools = make_tools()
    rulebook_check = tools[0]
    result = rulebook_check("She had a seizure and is not responding")
    assert result["tier"] == "RED"
    assert "DIAB-R1" in result["matched_rule_ids"]
    assert result["sources"]


def test_rulebook_check_tool_green_on_no_match():
    tools = make_tools()
    rulebook_check = tools[0]
    result = rulebook_check("Feeling fine, just a routine check-in.")
    assert result["tier"] == "GREEN"
    assert result["matched_rule_ids"] == []


def test_risk_lookup_default_stub_is_honest_about_being_a_stub():
    tools = make_tools()
    risk_lookup = tools[1]
    result = risk_lookup("Bangalore")
    assert result["city"] == "Bangalore"
    assert "stub" in result["note"]


def test_risk_lookup_injected_backend_is_used():
    tools = make_tools(risk_lookup_fn=lambda city: {"city": city, "aqi": 210})
    risk_lookup = tools[1]
    assert risk_lookup("Ahmedabad") == {"city": "Ahmedabad", "aqi": 210}


def test_notify_caregiver_injected_backend_is_used():
    sent = {}

    def fake_send(phone, brief):
        sent["phone"] = phone
        sent["brief"] = brief
        return {"sent": True}

    tools = make_tools(notify_caregiver_fn=fake_send)
    notify_caregiver = tools[2]
    result = notify_caregiver("+911234567890", "RED event, ambulance called")
    assert result == {"sent": True}
    assert sent == {"phone": "+911234567890", "brief": "RED event, ambulance called"}


def test_escalate_injected_backend_is_used():
    tools = make_tools(escalate_fn=lambda pid, loc, reason: {"escalated": True, "pid": pid})
    escalate = tools[3]
    result = escalate("patient-1", "chest pain with fainting", location="12.9,77.6")
    assert result == {"escalated": True, "pid": "patient-1"}


def test_build_triage_agent_wires_four_tools_without_aws_access():
    agent = build_triage_agent(model=None)
    # Wiring succeeded (no exception) and the agent holds exactly 4 tools.
    assert len(agent.tool_names) == 4
    assert set(agent.tool_names) == {"rulebook_check", "risk_lookup", "notify_caregiver", "escalate"}


def test_run_triage_agent_passes_through_well_formed_output():
    agent = build_triage_agent(model=None)
    good_json = (
        '{"tier": "AMBER", "reason": "ok", "patient_reply": "Please see a doctor today. '
        'This is triage support, not medical advice.", "caregiver_brief": "AMBER tier.", '
        '"followup_question": ""}'
    )
    decision = run_triage_agent(
        agent, "some symptom", rules_tier="GREEN",
        agent_invoke_fn=lambda a, text: good_json,
    )
    assert decision.tier == "AMBER"
    assert decision.source == "llm"


def test_run_triage_agent_never_lowers_a_red_rules_tier():
    agent = build_triage_agent(model=None)
    agent_says_green = (
        '{"tier": "GREEN", "reason": "seems fine", "patient_reply": "You seem okay. '
        'This is triage support, not medical advice.", "caregiver_brief": "all good", '
        '"followup_question": ""}'
    )
    decision = run_triage_agent(
        agent, "can't speak a full sentence", rules_tier="RED",
        agent_invoke_fn=lambda a, text: agent_says_green,
    )
    assert decision.tier == "RED"


def test_run_triage_agent_fails_safe_on_exception():
    agent = build_triage_agent(model=None)

    def boom(a, text):
        raise TimeoutError("agent loop timed out")

    decision = run_triage_agent(agent, "some symptom", rules_tier="GREEN", agent_invoke_fn=boom)
    assert decision.tier == "AMBER"
    assert decision.source == "fallback_invalid_json"
