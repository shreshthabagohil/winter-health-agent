"""Web fallback ingest (EXECUTION.md T0.2's risk mitigation: "a one-page web
app with a record button -> API Gateway -> same workflow"). This Lambda is
the API Gateway target; it starts the *exact same* TriageWorkflow Express
state machine via StartSyncExecution, just from a text box or an uploaded
recording instead of WhatsApp -- the workflow's HasAudio Choice state
(infra/statemachine/triage_workflow.asl.json) already branches on whether
`audio_s3_uri` is present.

`build_execution_input` is the one piece of real, testable logic: validating
and shaping the untrusted HTTP request body into the workflow's input shape.
`lambda_handler` is thin AWS glue (API Gateway proxy parsing +
StartSyncExecution), untested here for the same reason as every other
*_handler.py's lambda_handler in this package -- no AWS access in this
sandbox.
"""
from __future__ import annotations

from typing import Optional


class InvalidWebRequest(Exception):
    """Raised when the web request is missing a required field."""


def build_execution_input(body: dict) -> dict:
    """`body` is the parsed JSON from the web page's POST. Must have
    `phone` (the already-seeded demo patient, same as WhatsApp) and either
    `text` or `audio_s3_uri` (never both, never neither)."""
    phone = body.get("phone")
    if not phone:
        raise InvalidWebRequest("missing 'phone'")

    text = body.get("text")
    audio_s3_uri = body.get("audio_s3_uri")
    if bool(text) == bool(audio_s3_uri):
        raise InvalidWebRequest("provide exactly one of 'text' or 'audio_s3_uri'")

    execution_input = {"phone": phone, "vitals": body.get("vitals") or {}}
    if text:
        execution_input["text"] = text
    else:
        execution_input["audio_s3_uri"] = audio_s3_uri
    location: Optional[str] = body.get("location")
    if location:
        execution_input["location"] = location
    return execution_input


def _cors_response(status_code: int, body: dict) -> dict:
    import json

    return {
        # No Access-Control-Allow-* headers here: HttpApi's own
        # CorsConfiguration (infra/template.yaml, restricted to this stack's
        # website origin) is authoritative. A Lambda-set "*" would override
        # that restriction for real browser requests.
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def lambda_handler(event, context):  # pragma: no cover - thin AWS glue, needs real Step Functions
    import json
    import os

    import boto3

    try:
        body = json.loads(event.get("body") or "{}")
        execution_input = build_execution_input(body)
    except (InvalidWebRequest, json.JSONDecodeError) as exc:
        return _cors_response(400, {"error": str(exc)})

    sfn = boto3.client("stepfunctions")
    result = sfn.start_sync_execution(
        stateMachineArn=os.environ["STATE_MACHINE_ARN"],
        input=json.dumps(execution_input),
    )
    if result["status"] != "SUCCEEDED":
        return _cors_response(502, {"error": "triage workflow did not complete", "status": result["status"]})

    output = json.loads(result["output"])
    return _cors_response(
        200,
        {
            "final_tier": output.get("final_tier"),
            "reply_summary": output.get("reply_summary"),
        },
    )
