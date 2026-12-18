"""Step Functions state: TriageAgent (T2.1/TECHNICAL.md step 7). Only
reached when RulesCheck did NOT return RED (see the ASL's IsRed Choice
state) -- a RED-flagged message skips the LLM entirely and goes straight to
Escalate, per TECHNICAL.md's "Key safety design".

This is pure AWS glue around the Brain thread's already-tested
functions/triage/strands_agent.py (Strands Agent + Bedrock) -- no new
safety logic lives here; run_triage_agent already enforces
tier-never-lowered and fails safe to AMBER. Needs real Bedrock model access
+ credentials, neither available in this sandbox (see T0.3 in EXECUTION.md),
so this module has no unit tests of its own -- strands_agent.py's tests
already cover everything this wrapper calls.

Tool backends: wired to the real risk/notify data sources (not the
make_tools() stub defaults), same closure pattern as escalate_handler.py.
The agent's own `escalate` tool only mock-dials 108 -- it does NOT also
notify caregivers, since the workflow's own Escalate Parallel state
(escalate_handler.py) already does that with full cedar_authz consent
checks after this Lambda returns; duplicating it here would double-alert.
"""
from __future__ import annotations


def lambda_handler(event, context):  # pragma: no cover - thin AWS glue, needs live Bedrock access
    from strands_agent import build_triage_agent, run_triage_agent, make_tools
    from risk_lookup_adapter import real_risk_lookup
    from whatsapp_sender import send_patient_reply
    from reply_dispatcher import PatientReply
    from ambulance_mock import mock_dial_108

    def risk_lookup_fn(city: str) -> dict:
        return real_risk_lookup(city or event.get("city"))

    def notify_caregiver_fn(caregiver_phone: str, brief: str) -> dict:
        return send_patient_reply(caregiver_phone, PatientReply(channel="text", language="en", content=brief))

    def escalate_fn(patient_id, location, reason) -> dict:
        return mock_dial_108(patient_id, reason, location=location or event.get("location"))

    tools = make_tools(risk_lookup_fn=risk_lookup_fn, notify_caregiver_fn=notify_caregiver_fn, escalate_fn=escalate_fn)
    agent = build_triage_agent(tools=tools)
    decision = run_triage_agent(agent, event["symptom_text_en"], event["rules_tier"])
    return {
        "tier": decision.tier,
        "reason": decision.reason,
        "patient_reply": decision.patient_reply,
        "caregiver_brief": decision.caregiver_brief,
        "followup_question": decision.followup_question,
        "source": decision.source,
    }
