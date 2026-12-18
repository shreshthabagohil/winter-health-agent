import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "reply"))

import pytest  # noqa: E402

from polly_client import SpeechSynthesisUnavailable, synthesize_speech  # noqa: E402


class _FakePollyClient:
    def __init__(self, audio_bytes=b"fake-mp3", raise_exc=None):
        self.audio_bytes = audio_bytes
        self.raise_exc = raise_exc
        self.calls = []

    def synthesize_speech(self, **kwargs):
        self.calls.append(kwargs)
        if self.raise_exc:
            raise self.raise_exc
        return {"AudioStream": io.BytesIO(self.audio_bytes)}


def test_synthesizes_hindi_with_aditi_voice():
    client = _FakePollyClient(audio_bytes=b"hindi-audio")
    audio = synthesize_speech("\u0928\u092e\u0938\u094d\u0924\u0947", "hi", client=client)

    assert audio == b"hindi-audio"
    assert client.calls[0]["VoiceId"] == "Aditi"
    assert client.calls[0]["LanguageCode"] == "hi-IN"


def test_synthesizes_english_with_kajal_voice():
    client = _FakePollyClient(audio_bytes=b"english-audio")
    audio = synthesize_speech("Hello", "en", client=client)

    assert audio == b"english-audio"
    assert client.calls[0]["VoiceId"] == "Kajal"
    assert client.calls[0]["LanguageCode"] == "en-IN"


def test_unsupported_language_raises_without_calling_client():
    client = _FakePollyClient()
    with pytest.raises(SpeechSynthesisUnavailable):
        synthesize_speech("hello", "gu", client=client)
    assert client.calls == []


def test_client_error_is_wrapped():
    client = _FakePollyClient(raise_exc=RuntimeError("throttled"))
    with pytest.raises(SpeechSynthesisUnavailable):
        synthesize_speech("hello", "en", client=client)


def test_missing_audio_stream_raises():
    class _NoStreamClient:
        def synthesize_speech(self, **kwargs):
            return {}

    with pytest.raises(SpeechSynthesisUnavailable):
        synthesize_speech("hello", "en", client=_NoStreamClient())
