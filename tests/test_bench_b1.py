"""B1 (bench/b1.py): the first-5-distinct-files rule, the metrics and the table, on canned data.
No network, no dataset download, no index."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import b1  # noqa: E402


class FakeStore:
    """Chunks in rank order, as (file, chunk) pairs; query(k) returns the first k like the real store."""

    def __init__(self, root: Path, order: list[str]):
        self.order, self.root, self.calls = order, root, []

    def count(self):
        return len(self.order)

    def query(self, vector, k=5, **_):
        self.calls.append(k)
        return [SimpleNamespace(path=str(self.root / f)) for f in self.order[:k]]


class FakeEmbedder:
    def embed_query(self, text):
        return [0.0]


def test_first_files_are_distinct_in_rank_order_and_stop_at_five(tmp_path):
    order = ["a", "a", "b", "a", "c", "c", "d", "e", "f", "g"]
    got = b1.first_files(FakeEmbedder(), FakeStore(tmp_path, order), tmp_path, "q")
    assert got == ["a", "b", "c", "d", "e"]


def test_first_files_asks_for_more_chunks_when_one_file_fills_the_first_page(tmp_path):
    order = ["big"] * 100 + ["b", "c", "d", "e", "f"]  # the first 64 chunks are all one file
    store = FakeStore(tmp_path, order)
    assert b1.first_files(FakeEmbedder(), store, tmp_path, "q") == ["big", "b", "c", "d", "e"]
    assert store.calls == [64, 105]  # the second request is capped at the 105 chunks the index holds


def test_a_file_with_thousands_of_chunks_does_not_hide_the_others(tmp_path):
    # Reviewer's case: 4,096 chunks of one file ahead of four other files (a fixed cap used to return only ["a"]).
    store = FakeStore(tmp_path, ["a"] * 4096 + ["b", "c", "d", "e"])
    assert b1.first_files(FakeEmbedder(), store, tmp_path, "q") == ["a", "b", "c", "d", "e"]


def test_when_fewer_than_five_files_exist_everything_is_returned_once(tmp_path):
    store = FakeStore(tmp_path, ["a"] * 300 + ["b"] * 10)
    assert b1.first_files(FakeEmbedder(), store, tmp_path, "q") == ["a", "b"]
    assert store.calls[-1] == 310 and len(store.calls) <= 4  # it stops once the whole index has been asked for


def test_first_files_returns_what_exists_when_the_index_is_small(tmp_path):
    store = FakeStore(tmp_path, ["x", "y"])
    assert b1.first_files(FakeEmbedder(), store, tmp_path, "q") == ["x", "y"]
    assert store.calls == [2]  # never more than the index holds, and no second request


def test_score_counts_recall_and_reciprocal_rank():
    ranks = {"q1": 1, "q2": 3, "q3": 0, "q4": 5}
    s = b1.score(ranks)
    assert (s["recall_at_1"], s["recall_at_5"]) == (1, 3)
    assert s["mrr_at_5"] == pytest.approx((1 + 1 / 3 + 0 + 1 / 5) / 4)


def test_markdown_states_the_embedder_and_the_range_over_loads():
    result = {
        "dataset": "d",
        "language": "en",
        "n_questions": 10,
        "files_indexed": 9,
        "files_in_corpus": 10,
        "recall_at_1": [2, 10, 0.05, 0.5],
        "recall_at_5": [5, 10, 0.24, 0.76],
        "mrr_at_5": 0.4,
        "recall_at_5_over_loads": [4, 5, 6],
        "loads": 3,
    }
    text = b1.markdown([result], "NOTE-TEXT")
    assert text.startswith("NOTE-TEXT")
    assert "5/10 = 0.500 (0.240 to 0.760)" in text and "4 to 6 of 10 (3 loads)" in text and "9 / 10" in text
