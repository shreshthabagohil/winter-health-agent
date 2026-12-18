"""Language routing table for patient replies (T2.2).

Verified platform limits (PRD.md section 7 / TECHNICAL.md section 7):
- Transcribe (speech IN): hi, gu, ta, te, kn, mr, ml, bn, pa.
- Polly (voice OUT): only hi-IN and en-IN have usable Indian voices. There is
  no Gujarati/Tamil/etc. Polly voice -- this is a real AWS platform gap, not
  a bug, and the README states it openly rather than pretending otherwise.
- Translate (text OUT): covers every Transcribe-supported language, so the
  other 8 languages get a translated WhatsApp text reply instead of voice.

Pure data/lookups only -- no AWS calls live here (see polly_client.py /
translate_client.py for the clients, reply_dispatcher.py for the routing).
"""
from __future__ import annotations

# Polly voice per language that has one. Aditi is AWS's bilingual (hi-IN /
# en-IN) standard-engine voice; Kajal is the en-IN neural voice. Both are
# real Polly voice IDs as of Polly's public voice list -- re-verify against
# the Polly console once real AWS access exists (T0.3), since AWS adds/retires
# voices over time.
POLLY_VOICE_BY_LANGUAGE = {
    "hi": {"voice_id": "Aditi", "language_code": "hi-IN", "engine": "standard"},
    "en": {"voice_id": "Kajal", "language_code": "en-IN", "engine": "neural"},
}

# AWS Translate language codes for the 8 languages that get a text reply
# instead of voice. Codes match AWS Translate's supported-languages list.
TRANSLATE_CODE_BY_LANGUAGE = {
    "gu": "gu",
    "ta": "ta",
    "te": "te",
    "kn": "kn",
    "mr": "mr",
    "ml": "ml",
    "bn": "bn",
    "pa": "pa",
}

# Every language Transcribe can turn into text for us (PRD FR2).
SUPPORTED_INPUT_LANGUAGES = frozenset(
    set(POLLY_VOICE_BY_LANGUAGE) | set(TRANSLATE_CODE_BY_LANGUAGE)
)


def has_voice_reply(language: str) -> bool:
    return language in POLLY_VOICE_BY_LANGUAGE


def has_text_reply(language: str) -> bool:
    return language in TRANSLATE_CODE_BY_LANGUAGE


def is_supported_language(language: str) -> bool:
    return language in SUPPORTED_INPUT_LANGUAGES
