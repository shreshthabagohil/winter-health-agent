import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from validate_asl import validate_state_machine  # noqa: E402

REAL_ASL_PATH = Path(__file__).parent.parent / "infra" / "statemachine" / "triage_workflow.asl.json"


def test_real_triage_workflow_asl_is_structurally_valid():
    definition = json.loads(REAL_ASL_PATH.read_text())
    errors = validate_state_machine(definition)
    assert errors == []


def test_dangling_next_is_reported():
    definition = {
        "StartAt": "A",
        "States": {"A": {"Type": "Pass", "Next": "DoesNotExist"}},
    }
    errors = validate_state_machine(definition)
    assert any("DoesNotExist" in e for e in errors)


def test_unreachable_state_is_reported():
    definition = {
        "StartAt": "A",
        "States": {
            "A": {"Type": "Pass", "End": True},
            "Orphan": {"Type": "Pass", "End": True},
        },
    }
    errors = validate_state_machine(definition)
    assert any("Orphan" in e and "unreachable" in e for e in errors)


def test_missing_next_and_end_is_reported():
    definition = {
        "StartAt": "A",
        "States": {"A": {"Type": "Pass"}},  # neither Next nor End
    }
    errors = validate_state_machine(definition)
    assert any("neither Next nor End" in e for e in errors)


def test_bad_start_at_is_reported():
    definition = {"StartAt": "Missing", "States": {"A": {"Type": "Pass", "End": True}}}
    errors = validate_state_machine(definition)
    assert any("StartAt" in e for e in errors)


def test_dangling_catch_target_is_reported():
    definition = {
        "StartAt": "A",
        "States": {
            "A": {
                "Type": "Task",
                "Resource": "x",
                "End": True,
                "Catch": [{"ErrorEquals": ["States.ALL"], "Next": "NoSuchState"}],
            }
        },
    }
    errors = validate_state_machine(definition)
    assert any("NoSuchState" in e for e in errors)


def test_parallel_branch_errors_are_recursed_into():
    definition = {
        "StartAt": "P",
        "States": {
            "P": {
                "Type": "Parallel",
                "End": True,
                "Branches": [
                    {"StartAt": "B1", "States": {"B1": {"Type": "Pass", "Next": "Ghost"}}}
                ],
            }
        },
    }
    errors = validate_state_machine(definition)
    assert any("Ghost" in e for e in errors)


def test_choice_state_needs_no_end_but_targets_must_exist():
    definition = {
        "StartAt": "C",
        "States": {
            "C": {
                "Type": "Choice",
                "Choices": [{"Variable": "$.x", "StringEquals": "y", "Next": "A"}],
                "Default": "A",
            },
            "A": {"Type": "Pass", "End": True},
        },
    }
    errors = validate_state_machine(definition)
    assert errors == []
