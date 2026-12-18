import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "reply"))

import pytest  # noqa: E402

from translate_client import TranslationUnavailable, translate_text  # noqa: E402


class _FakeTranslateClient:
    def __init__(self, translated="translated-text", raise_exc=None):
        self.translated = translated
        self.raise_exc = raise_exc
        self.calls = []

    def translate_text(self, **kwargs):
        self.calls.append(kwargs)
        if self.raise_exc:
            raise self.raise_exc
        return {"TranslatedText": self.translated}


def test_translates_to_gujarati():
    client = _FakeTranslateClient(translated="\u0a95\u0ac7\u0aae \u0a9b\u0ac7")
    result = translate_text("How are you", "gu", client=client)

    assert result == "\u0a95\u0ac7\u0aae \u0a9b\u0ac7"
    assert client.calls[0]["TargetLanguageCode"] == "gu"
    assert client.calls[0]["SourceLanguageCode"] == "en"


def test_unrouted_language_raises_without_calling_client():
    client = _FakeTranslateClient()
    with pytest.raises(TranslationUnavailable):
        translate_text("How are you", "fr", client=client)
    assert client.calls == []


def test_client_error_is_wrapped():
    client = _FakeTranslateClient(raise_exc=RuntimeError("throttled"))
    with pytest.raises(TranslationUnavailable):
        translate_text("How are you", "ta", client=client)


def test_empty_translated_text_raises():
    client = _FakeTranslateClient(translated="")
    with pytest.raises(TranslationUnavailable):
        translate_text("How are you", "ta", client=client)
