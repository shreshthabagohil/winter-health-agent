import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "reply"))

from reply_dispatcher import PatientReply  # noqa: E402
from whatsapp_sender import send_patient_reply  # noqa: E402


def test_voice_reply_sent_as_audio_payload():
    captured = {}

    def fake_send(phone, payload):
        captured["phone"] = phone
        captured["payload"] = payload
        return {"sent": True}

    reply = PatientReply(channel="voice", language="hi", content=b"audio-bytes")
    result = send_patient_reply("+919999999999", reply, fake_send)

    assert captured["phone"] == "+919999999999"
    assert captured["payload"] == {"kind": "audio", "audio_bytes": b"audio-bytes", "language": "hi"}
    assert result["sent"] is True
    assert result["degraded"] is False


def test_text_reply_sent_as_text_payload_and_carries_degraded_note():
    def fake_send(phone, payload):
        return {"sent": True}

    reply = PatientReply(
        channel="text", language="en", content="hello", degraded=True, note="fallback"
    )
    result = send_patient_reply("+919999999999", reply, fake_send)

    assert result["degraded"] is True
    assert result["reply_note"] == "fallback"


def test_stub_backend_reports_not_sent():
    reply = PatientReply(channel="text", language="en", content="hello")
    result = send_patient_reply("+919999999999", reply)

    assert result["sent"] is False
    assert "T0.2" in result["note"]
