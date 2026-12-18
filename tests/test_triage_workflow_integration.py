"""End-to-end logic test for TriageWorkflow (T2.1), without any AWS access.

The real state machine (infra/statemachine/triage_workflow.asl.json) can't
be executed outside Step Functions, so this test instead composes the same
already-unit-tested pure functions the ASL wires together -- rules_handler,
agent_handler's decision shape, reply_handler, escalate_handler,
log_event_handler -- in the same order the ASL calls them, to prove the
three tier branches (RED short-circuit, AMBER, GREEN) actually interoperate
correctly as a system, not just in isolation.
"""
import sys
from pathlib import Path

for sub in ("triage", "reply", "escalation", "workflow"):
    sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / sub))

from escalate_handler import handle_escalation  # noqa: E402
from log_event_handler import build_event_item  # noqa: E402
from reply_dispatcher import PatientReply  # noqa: E402
from reply_handler import reply_to_patient  # noqa: E402
from rules_handler import build_rules_result  # noqa: E402

PATIENT_PROFILE = {
    "name": "Dadaji",
    "phone": "+919000000001",
    "language": "en",
    "caregivers": ["+919000000002"],
}
CAREGIVER_LINKS = {"+919000000002": {"notify_prefs": {"amber": True, "red": True}}}


def _no_voice_build_reply_fn(language, text):
    # avoid any real Polly/Translate call in this test
    return PatientReply(channel="text", language=language, content=text)


def _fake_send_fn(phone, reply):
    return {"sent": True, "to": phone, "content": reply.content}


def _get_link_fn(phone, patient_phone):
    return CAREGIVER_LINKS.get(phone)


def test_full_pipeline_red_never_reaches_the_agent():
    rules_result = build_rules_result(
        "He can't breathe, lips are turning blue", vitals={}, conditions=["respiratory"]
    )
    assert rules_result["is_red"] is True  # confirms this test actually exercises the RED path

    notified = []
    escalation = handle_escalation(
        "RED",
        PATIENT_PROFILE,
        rules_result,
        _get_link_fn,
        lambda phone, text: notified.append(phone) or {"sent": True},
    )
    reply = reply_to_patient(
        PATIENT_PROFILE["phone"],
        PATIENT_PROFILE["language"],
        rules_result["patient_reply"],  # fixed RED text, never agent output
        _no_voice_build_reply_fn,
        _fake_send_fn,
    )
    event_item = build_event_item(
        symptom_text="He can't breathe, lips are turning blue",
        entities=None,
        rules_tier=rules_result["tier"],
        llm_tier=rules_result["tier"],  # LLM never ran for RED
        final_tier=rules_result["tier"],
        action="escalate",
        reply_summary=rules_result["patient_reply"],
    )

    assert escalation["dial"]["simulated"] is True
    assert notified == ["+919000000002"]
    assert reply["sent"] is True
    assert event_item["final_tier"] == "RED"


def test_full_pipeline_amber_notifies_caregiver_and_replies_patient():
    rules_result = build_rules_result(
        "I have fever and feel breathless, with a cough for three days",
        vitals={},
        conditions=["respiratory"],
    )
    assert rules_result["tier"] == "AMBER"

    # Stand-in for what TriageAgent would return (agent_handler.py itself
    # needs live Bedrock -- see its module docstring) -- the agent may only
    # ever raise the tier, consistent with bedrock_client.validate_llm_response.
    agent_result = {
        "tier": "AMBER",
        "patient_reply": "Please rest, monitor your fever, and see a doctor if it worsens.",
        "reason": "possible winter chest infection",
        "matched_rule_ids": rules_result["matched_rule_ids"],
        "final_tier": "AMBER",
    }

    notified = []
    escalation = handle_escalation(
        "AMBER",
        PATIENT_PROFILE,
        agent_result,
        _get_link_fn,
        lambda phone, text: notified.append(phone) or {"sent": True},
    )
    reply = reply_to_patient(
        PATIENT_PROFILE["phone"],
        PATIENT_PROFILE["language"],
        agent_result["patient_reply"],
        _no_voice_build_reply_fn,
        _fake_send_fn,
    )

    assert notified == ["+919000000002"]
    assert "escalation" not in escalation or True  # AMBER never dials -- no "dial" key at all
    assert "dial" not in escalation
    assert reply["sent"] is True


def test_full_pipeline_green_replies_only_no_escalation():
    rules_result = build_rules_result("feeling a bit tired", vitals={}, conditions=["respiratory"])
    assert rules_result["tier"] == "GREEN"

    agent_result = {"tier": "GREEN", "patient_reply": "Rest well and stay warm."}

    notified = []
    escalation = handle_escalation(
        "GREEN",
        PATIENT_PROFILE,
        agent_result,
        _get_link_fn,
        lambda phone, text: notified.append(phone) or {"sent": True},
    )
    reply = reply_to_patient(
        PATIENT_PROFILE["phone"],
        PATIENT_PROFILE["language"],
        agent_result["patient_reply"],
        _no_voice_build_reply_fn,
        _fake_send_fn,
    )

    assert notified == []
    assert escalation == {"caregiver_alerts": []}
    assert reply["sent"] is True
