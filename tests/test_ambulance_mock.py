import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "escalation"))

from ambulance_mock import DEMO_DISCLAIMER, mock_dial_108  # noqa: E402


def test_mock_dial_is_always_marked_simulated():
    result = mock_dial_108(patient_id="+91999", reason="chest pain, RED")
    assert result["simulated"] is True
    assert result["disclaimer"] == DEMO_DISCLAIMER


def test_mock_dial_carries_location_and_reason():
    result = mock_dial_108(patient_id="+91999", reason="chest pain, RED", location="22.30,70.80")
    assert result["location"] == "22.30,70.80"
    assert result["reason"] == "chest pain, RED"
    assert result["patient_id"] == "+91999"


def test_missing_location_is_explicit_none_not_dropped():
    result = mock_dial_108(patient_id="+91999", reason="chest pain, RED")
    assert result["location"] is None


def test_injected_dial_fn_is_used_and_still_marked_simulated():
    calls = []

    def fake_dial(demo_number, patient_id, reason):
        calls.append((demo_number, patient_id, reason))
        return {"dialed": True}

    result = mock_dial_108(
        patient_id="+91999", reason="chest pain, RED", dial_fn=fake_dial, demo_number="+911234"
    )

    assert calls == [("+911234", "+91999", "chest pain, RED")]
    assert result["dialed"] is True
    assert result["simulated"] is True  # never relabelled even with a real-looking dial_fn
