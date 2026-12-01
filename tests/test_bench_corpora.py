"""Dataset conversion (bench/corpora.py) on canned data: one file per article, the test questions only, stable files.
No network and no dataset download."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import corpora  # noqa: E402


def _para(path: Path, split: str, rows: list[tuple[str, str, str, str]]) -> None:
    data = [
        {"title": t, "context": c, "question": q, "answers": {"text": [a], "answer_start": [0]}, "id": f"{split}-{i}"}
        for i, (t, c, q, a) in enumerate(rows)
    ]
    path.joinpath(f"{split}.json").write_text(json.dumps({"version": "x", "data": data}), encoding="utf-8")


@pytest.fixture
def raw(tmp_path, monkeypatch):
    monkeypatch.setattr(corpora, "DATA", tmp_path)
    folder = tmp_path / "raw" / "parashoot"
    folder.mkdir(parents=True)
    return folder


def test_parashoot_makes_one_file_per_article_and_asks_only_the_test_questions(raw, tmp_path):
    _para(raw, "train", [("Alpha", "alpha one", "q?", "x"), ("Beta", "beta one", "q?", "x")])
    _para(raw, "dev", [("Alpha", "alpha two", "q?", "x")])
    _para(raw, "test", [("Alpha", "alpha one", "who?", "ans-a"), ("Gamma", "gamma one", "where?", "ans-g")])
    root, qs = corpora.parashoot()
    files = sorted(f.name for f in root.iterdir())
    assert len(files) == 3  # Alpha (merged across splits), Beta, Gamma
    assert {q.text for q in qs} == {"who?", "where?"}  # train and dev questions are not asked
    assert {q.key_fact for q in qs} == {"ans-a", "ans-g"}
    alpha = next(q for q in qs if q.text == "who?")
    body = (root / alpha.expected).read_text("utf-8")
    assert body.startswith("# Alpha") and "alpha one" in body and "alpha two" in body
    assert body.count("alpha one") == 1  # a paragraph shared by two items appears once
    assert all(q.language == "non-en" for q in qs)


def test_parashoot_rebuild_is_stable_and_removes_stale_files(raw):
    _para(raw, "train", [("Alpha", "alpha", "q?", "x")])
    _para(raw, "dev", [])
    _para(raw, "test", [("Alpha", "alpha", "who?", "a")])
    root, _ = corpora.parashoot()
    (root / "stale.txt").write_text("left over", encoding="utf-8")
    kept = next(root.glob("a-*.txt"))
    before = kept.stat().st_mtime_ns
    root, _ = corpora.parashoot()
    assert not (root / "stale.txt").exists()
    assert kept.stat().st_mtime_ns == before  # unchanged content is not rewritten, so the index stays valid


def test_financebench_ids_and_expected_files(tmp_path, monkeypatch):
    monkeypatch.setattr(corpora, "DATA", tmp_path)
    data = tmp_path / "raw" / "financebench" / "data"
    data.mkdir(parents=True)
    rows = [
        {"financebench_id": "financebench_id_00002", "question": "q2?", "answer": "a2", "doc_name": "ACME_2020_10K"},
        {"financebench_id": "financebench_id_00001", "question": "q1?", "answer": "a1", "doc_name": "ACME_2019_10K"},
    ]
    (data / "financebench_open_source.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    root, qs = corpora.financebench()
    assert root == tmp_path / "raw" / "financebench" / "pdfs"
    assert [(q.id, q.expected, q.language) for q in qs] == [
        ("fb-00001", "ACME_2019_10K.pdf", "en"),
        ("fb-00002", "ACME_2020_10K.pdf", "en"),
    ]
