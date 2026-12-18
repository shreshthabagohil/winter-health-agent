import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "reply"))
sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "workflow"))

from reply_dispatcher import PatientReply  # noqa: E402
from reply_handler import reply_to_patient  # noqa: E402


def test_reply_to_patient_builds_then_sends():
    build_calls = []
    send_calls = []

    def build_reply_fn(language, text):
        build_calls.append((language, text))
        return PatientReply(channel="text", language=language, content=text)

    def send_fn(phone, reply):
        send_calls.append((phone, reply))
        return {"sent": True}

    result = reply_to_patient(
        "+919999999999", "gu", "Please see a doctor.", build_reply_fn, send_fn
    )

    assert build_calls == [("gu", "Please see a doctor.")]
    assert send_calls[0][0] == "+919999999999"
    assert result == {"sent": True}
