"""Validates a candidate data/outbreak_<week>.json before it replaces the
current one -- catches a malformed refresh (missing required field, wrong
type, no citation) before outbreak_data.py silently mis-reads it.

Refreshing the file itself is still a manual step: IDSP (idsp.mohfw.gov.in)
publishes no API and this sandbox's network doesn't reach that host, so
there is no automated fetch-and-parse script here, only this validator --
download the latest Weekly Outbreak Report PDF yourself, transcribe it into
the same shape as data/outbreak_2026-W41.json (see that file's own
docstring/_comment for the honesty rules: real entries only, cite the
source URL and week, never fabricate a number), then run:

    python scripts/validate_outbreak_data.py data/outbreak_2026-WNN.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REQUIRED_TOP_LEVEL = ("source", "report_pdf_url", "epi_week", "year", "retrieved_at", "freshness_note", "entries")
REQUIRED_ENTRY_FIELDS = ("id", "state", "district", "disease", "cases", "deaths", "status")


def validate(report: dict) -> list[str]:
    """Returns a list of problems; empty means the file is safe to swap in."""
    problems = []

    for key in REQUIRED_TOP_LEVEL:
        if key not in report:
            problems.append(f"missing required top-level field: {key!r}")

    entries = report.get("entries")
    if not isinstance(entries, list) or not entries:
        problems.append("'entries' must be a non-empty list")
        return problems  # nothing more to check without entries

    for i, entry in enumerate(entries):
        for field in REQUIRED_ENTRY_FIELDS:
            if field not in entry:
                problems.append(f"entries[{i}] ({entry.get('id', '?')}) missing field: {field!r}")
        if "disease" in entry and not isinstance(entry["disease"], str):
            problems.append(f"entries[{i}] ({entry.get('id', '?')}): 'disease' must be a string")
        if "cases" in entry and entry["cases"] is not None and not isinstance(entry["cases"], int):
            problems.append(f"entries[{i}] ({entry.get('id', '?')}): 'cases' must be an int or null")

    return problems


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(f"usage: {argv[0]} <path to candidate outbreak JSON>", file=sys.stderr)
        return 2

    path = Path(argv[1])
    report = json.loads(path.read_text(encoding="utf-8"))
    problems = validate(report)

    if problems:
        print(f"{path}: NOT safe to use -- {len(problems)} problem(s):")
        for p in problems:
            print(f"  - {p}")
        return 1

    print(f"{path}: looks valid ({len(report['entries'])} entries, epi_week {report['epi_week']}/{report['year']}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
