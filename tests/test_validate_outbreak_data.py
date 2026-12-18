"""Unit tests for scripts/validate_outbreak_data.py, plus a direct check that
the real committed data/outbreak_2026-W41.json passes its own validator
(catches the file and the validator ever drifting apart)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).parent.parent / "functions" / "risk"))

from validate_outbreak_data import validate  # noqa: E402


def test_real_committed_file_is_valid():
    from outbreak_data import load_outbreak_report

    report = load_outbreak_report()
    assert validate(report) == []


def test_missing_top_level_field_is_caught():
    report = {"source": "x", "report_pdf_url": "y", "epi_week": 1, "year": 2026, "entries": [{"id": "A", "state": "S", "district": "D", "disease": "Measles", "cases": 1, "deaths": 0, "status": "Under Surveillance"}]}
    problems = validate(report)
    assert any("retrieved_at" in p for p in problems)
    assert any("freshness_note" in p for p in problems)


def test_empty_entries_is_caught():
    report = {k: "x" for k in ("source", "report_pdf_url", "freshness_note", "retrieved_at")}
    report.update(epi_week=1, year=2026, entries=[])
    problems = validate(report)
    assert any("non-empty list" in p for p in problems)


def test_entry_missing_required_field_is_caught():
    report = {k: "x" for k in ("source", "report_pdf_url", "freshness_note", "retrieved_at")}
    report.update(epi_week=1, year=2026, entries=[{"id": "A", "state": "S", "disease": "Measles"}])
    problems = validate(report)
    assert any("district" in p for p in problems)
    assert any("cases" in p for p in problems)


def test_wrong_type_for_cases_is_caught():
    report = {k: "x" for k in ("source", "report_pdf_url", "freshness_note", "retrieved_at")}
    report.update(
        epi_week=1,
        year=2026,
        entries=[{"id": "A", "state": "S", "district": "D", "disease": "Measles", "cases": "a lot", "deaths": 0, "status": "x"}],
    )
    problems = validate(report)
    assert any("'cases' must be an int" in p for p in problems)
