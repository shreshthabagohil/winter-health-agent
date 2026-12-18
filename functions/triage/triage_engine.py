"""Deterministic triage rule engine (T1.1).

Pure code, no AWS. Loads versioned YAML rulebooks (rules/*.yaml) and matches
English symptom text (+ optional structured vitals) against clinically-sourced
red-flag rules (GINA / AAFP / ADA / AHA — see each YAML file's `source` field).

This engine runs BEFORE the LLM in the Step Functions workflow. A RED match
here must never depend on model judgement (see TECHNICAL.md ยง1 "Key safety
design"). The LLM may only raise severity, never lower it — enforced by the
caller via `max(rules_tier, llm_tier)` (see bedrock_client.py).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml

TIER_ORDER = {"GREEN": 0, "AMBER": 1, "RED": 2}
# rules/*.yaml live at the repo root (functions/triage/triage_engine.py -> ../../rules)
RULES_DIR = Path(__file__).resolve().parent.parent.parent / "rules"
_OPS = {
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "==": lambda a, b: a == b,
}


@dataclass
class Rule:
    id: str
    condition: str
    tier: str
    source: str
    description: str
    any_of: list[str] = field(default_factory=list)
    all_of: list[dict] = field(default_factory=list)
    vitals_any: list[dict] = field(default_factory=list)

    def matches(self, text: str, vitals: dict) -> bool:
        text = (text or "").lower()

        if self.any_of and _any_pattern_hits(self.any_of, text):
            return True

        if self.all_of:
            if all(_clause_matches(clause, text) for clause in self.all_of):
                return True

        if self.vitals_any and _any_vital_hits(self.vitals_any, vitals):
            return True

        return False


def _any_pattern_hits(patterns: list[str], text: str) -> bool:
    return any(re.search(p, text, re.IGNORECASE) for p in patterns)


def _clause_matches(clause: dict, text: str) -> bool:
    if "any_of" in clause and not _any_pattern_hits(clause["any_of"], text):
        return False
    if "not_any_of" in clause and _any_pattern_hits(clause["not_any_of"], text):
        return False
    return True


def _any_vital_hits(conditions: list[dict], vitals: dict) -> bool:
    for cond in conditions:
        field_name, op, value = cond["field"], cond["op"], cond["value"]
        if field_name in vitals and vitals[field_name] is not None:
            try:
                hit = _OPS[op](vitals[field_name], value)
            except TypeError:
                # A malformed vital (e.g. a string where a number was
                # expected) must never crash the whole rules engine -
                # treat it as unavailable rather than lose every other
                # safety check for this message.
                continue
            if hit:
                return True
    return False


def load_rules(conditions: Optional[list[str]] = None) -> list[Rule]:
    """Load rules from rules/*.yaml. `conditions` filters to a subset (e.g. a
    patient's known conditions); omit to load every condition's rulebook."""
    rules: list[Rule] = []
    for path in sorted(RULES_DIR.glob("*.yaml")):
        data = yaml.safe_load(path.read_text())
        for raw in data.get("rules", []):
            if conditions and raw["condition"] not in conditions:
                continue
            rules.append(Rule(**raw))
    return rules


@dataclass
class TriageResult:
    tier: str
    matched_rule_ids: list[str]
    matched_rules: list[Rule]


def triage(
    symptom_text: str,
    vitals: Optional[dict] = None,
    conditions: Optional[list[str]] = None,
    rules: Optional[list[Rule]] = None,
) -> TriageResult:
    """Return the highest-severity tier matched by any rule.

    `conditions` restricts matching to a patient's known condition(s)
    (e.g. ["respiratory"]); omit to check all three rulebooks.
    Pass a pre-loaded `rules` list to avoid re-reading YAML on every call.
    """
    vitals = vitals or {}
    rules = rules if rules is not None else load_rules(conditions)

    matched = [r for r in rules if r.matches(symptom_text, vitals)]
    if not matched:
        return TriageResult(tier="GREEN", matched_rule_ids=[], matched_rules=[])

    top_tier = max(matched, key=lambda r: TIER_ORDER[r.tier]).tier
    top_matches = [r for r in matched if r.tier == top_tier]
    return TriageResult(
        tier=top_tier,
        matched_rule_ids=[r.id for r in top_matches],
        matched_rules=top_matches,
    )


def max_tier(a: str, b: str) -> str:
    """Tier is never lowered: used to combine the rules-engine tier with the
    LLM's tier — see TECHNICAL.md: final tier = max(rules tier, LLM tier)."""
    return a if TIER_ORDER[a] >= TIER_ORDER[b] else b
