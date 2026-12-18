"""Step Functions state: Reply (T2.1/TECHNICAL.md step 9).

Thin composition of the already-tested reply_dispatcher (language routing)
and whatsapp_sender (delivery) -- kept as its own state so the ASL can run
it identically regardless of tier (GREEN/AMBER/RED all reply to the patient;
only AMBER/RED additionally fan out to Escalate).
"""
from __future__ import annotations

from typing import Callable

from reply_dispatcher import PatientReply, build_patient_reply
from whatsapp_sender import send_patient_reply


def reply_to_patient(
    phone: str,
    language: str,
    english_text: str,
    build_reply_fn: Callable[..., PatientReply] = build_patient_reply,
    send_fn: Callable[[str, PatientReply], dict] = send_patient_reply,
) -> dict:
    reply = build_reply_fn(language, english_text)
    return send_fn(phone, reply)


def lambda_handler(event, context):  # pragma: no cover - thin AWS glue (real Polly/Translate/WhatsApp)
    return reply_to_patient(
        phone=event["phone"],
        language=event["language"],
        english_text=event["patient_reply"],
    )
