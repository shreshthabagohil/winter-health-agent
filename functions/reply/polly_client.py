"""Thin AWS Polly client (T2.2). Isolated from reply_dispatcher.py so the
dispatcher's routing logic is testable without a real network/AWS call --
same pattern as functions/risk/risk_clients.py.

Not independently verified against the live Polly API from this sandbox (no
AWS credentials here -- see T0.3). Whoever has AWS access should synthesize
one hi-IN and one en-IN sample and listen to both before the live demo.
"""
from __future__ import annotations

from language_support import POLLY_VOICE_BY_LANGUAGE


class SpeechSynthesisUnavailable(Exception):
    """Raised when Polly fails or the language has no Polly voice (see
    language_support.py -- only hi/en have a real Indian voice)."""


def get_polly_client(boto3_client=None):
    if boto3_client is not None:
        return boto3_client
    import boto3  # local import: tests never need boto3 installed for this path

    return boto3.client("polly")


def synthesize_speech(text: str, language: str, client=None) -> bytes:
    """Return MP3 audio bytes for `text` spoken in `language`'s Polly voice.

    Raises SpeechSynthesisUnavailable for an unsupported language (caller
    must fall back to translate_client.py's text reply instead -- see
    reply_dispatcher.py) or any client error.
    """
    voice = POLLY_VOICE_BY_LANGUAGE.get(language)
    if voice is None:
        raise SpeechSynthesisUnavailable(f"no Polly voice for language {language!r}")

    client = client or get_polly_client()
    try:
        resp = client.synthesize_speech(
            Text=text,
            OutputFormat="mp3",
            VoiceId=voice["voice_id"],
            LanguageCode=voice["language_code"],
            Engine=voice["engine"],
        )
    except Exception as exc:  # boto3 raises botocore.exceptions.ClientError
        raise SpeechSynthesisUnavailable(f"Polly request failed: {exc}") from exc

    stream = resp.get("AudioStream")
    if stream is None:
        raise SpeechSynthesisUnavailable(f"Polly returned no AudioStream: {resp!r}")
    return stream.read()
