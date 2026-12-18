"""Send a routed PatientReply (reply_dispatcher.py) out over WhatsApp.

The actual WhatsApp channel (AWS End User Messaging Social / Meta WABA) is
T0.2's spike, owned by a different thread, and needs a real phone number +
Meta account that doesn't exist in this sandbox. This module is the
Plumbing-side contract for it: a real `send_fn(phone, payload) -> dict`
backend can be dropped in here the moment T0.2 lands, without touching
reply_dispatcher.py's routing logic or its tests.
"""
from __future__ import annotations

from typing import Callable

from reply_dispatcher import PatientReply


def _stub_send(phone: str, payload: dict) -> dict:
    return {
        "sent": False,
        "phone": phone,
        "payload_kind": payload["kind"],
        "note": "stub: real WhatsApp send is T0.2 (channel spike), not wired yet",
    }


def send_patient_reply(
    phone: str,
    reply: PatientReply,
    send_fn: Callable[[str, dict], dict] = _stub_send,
) -> dict:
    """Build the WhatsApp payload for `reply` and hand it to `send_fn`.

    Voice replies are sent as an audio message; text replies as a plain
    WhatsApp text message. `reply.degraded`/`reply.note` are passed through
    unsent (as metadata) so a caller logging this event can see when a
    patient got an English fallback instead of their own language.
    """
    if reply.channel == "voice":
        payload = {"kind": "audio", "audio_bytes": reply.content, "language": reply.language}
    else:
        payload = {"kind": "text", "text": reply.content, "language": reply.language}

    result = send_fn(phone, payload)
    result["degraded"] = reply.degraded
    result["reply_note"] = reply.note  # separate from send_fn's own "note", if any
    return result
