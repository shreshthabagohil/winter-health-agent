"""Loads the static IDSP outbreak snapshot and derives a per-state outbreak level.

See data/outbreak_<week>.json for the real, cited, dated source data and its
honest freshness disclosure (IDSP publishes no API; this is the documented
workaround from TECHNICAL.md section 4 / PRD.md section 8 -- never fabricate newer data here).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

DATA_DIR = Path(__file__).parent.parent.parent / "data"
DEFAULT_OUTBREAK_FILE = DATA_DIR / "outbreak_2026-W41.json"

WINTER_RELEVANT_DISEASES = {"measles", "influenza", "ili", "ari", "pneumonia", "acute respiratory infection"}


def load_outbreak_report(path: Path = DEFAULT_OUTBREAK_FILE) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def state_outbreak_levels(report: dict) -> dict[str, str]:
    """Map state -> 'elevated' | 'normal', elevated iff the state has an
    active (non-'Under Control') winter-relevant disease entry this week.
    Deliberately simple and explainable, not ML, matching TECHNICAL.md section 4."""
    winter_diseases = {d.lower() for d in report.get("winter_relevant_diseases", WINTER_RELEVANT_DISEASES)}
    levels: dict[str, str] = {}
    for entry in report.get("entries", []):
        state = entry["state"]
        levels.setdefault(state, "normal")
        if entry["disease"].strip().lower() in winter_diseases and entry.get("status") != "Under Control":
            levels[state] = "elevated"
    return levels


def outbreak_level_for_state(state: str, report: Optional[dict] = None) -> str:
    """'elevated' or 'normal'. Unknown/unlisted states default to 'normal'
    (no news in a weekly outbreak report is not evidence of risk, but it is
    not evidence we can call 'elevated' either)."""
    report = report or load_outbreak_report()
    return state_outbreak_levels(report).get(state, "normal")
