"""Cross-file batching in the indexer (`index_folder`): small files are embedded and written together, for the
on-device and test embedders only. Every test that compares two runs compares the batched run with the one-by-one run
(LOCUS_INDEX_BATCH=0): the index must come out identical, whatever happens on the way."""

from __future__ import annotations

from pathlib import Path

import pytest

from locus.config import DEFAULT_EXTENSIONS, Settings
from locus.ingest.embedder import HashEmbedder
from locus.ingest.errors import AuthFailed
from locus.ingest.indexer import BATCH_ENV, BATCH_MAX_CHUNKS_PER_FILE, index_folder

pytest.importorskip("chromadb")

from locus.ingest.store import ChromaStore  # noqa: E402


def make_settings(tmp_path: Path, name: str) -> Settings:
    return Settings(
        data_dir=tmp_path / f"data-{name}",
        collection="test",
        embedder="hash",
        voyage_model="",
        openai_model="",
        local_model="",
        chunk_tokens=100,
        overlap_tokens=10,
        max_file_mb=5,
        extensions=DEFAULT_EXTENSIONS,
    )


class CountingEmbedder(HashEmbedder):
    """The deterministic test embedder that records the size of every call and can be told to fail."""

    def __init__(self, name: str = "hash-256", fail_when=None, fail_with=None):
        super().__init__()
        self.name = name
        self.calls: list[int] = []
        self.fail_when = fail_when
        self.fail_with = fail_with or RuntimeError("embedder failed")

    def embed_documents(self, texts):
        self.calls.append(len(texts))
        if self.fail_when is not None and self.fail_when(texts):
            raise self.fail_with
        return super().embed_documents(texts)


@pytest.fixture
def corpus(tmp_path: Path) -> Path:
    root = tmp_path / "notes"
    root.mkdir()
    for i in range(40):
        (root / f"n{i:02d}.md").write_text(f"Note number {i} about topic {i * 7}. Remember item {i * 13}.\n")
    return root


@pytest.fixture
def mixed(corpus: Path) -> Path:
    """The 40 one-passage notes plus 6 files of two to four passages (the largest size that is still batched)."""
    for i in range(6):
        (corpus / f"m{i}.md").write_text(" ".join(f"alpha{i}x{j}" for j in range(60 + 20 * i)) + "\n")
    return corpus


def run(tmp_path, root, name, batching, embedder=None, **kwargs):
    """index_folder into a fresh store; returns (stats, embedder, store)."""
    mp = pytest.MonkeyPatch()
    mp.setenv(BATCH_ENV, "1" if batching else "0")
    try:
        embedder = embedder or CountingEmbedder()
        settings = make_settings(tmp_path, name)
        store = ChromaStore(settings.data_dir, settings.collection, embedder.name)
        stats = index_folder(root, embedder, store, settings, log=lambda _m: None, **kwargs)
        return stats, embedder, store
    finally:
        mp.undo()


def snapshot(store) -> dict:
    got = store._col.get(include=["documents", "metadatas", "embeddings"])
    order = sorted(range(len(got["ids"])), key=lambda i: got["ids"][i])
    return {
        "ids": [got["ids"][i] for i in order],
        "documents": [got["documents"][i] for i in order],
        "metadatas": [got["metadatas"][i] for i in order],
        "embeddings": [[round(float(x), 6) for x in got["embeddings"][i]] for i in order],
    }


def counts(stats) -> tuple:
    return (stats.files_indexed, stats.chunks, stats.files_skipped, len(stats.errors), stats.files_pending)


def test_the_batched_index_is_identical_to_the_one_by_one_index(tmp_path, mixed):
    off_stats, _, off_store = run(tmp_path, mixed, "off", batching=False)
    on_stats, _, on_store = run(tmp_path, mixed, "on", batching=True)
    assert counts(on_stats) == counts(off_stats)
    assert on_stats.files_indexed == 46 and on_stats.chunks > 46  # the six longer files have several passages
    assert snapshot(on_store) == snapshot(off_store)


def test_batching_sends_far_fewer_calls_to_the_embedder(tmp_path, corpus):
    _, off, _ = run(tmp_path, corpus, "off", batching=False)
    _, on, _ = run(tmp_path, corpus, "on", batching=True)
    assert off.calls == [1] * 40
    assert sum(on.calls) == 40 and len(on.calls) <= 3


def test_large_files_are_not_batched(tmp_path, corpus):
    (corpus / "big.md").write_text(" ".join(f"word{i}" for i in range(2000)))  # many chunks at 100 tokens
    _, on, _ = run(tmp_path, corpus, "on", batching=True)
    assert any(size > BATCH_MAX_CHUNKS_PER_FILE for size in on.calls)
    off_stats, _, off_store = run(tmp_path, corpus, "off", batching=False)
    on_stats, _, on_store = run(tmp_path, corpus, "on2", batching=True)
    assert counts(on_stats) == counts(off_stats) and snapshot(on_store) == snapshot(off_store)


def test_a_hosted_style_embedder_is_never_batched(tmp_path, corpus):
    _, hosted, _ = run(tmp_path, corpus, "hosted", batching=True, embedder=CountingEmbedder(name="voyage-4"))
    assert hosted.calls == [1] * 40


def test_an_unchanged_folder_costs_no_embedding_and_a_changed_file_is_replaced(tmp_path, corpus):
    settings = make_settings(tmp_path, "again")
    embedder = CountingEmbedder()
    store = ChromaStore(settings.data_dir, settings.collection, embedder.name)
    first = index_folder(corpus, embedder, store, settings, log=lambda _m: None)
    embedder.calls.clear()
    second = index_folder(corpus, embedder, store, settings, log=lambda _m: None)
    assert (first.files_indexed, second.files_indexed, second.files_skipped, embedder.calls) == (40, 0, 40, [])
    (corpus / "n05.md").write_text("Completely different words now.\n")
    third = index_folder(corpus, embedder, store, settings, log=lambda _m: None)
    assert (third.files_indexed, third.files_skipped) == (1, 39)
    docs = store._col.get(where={"name": "n05.md"}, include=["documents"])["documents"]
    assert docs == ["Completely different words now."]


def test_a_file_that_gets_shorter_leaves_none_of_its_old_passages_behind(tmp_path, mixed):
    settings = make_settings(tmp_path, "shrink")
    embedder = CountingEmbedder()
    store = ChromaStore(settings.data_dir, settings.collection, embedder.name)
    index_folder(mixed, embedder, store, settings, log=lambda _m: None)
    before = store._col.get(where={"name": "m5.md"})["ids"]
    assert len(before) > 1
    (mixed / "m5.md").write_text("Now one short passage.\n")
    index_folder(mixed, embedder, store, settings, log=lambda _m: None)
    assert len(store._col.get(where={"name": "m5.md"})["ids"]) == 1


def test_when_the_shared_call_fails_the_files_are_redone_one_by_one(tmp_path, corpus):
    flaky = CountingEmbedder(fail_when=lambda texts: len(texts) > 1)  # only calls of one passage work
    off_stats, _, off_store = run(tmp_path, corpus, "off", batching=False)
    on_stats, emb, on_store = run(tmp_path, corpus, "on", batching=True, embedder=flaky)
    assert counts(on_stats) == counts(off_stats) == (40, 40, 0, 0, 0)
    assert snapshot(on_store) == snapshot(off_store)
    assert max(emb.calls) > 1 and emb.calls.count(1) >= 32  # it tried the batch, then went one by one


def test_one_bad_file_costs_only_that_file(tmp_path, corpus):
    (corpus / "n10.md").write_text("POISON note that the embedder cannot process.\n")
    poison = lambda texts: any("POISON" in t for t in texts)  # noqa: E731
    off_stats, _, off_store = run(tmp_path, corpus, "off", batching=False, embedder=CountingEmbedder(fail_when=poison))
    on_stats, _, on_store = run(tmp_path, corpus, "on", batching=True, embedder=CountingEmbedder(fail_when=poison))
    assert counts(on_stats) == counts(off_stats) == (39, 39, 0, 1, 0)
    assert "n10.md" in on_stats.errors[0] and on_stats.errors == off_stats.errors
    assert snapshot(on_store) == snapshot(off_store)


def test_a_stop_error_leaves_every_unwritten_file_pending_exactly_as_before(tmp_path, corpus):
    stop = AuthFailed("the key was refused")
    always = lambda texts: True  # noqa: E731
    off_stats, _, off_store = run(
        tmp_path, corpus, "off", batching=False, embedder=CountingEmbedder(fail_when=always, fail_with=stop)
    )
    on_stats, _, on_store = run(
        tmp_path, corpus, "on", batching=True, embedder=CountingEmbedder(fail_when=always, fail_with=stop)
    )
    assert off_stats.stop is not None and on_stats.stop is not None
    assert on_stats.stop.kind == off_stats.stop.kind == "auth_failed"
    assert on_stats.files_pending == off_stats.files_pending == 40
    assert sorted(on_stats.pending_paths) == sorted(off_stats.pending_paths)
    assert on_stats.files_indexed == off_stats.files_indexed == 0
    assert snapshot(on_store) == snapshot(off_store)


def test_a_stop_in_the_middle_is_the_same_run_as_without_batching_and_a_rerun_finishes(tmp_path, corpus):
    """File 21 raises a stop error while the first 20 files wait in the batch: the same 20 are indexed, the same 20 are
    pending, and a re-run (no failure) indexes exactly the pending ones."""
    stop = AuthFailed("the key was refused")
    fails_on_file_21 = lambda texts: any("Note number 20 " in t for t in texts)  # noqa: E731
    off_stats, _, off_store = run(
        tmp_path, corpus, "off", batching=False, embedder=CountingEmbedder(fail_when=fails_on_file_21, fail_with=stop)
    )
    on_stats, _, on_store = run(
        tmp_path, corpus, "on", batching=True, embedder=CountingEmbedder(fail_when=fails_on_file_21, fail_with=stop)
    )
    assert counts(on_stats) == counts(off_stats) == (20, 20, 0, 0, 20)
    assert sorted(on_stats.pending_paths) == sorted(off_stats.pending_paths)
    assert snapshot(on_store) == snapshot(off_store)
    again = index_folder(corpus, CountingEmbedder(), on_store, make_settings(tmp_path, "on"), log=lambda _m: None)
    assert (again.files_indexed, again.files_skipped, again.stop) == (20, 20, None)
    assert len(on_store.list_paths()) == 40
