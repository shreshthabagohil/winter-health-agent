import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "workflow"))

import pytest  # noqa: E402

from transcribe_handler import TranscriptionParseError, extract_transcript_text  # noqa: E402


def test_extracts_transcript_text_from_standard_shape():
    output = {"results": {"transcripts": [{"transcript": "mujhe khansi ho rahi hai"}]}}
    assert extract_transcript_text(output) == "mujhe khansi ho rahi hai"


def test_missing_results_raises_parse_error():
    with pytest.raises(TranscriptionParseError):
        extract_transcript_text({})


def test_empty_transcripts_list_raises_parse_error():
    with pytest.raises(TranscriptionParseError):
        extract_transcript_text({"results": {"transcripts": []}})
