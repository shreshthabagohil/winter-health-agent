import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "risk"))
sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "proactive"))

from scheduled_check_handler import run_proactive_checks  # noqa: E402

HIGH_RISK_PATIENT = {
    "phone": "+910000000001",
    "city": "Rajkot",
    "language": "gu",
    "conditions": ["respiratory"],
}
LOW_RISK_PATIENT = {
    "phone": "+910000000002",
    "city": "Bangalore",
    "language": "en",
    "conditions": ["respiratory"],
}


def _risk_lookup_fn(city: str) -> dict:
    if city == "Rajkot":
        return {"aqi": 260, "temp_min_c": 6, "outbreak_level": "normal"}
    return {"aqi": 40, "temp_min_c": 22, "outbreak_level": "normal"}


def test_elevated_risk_city_gets_a_nudge_sent():
    sent_calls = []

    def reply_builder(language, text):
        return {"language": language, "text": text}

    def send_fn(phone, reply):
        sent_calls.append((phone, reply))
        return {"sent": True}

    results = run_proactive_checks(
        [HIGH_RISK_PATIENT], _risk_lookup_fn, reply_builder, send_fn
    )

    assert len(results) == 1
    assert results[0]["phone"] == "+910000000001"
    assert "respiratory" in results[0]["elevated_conditions"]
    assert sent_calls[0][0] == "+910000000001"


def test_low_risk_city_gets_nothing_sent():
    sent_calls = []

    results = run_proactive_checks(
        [LOW_RISK_PATIENT],
        _risk_lookup_fn,
        lambda language, text: text,
        lambda phone, reply: sent_calls.append((phone, reply)) or {"sent": True},
    )

    assert results == []
    assert sent_calls == []


def test_mixed_batch_only_sends_to_elevated_patient():
    sent_phones = []

    results = run_proactive_checks(
        [HIGH_RISK_PATIENT, LOW_RISK_PATIENT],
        _risk_lookup_fn,
        lambda language, text: text,
        lambda phone, reply: sent_phones.append(phone) or {"sent": True},
    )

    assert len(results) == 1
    assert sent_phones == ["+910000000001"]
