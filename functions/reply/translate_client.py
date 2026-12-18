"""Thin AWS Translate client (T2.2). Isolated here so reply_dispatcher.py
and its tests never need a real network/AWS call -- same pattern as
functions/risk/risk_clients.py for the risk engine.

Not independently verified against the live Translate API from this sandbox
(no AWS credentials here -- see T0.3 in EXECUTION.md). Whoever has AWS
access should run this against a couple of real phrases per target language
and spot-check the output before the live demo.
"""
from __future__ import annotations

from typing import Optional

from language_support import TRANSLATE_CODE_BY_LANGUAGE


class TranslationUnavailable(Exception):
    """Raised when Translate fails or the language isn't one we route text to."""


def get_translate_client(boto3_client=None):
    if boto3_client is not None:
        return boto3_client
    import boto3  # local import: tests never need boto3 installed for this path

    return boto3.client("translate")


def translate_text(
    text: str,
    target_language: str,
    client=None,
    source_language: str = "en",
) -> str:
    """Translate English `text` into `target_language` (e.g. "gu", "ta").

    Raises TranslationUnavailable for an unrouted language or any client error
    -- callers must never silently send the untranslated English text to a
    patient who doesn't read English (that would defeat the whole point).
    """
    target_code = TRANSLATE_CODE_BY_LANGUAGE.get(target_language)
    if target_code is None:
        raise TranslationUnavailable(
            f"no Translate routing for language {target_language!r}"
        )

    client = client or get_translate_client()
    try:
        resp = client.translate_text(
            Text=text,
            SourceLanguageCode=source_language,
            TargetLanguageCode=target_code,
        )
    except Exception as exc:  # boto3 raises botocore.exceptions.ClientError
        raise TranslationUnavailable(f"Translate request failed: {exc}") from exc

    translated: Optional[str] = resp.get("TranslatedText")
    if not translated:
        raise TranslationUnavailable(f"Translate returned no TranslatedText: {resp!r}")
    return translated
