"""B3 (bench/b3_scale.py): the generated corpus is deterministic and shaped as documented, and the measuring helpers do
what they say. No index, no engine, no network."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import b3_scale  # noqa: E402


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_the_corpus_is_deterministic_and_laid_out_100_files_per_folder(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    queries_a, size_a = b3_scale.generate(230, a)
    queries_b, size_b = b3_scale.generate(230, b)
    assert snapshot(a) == snapshot(b) and queries_a == queries_b and size_a == size_b
    files = snapshot(a)
    assert len(files) == 230 and sum(len(v) for v in files.values()) == size_a
    assert sorted({k.split("/")[0] for k in files}) == ["d000", "d001", "d002"]
    assert sum(1 for k in files if k.startswith("d000/")) == 100


def test_a_third_of_the_documents_use_a_non_latin_script_and_every_document_has_its_own_markers(tmp_path):
    root = tmp_path / "c"
    root.mkdir()
    b3_scale.generate(60, root)
    firsts, non_latin = set(), 0
    for path in sorted(root.rglob("*.*")):
        text = path.read_text("utf-8")
        firsts.add(text.splitlines()[0])
        non_latin += any("\u05d0" <= ch <= "\u05ea" for ch in text)
        assert 600 <= len(text.split()) <= 1203  # the three markers are extra
    assert len(firsts) == 60  # the marker line is unique per document
    assert non_latin == 20


def test_each_known_item_query_names_a_real_file_and_the_documents_own_markers(tmp_path):
    root = tmp_path / "c"
    root.mkdir()
    queries, _ = b3_scale.generate(50, root)
    assert len(queries) == 50
    for q in queries:
        assert (root / q["expected"]).read_text("utf-8").startswith(q["text"])


def test_percentile_and_machine_description():
    assert b3_scale.percentile([5, 1, 3, 2, 4], 0.5) == 3
    assert b3_scale.percentile([1.0], 0.95) == 1.0
    assert b3_scale.percentile(list(range(100)), 0.95) == 95
    info = b3_scale.machine()
    assert {"cpu", "cpus", "ram_mb", "os", "python", "chromadb", "onnxruntime"} <= set(info)


@pytest.mark.skipif(not hasattr(os, "wait4"), reason="wait4 (peak memory of a child) is Unix only")
def test_timed_child_reports_exit_code_time_and_memory():
    ok = b3_scale.timed_child([sys.executable, "-c", "x = bytearray(60_000_000)"], {})
    assert ok["exit_code"] == 0 and ok["peak_rss_mb"] >= 50 and ok["seconds"] >= 0
    bad = b3_scale.timed_child([sys.executable, "-c", "raise SystemExit(7)"], {})
    assert bad["exit_code"] == 7


def test_dir_mb_counts_files_recursively(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "f").write_bytes(b"a" * 2_000_000)
    (tmp_path / "g").write_bytes(b"b" * 1_000_000)
    assert b3_scale.dir_mb(tmp_path) == pytest.approx(3.0, abs=0.05)
