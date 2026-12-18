"""Pins scripts/demo_local.py's 6 canned scenarios to their expected tier,
so a future edit to the rulebook or the demo text can't silently break the
walkthrough judges/teammates will actually run.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from demo_local import SCENARIOS, run_scenario  # noqa: E402

EXPECTED_TIERS = {
    "Respiratory - GREEN": "GREEN",
    "Respiratory - AMBER": "AMBER",
    "Respiratory - RED": "RED",
    "Cardiac - AMBER": "AMBER",
    "Cardiac - RED": "RED",
    "Diabetic - AMBER": "AMBER",
}


def test_all_six_scenarios_exist_with_an_expectation():
    labels = {label for label, _, _ in SCENARIOS}
    assert labels == set(EXPECTED_TIERS)


def test_each_scenario_reaches_its_expected_final_tier(capsys):
    for label, condition, symptom_text in SCENARIOS:
        result = run_scenario(label, condition, symptom_text)
        assert result["final_tier"] == EXPECTED_TIERS[label], label
    capsys.readouterr()  # swallow the printed walkthrough, this test only checks tiers


def test_red_scenarios_dial_the_mock_ambulance(capsys):
    for label, condition, symptom_text in SCENARIOS:
        if EXPECTED_TIERS[label] != "RED":
            continue
        result = run_scenario(label, condition, symptom_text)
        assert result["escalation"]["dial"]["simulated"] is True
    capsys.readouterr()
