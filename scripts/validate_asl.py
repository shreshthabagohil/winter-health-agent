"""Validates a Step Functions state machine's state graph (T2.1), standing
in for `sam validate`/`cfn-lint`, neither of which is installed in this
sandbox (no AWS/SAM CLI -- see infra/template.yaml's module docstring).

This does NOT check ASL semantics AWS itself enforces (valid intrinsic
function syntax, IAM permissions, resource ARNs) -- only structural
correctness that a typo or copy-paste error could silently break: every
`Next`/`Default`/`Catch[].Next` points to a state that exists, every
terminal state actually ends (`End: true`, `Choice`, `Succeed`, or `Fail`),
and every state is reachable from `StartAt`. Recurses into `Parallel`
branches, which are each their own nested state machine.

Run directly: `python3 validate_asl.py ../infra/statemachine/triage_workflow.asl.json`
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

TERMINAL_TYPES_NEEDING_NO_NEXT = {"Succeed", "Fail"}


def validate_state_machine(definition: dict, path_prefix: str = "") -> list[str]:
    """Returns a list of human-readable errors; empty means valid."""
    errors: list[str] = []
    states = definition.get("States", {})
    start_at = definition.get("StartAt")

    if start_at is None:
        errors.append(f"{path_prefix}missing StartAt")
    elif start_at not in states:
        errors.append(f"{path_prefix}StartAt {start_at!r} is not a defined state")

    for name, state in states.items():
        errors.extend(_validate_state(name, state, states, path_prefix))

    reachable = _reachable_states(states, start_at) if start_at in states else set()
    for name in states:
        if name not in reachable:
            errors.append(f"{path_prefix}state {name!r} is unreachable from StartAt")

    return errors


def _validate_state(name: str, state: dict, states: dict, path_prefix: str) -> list[str]:
    errors: list[str] = []
    state_type = state.get("Type")

    for target in _next_targets(state):
        if target not in states:
            errors.append(f"{path_prefix}state {name!r} points to undefined state {target!r}")

    for catcher in state.get("Catch", []):
        target = catcher.get("Next")
        if target is not None and target not in states:
            errors.append(
                f"{path_prefix}state {name!r}'s Catch points to undefined state {target!r}"
            )

    if state_type not in TERMINAL_TYPES_NEEDING_NO_NEXT and state_type != "Choice":
        has_next = "Next" in state
        has_end = state.get("End") is True
        if not has_next and not has_end:
            errors.append(f"{path_prefix}state {name!r} has neither Next nor End")

    if state_type == "Parallel":
        for i, branch in enumerate(state.get("Branches", [])):
            errors.extend(validate_state_machine(branch, path_prefix=f"{path_prefix}{name}/branch{i}: "))

    return errors


def _next_targets(state: dict) -> list[str]:
    targets = []
    if "Next" in state:
        targets.append(state["Next"])
    if state.get("Type") == "Choice":
        for choice in state.get("Choices", []):
            if "Next" in choice:
                targets.append(choice["Next"])
        if "Default" in state:
            targets.append(state["Default"])
    return targets


def _reachable_states(states: dict, start_at: str) -> set[str]:
    seen = set()
    stack = [start_at]
    while stack:
        current = stack.pop()
        if current in seen or current not in states:
            continue
        seen.add(current)
        state = states[current]
        stack.extend(_next_targets(state))
        for catcher in state.get("Catch", []):
            if "Next" in catcher:
                stack.append(catcher["Next"])
    return seen


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else (
        Path(__file__).parent.parent / "infra" / "statemachine" / "triage_workflow.asl.json"
    )
    definition = json.loads(target.read_text())
    errors = validate_state_machine(definition)
    if errors:
        print(f"{len(errors)} error(s) in {target}:")
        for error in errors:
            print(f"  - {error}")
        return 1
    print(f"OK: {target} is structurally valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
