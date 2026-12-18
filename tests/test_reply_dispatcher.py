"""Tests for the reply + language routing layer (T2.2).

All AWS calls are injected fakes -- no network, no boto3 needed for these.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "reply"))

from polly_client import SpeechSynthesisUnavailable  # noqa: E402
from reply_dispatcher import build_patient_reply  # noqa: E402
from translate_client import TranslationUnavailable  # noqa: E402


def _ok_translate(text, target_language):
    return f"[{target_language}]{text}"


def _ok_synth(text, language):
    return f"AUDIO({language}:{text})".encode()


def test_english_gets_voice_reply_without_translation():
    calls = []

    def synth(text, language):
        calls.append((text, language))
        return b"audio-bytes"

    def translate(text, target_language):
        raise AssertionError("must not translate English before synthesizing")

    reply = build_patient_reply("en", "Please see a doctor.", synth, translate)

    assert reply.channel == "voice"
    assert reply.language == "en"
    assert reply.content == b"audio-bytes"
    assert reply.degraded is False
    assert calls == [("Please see a doctor.", "en")]


def test_hindi_is_translated_then_synthesized_as_voice():
    reply = build_patient_reply("hi", "Please see a doctor.", _ok_synth, _ok_translate)

    assert reply.channel == "voice"
    assert reply.language == "hi"
    assert reply.content == b"AUDIO(hi:[hi]Please see a doctor.)"


def test_gujarati_gets_translated_text_not_voice():
    reply = build_patient_reply("gu", "Please see a doctor.", _ok_synth, _ok_translate)

    assert reply.channel == "text"
    assert reply.language == "gu"
    assert reply.content == "[gu]Please see a doctor."
    assert reply.degraded is False


def test_all_nine_patient_languages_produce_a_reply():
    for lang in ["hi", "en", "gu", "ta", "te", "kn", "mr", "ml", "bn", "pa"]:
        reply = build_patient_reply(lang, "Please see a doctor.", _ok_synth, _ok_translate)
        assert reply.content  # never empty -- every supported language gets something


def test_unsupported_language_falls_back_to_english_text():
    reply = build_patient_reply(
        "as", "Please see a doctor.", _ok_synth, _ok_translate
    )  # Assamese: not a routed language

    assert reply.channel == "text"
    assert reply.language == "en"
    assert reply.content == "Please see a doctor."
    assert reply.degraded is True


def test_translate_failure_for_hindi_voice_falls_back_to_english_text():
    def failing_translate(text, target_language):
        raise TranslationUnavailable("boom")

    reply = build_patient_reply("hi", "Please see a doctor.", _ok_synth, failing_translate)

    assert reply.channel == "text"
    assert reply.language == "en"
    assert reply.content == "Please see a doctor."
    assert reply.degraded is True
    assert "boom" in reply.note


def test_polly_failure_for_english_falls_back_to_english_text():
    def failing_synth(text, language):
        raise SpeechSynthesisUnavailable("polly down")

    reply = build_patient_reply("en", "Please see a doctor.", failing_synth, _ok_translate)

    assert reply.channel == "text"
    assert reply.language == "en"
    assert reply.degraded is True
    assert "polly down" in reply.note


def test_translate_failure_for_text_language_falls_back_to_english_text():
    def failing_translate(text, target_language):
        raise TranslationUnavailable("translate down")

    reply = build_patient_reply("ta", "Please see a doctor.", _ok_synth, failing_translate)

    assert reply.channel == "text"
    assert reply.language == "en"
    assert reply.content == "Please see a doctor."
    assert reply.degraded is True
