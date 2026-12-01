"""bench/audit_pdf_coverage.py: the page and file bookkeeping, on canned chunk metadata."""

from __future__ import annotations

import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import audit_pdf_coverage as audit  # noqa: E402

ROOT = "/corpus"


def chunk(name: str, page: int | None) -> dict:
    return {"path": f"{ROOT}/{name}", "page": page}


def test_evidence_inside_the_indexed_pages_is_reachable_and_beyond_them_is_not():
    chunks = [chunk("a.pdf", 1), chunk("a.pdf", 7), chunk("b.pdf", 1), chunk("b.pdf", 3)]
    evidence = {
        "q1": [("a.pdf", 6)],  # the dataset counts from 0: page 7 of the file, the last indexed one
        "q2": [("a.pdf", 7)],  # page 8: past it
        "q3": [("b.pdf", 0), ("b.pdf", 2)],
        "q4": [("c.pdf", 0)],  # not indexed at all
    }
    result = audit.audit(chunks, evidence, ROOT, page_cap=400)
    assert result["questions_with_evidence_past_the_last_indexed_page"] == ["q2"]
    assert result["questions_whose_file_is_not_indexed"] == ["q4"]
    assert result["questions"] == 4 and result["files_with_chunks"] == 2 and result["max_chunks_in_one_file"] == 2


def test_a_question_with_two_evidence_pages_is_lost_if_either_is_past_the_end():
    result = audit.audit([chunk("a.pdf", 1), chunk("a.pdf", 5)], {"q": [("a.pdf", 0), ("a.pdf", 9)]}, ROOT, 400)
    assert result["questions_with_evidence_past_the_last_indexed_page"] == ["q"]


def test_files_that_stop_at_the_page_cap_are_listed():
    chunks = [chunk("big.pdf", 398), chunk("big.pdf", 400), chunk("small.pdf", 30), chunk("text.txt", None)]
    result = audit.audit(chunks, {}, ROOT, page_cap=400)
    assert result["files_whose_last_indexed_page_reaches_the_page_cap"] == ["big.pdf"]
    assert result["files_with_chunks"] == 3
