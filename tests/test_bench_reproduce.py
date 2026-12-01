"""B5 (bench/reproduce.py): the comparison of fresh results with committed ones, on canned result dictionaries."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import reproduce  # noqa: E402


def b1(recall5=300, mrr=0.2, indexed=493):
    return {
        "ds": {
            "n_questions": 1000, "files_in_corpus": 493, "files_indexed": indexed, "index_errors": 0,
            "pdf_truncated": 0, "files_not_indexed": [],
            "recall_at_1": [150, 1000, 0.1, 0.2], "recall_at_5": [recall5, 1000, 0.2, 0.4], "mrr_at_5": mrr,
        }
    }  # fmt: skip


def failing(rows):
    return [r["name"] for r in rows if not r["ok"]]


def test_b1_within_two_points_passes_and_beyond_fails():
    assert failing(reproduce.compare_b1(b1(300), b1(300))) == []
    assert failing(reproduce.compare_b1(b1(300), b1(319))) == []  # 1.9 points
    assert failing(reproduce.compare_b1(b1(300), b1(281))) == []
    assert failing(reproduce.compare_b1(b1(300), b1(321))) == ["b1 ds recall_at_5"]  # 2.1 points
    assert failing(reproduce.compare_b1(b1(300), b1(279))) == ["b1 ds recall_at_5"]


def test_b1_counts_are_exact_and_mrr_has_its_own_tolerance():
    assert failing(reproduce.compare_b1(b1(), b1(indexed=492))) == ["b1 ds files_indexed"]
    assert failing(reproduce.compare_b1(b1(mrr=0.2), b1(mrr=0.209))) == []
    assert failing(reproduce.compare_b1(b1(mrr=0.2), b1(mrr=0.211))) == ["b1 ds mrr_at_5"]


def test_a_missing_dataset_in_the_fresh_run_fails():
    assert failing(reproduce.compare_b1(b1(), {})) == ["b1 ds"]


def b3(n=1000, found=80, disk=40.0, seconds=50.0):
    row = {
        "n_files": n, "chunks": 3200, "corpus_mb": 6.5, "data_dir_mb": disk, "known_item_found_at_5": [found, 195],
        "index_seconds": seconds, "index_peak_rss_mb": 130, "query_p50_ms": 10.0, "query_p95_ms": 14.0,
    }  # fmt: skip
    return {"rows": [row]}


def test_b3_counts_are_exact_disk_has_ten_percent_and_timings_never_fail():
    assert failing(reproduce.compare_b3(b3(), b3(seconds=500.0))) == []  # ten times slower: shown, not compared
    assert failing(reproduce.compare_b3(b3(), b3(disk=43.9))) == []
    assert failing(reproduce.compare_b3(b3(), b3(disk=44.5))) == ["b3 1000 data_dir_mb"]
    assert failing(reproduce.compare_b3(b3(found=80), b3(found=89))) == []  # 4.6 points of 195
    assert failing(reproduce.compare_b3(b3(found=80), b3(found=91))) == ["b3 1000 known_item_found_at_5"]
    other = copy.deepcopy(b3())
    other["rows"][0]["chunks"] = 3201
    assert failing(reproduce.compare_b3(b3(), other)) == ["b3 1000 chunks"]


def test_a_quick_run_only_compares_the_sizes_it_measured():
    committed = {"rows": [b3(1000)["rows"][0], b3(10000)["rows"][0]]}
    rows = reproduce.compare_b3(committed, b3(1000))
    assert rows and all(" 10000 " not in r["name"] for r in rows)


def b4(passed=True, attempts=0, caught=True):
    mode = {"passed": passed, "connection_attempts": [{}] * attempts}
    probe = {"model missing, HF_HUB_OFFLINE=1": {"attempted_targets": []}}
    return {
        "canaries": {"caught_as_expected": caught}, "python_guard": mode, "network_namespace": copy.deepcopy(mode),
        "local_embedder_without_its_model": probe,
    }  # fmt: skip


def test_b4_verdicts_must_match_exactly():
    assert failing(reproduce.compare_b4(b4(), b4())) == []
    assert failing(reproduce.compare_b4(b4(), b4(passed=False, attempts=1))) == [
        "b4 python_guard passed", "b4 python_guard connection attempts",
        "b4 network_namespace passed", "b4 network_namespace connection attempts",
    ]  # fmt: skip
    assert failing(reproduce.compare_b4(b4(), b4(caught=False))) == ["b4 canaries caught"]


def test_render_counts_what_differs():
    rows = reproduce.compare_b1(b1(300), b1(330))
    text = reproduce.render(rows)
    assert "DIFFERS" in text and "1 DIFFER." in text and "| b1 ds recall_at_5 |" in text
    assert "within tolerance." in reproduce.render(reproduce.compare_b1(b1(), b1()))
