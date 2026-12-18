"""Step Functions state: LogEvent (T2.1/TECHNICAL.md step 10, final state).

Shapes the workflow's accumulated state into the EVENT# item schema
(TECHNICAL.md section 3) and writes it via the already-tested data_layer.
Kept as a pure shaping function + thin DynamoDB-writing wrapper, same split
as every other workflow handler in this package.
"""
from __future__ import annotations

from typing import Optional


def build_event_item(
    symptom_text: str,
    entities: Optional[dict],
    rules_tier: str,
    llm_tier: str,
    final_tier: str,
    action: str,
    reply_summary: str,
) -> dict:
    return {
        "transcript": symptom_text,
        "entities": entities or {},
        "rules_tier": rules_tier,
        "llm_tier": llm_tier,
        "final_tier": final_tier,
        "action": action,
        "reply": reply_summary,
    }


def lambda_handler(event, context):  # pragma: no cover - thin AWS glue, no sandbox AWS access
    from data_layer import PatientRepo, get_table

    repo = PatientRepo(get_table())
    item = build_event_item(
        symptom_text=event["symptom_text"],
        entities=event.get("entities"),
        rules_tier=event["rules_tier"],
        llm_tier=event.get("llm_tier", "n/a"),
        final_tier=event["final_tier"],
        action=event["action"],
        reply_summary=event.get("reply_summary", ""),
    )
    return repo.put_event(event["phone"], item)
