"""Reply + language routing (T2.2, PRD section 7 / TECHNICAL.md section 7
step 9): turn the triage engine's English `patient_reply` into what actually
goes out on WhatsApp, in the patient's own language.

Routing (fixed platform limits, not a design choice):
  - language in {hi, en}  -> Polly VOICE reply (Hindi needs translating the
    English text to Hindi first; English is synthesized directly).
  - language in the other 8 Transcribe languages -> Translate TEXT reply.
  - anything else (unknown/unsupported language) -> English text reply, with
    `degraded=True` so the caller/logs know this patient got no translation.

Fail-safe, never fail silent: if Polly or Translate raises, this always still
returns a deliverable reply (falling back to English text) rather than
dropping the message -- a patient must never be left with no answer at all
because a dependency was slow or mis-configured.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional, Union

from language_support import has_text_reply, has_voice_reply
from polly_client import SpeechSynthesisUnavailable
from polly_client import synthesize_speech as _default_synthesize_speech
from translate_client import TranslationUnavailable
from translate_client import translate_text as _default_translate_text

_UNTRANSLATED_NOTE = (
    "Reply shown in English: this patient's language isn't supported for "
    "translation or voice yet, or the translation/voice service failed."
)


@dataclass
class PatientReply:
    channel: str  # "voice" | "text"
    language: str  # the language actually delivered in (may differ from the
    # patient's requested language if a fallback kicked in)
    content: Union[bytes, str]  # mp3 bytes for voice, text for text
    degraded: bool = False
    note: Optional[str] = None


def build_patient_reply(
    language: str,
    english_text: str,
    synth_fn: Callable[[str, str], bytes] = _default_synthesize_speech,
    translate_fn: Callable[[str, str], str] = _default_translate_text,
) -> PatientReply:
    if has_voice_reply(language):
        try:
            if language == "en":
                audio = synth_fn(english_text, "en")
            else:
                hindi_text = translate_fn(english_text, language)
                audio = synth_fn(hindi_text, language)
            return PatientReply(channel="voice", language=language, content=audio)
        except (SpeechSynthesisUnavailable, TranslationUnavailable) as exc:
            return PatientReply(
                channel="text",
                language="en",
                content=english_text,
                degraded=True,
                note=f"{_UNTRANSLATED_NOTE} ({exc})",
            )

    if has_text_reply(language):
        try:
            translated = translate_fn(english_text, language)
            return PatientReply(channel="text", language=language, content=translated)
        except TranslationUnavailable as exc:
            return PatientReply(
                channel="text",
                language="en",
                content=english_text,
                degraded=True,
                note=f"{_UNTRANSLATED_NOTE} ({exc})",
            )

    return PatientReply(
        channel="text",
        language="en",
        content=english_text,
        degraded=True,
        note=_UNTRANSLATED_NOTE,
    )
