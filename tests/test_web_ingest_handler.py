import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "web"))

import pytest  # noqa: E402

from ingest_handler import InvalidWebRequest, build_execution_input  # noqa: E402


def test_text_request_builds_execution_input():
    result = build_execution_input({"phone": "+919000000001", "text": "I have a cough"})
    assert result == {"phone": "+919000000001", "vitals": {}, "text": "I have a cough"}


def test_audio_request_builds_execution_input():
    result = build_execution_input({"phone": "+919000000001", "audio_s3_uri": "s3://bucket/key.webm"})
    assert result == {
        "phone": "+919000000001",
        "vitals": {},
        "audio_s3_uri": "s3://bucket/key.webm",
    }


def test_missing_phone_is_rejected():
    with pytest.raises(InvalidWebRequest):
        build_execution_input({"text": "I have a cough"})


def test_neither_text_nor_audio_is_rejected():
    with pytest.raises(InvalidWebRequest):
        build_execution_input({"phone": "+919000000001"})


def test_both_text_and_audio_is_rejected():
    with pytest.raises(InvalidWebRequest):
        build_execution_input(
            {"phone": "+919000000001", "text": "x", "audio_s3_uri": "s3://bucket/key.webm"}
        )


def test_location_and_vitals_pass_through_when_present():
    result = build_execution_input(
        {
            "phone": "+919000000001",
            "text": "I have a cough",
            "location": "22.3,70.8",
            "vitals": {"spo2": 90},
        }
    )
    assert result["location"] == "22.3,70.8"
    assert result["vitals"] == {"spo2": 90}
