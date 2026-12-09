"""Office lock files ("~$Report.docx": Word, Excel and PowerPoint write one next to a document while it is open) are
left out by name before anything opens them. They used to be parsed as documents and counted as errors ("File is not a
zip file"); now the walk, the serve-time stat scan, the watcher and the estimate all leave them out, and `locus index`
lists them in its end-of-run report as not indexed. Offline, HashEmbedder."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from locus.config import DEFAULT_EXTENSIONS, Settings
from locus.ingest import estimator
from locus.ingest.indexer import SKIP_REASONS, iter_files, office_lock_file, skipped_report
from locus.ingest.scan import StatScan

LOCKS = ("~$Report.docx", "~$udget.xlsx", "~$eck.pptx", "~$notes.md")


def _lock_bytes(owner: str = "Dana") -> bytes:
    """What Office writes: the owner's name as a counted ANSI string, then again in UTF-16, padded to 162 bytes."""
    data = bytes([len(owner)]) + owner.encode("ascii").ljust(54, b"\0") + bytes([len(owner), 0])
    return (data + owner.encode("utf-16-le")).ljust(162, b"\0")


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data", collection="locks", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=200, overlap_tokens=10, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    root = (tmp_path / "notes").resolve()
    (root / "sub").mkdir(parents=True)
    for name in LOCKS:
        (root / name).write_bytes(_lock_bytes())
    (root / "sub" / "~$plan.docx").write_bytes(_lock_bytes())
    (root / "real.md").write_text("a real note about the zebra release plan. " * 5)
    (root / "a~$b.md").write_text("a note whose name only contains the two characters. " * 5)
    return root


@pytest.mark.parametrize(
    ("name", "lock"),
    [("~$Report.docx", True), ("~$x.md", True), ("~Report.docx", False), ("$Report.docx", False), ("a~$b.md", False)],
)
def test_the_name_rule(name, lock):
    assert office_lock_file(name) is lock


def test_the_walk_leaves_them_out_with_their_own_reason(folder, tmp_path):
    skipped: list[tuple[str, str]] = []
    files = list(iter_files(folder, _settings(tmp_path), on_skip=lambda r, p: skipped.append((r, p.name))))
    assert sorted(p.name for p in files) == ["a~$b.md", "real.md"]
    assert sorted(n for r, n in skipped if r == "office_lock") == sorted([*LOCKS, "~$plan.docx"])
    assert "office_lock" in SKIP_REASONS


def test_the_serve_time_scan_agrees_with_the_walk(folder, tmp_path):
    settings = _settings(tmp_path)
    scan = StatScan(folder, settings, None, None, lambda: False, ())
    assert [p for p, _mtime in scan.files()] == [str(p) for p in iter_files(folder, settings)]


def test_indexing_counts_them_as_left_out_not_as_errors(folder, tmp_path):
    pytest.importorskip("chromadb")
    from locus.ingest.embedder import HashEmbedder
    from locus.ingest.indexer import index_folder
    from locus.ingest.store import ChromaStore

    settings = _settings(tmp_path)
    store = ChromaStore(settings.data_dir, settings.collection, "hash")
    stats = index_folder(folder, HashEmbedder(), store, settings, log=lambda _m: None)
    assert stats.errors == [] and stats.files_indexed == 2
    assert sorted(Path(p).name for p in stats.skipped_files["office_lock"]) == sorted([*LOCKS, "~$plan.docx"])
    lines = skipped_report(stats)
    assert any(line.startswith("not indexed, an Office lock file") and "5 file(s)" in line for line in lines)
    assert sorted(Path(p).name for p in store.list_paths()) == ["a~$b.md", "real.md"]


def test_the_estimate_names_them(folder, tmp_path):
    result = estimator.scan(folder, _settings(tmp_path))
    assert result.excluded["office_lock"] == 5
    assert any("5 Office lock files (~$ name)" in line for line in estimator.exclusion_lines(result))


def test_the_watcher_never_opens_one(tmp_path, monkeypatch):
    pytest.importorskip("watchdog")
    pytest.importorskip("chromadb")
    from locus.ingest import watcher
    from locus.ingest.embedder import HashEmbedder
    from locus.ingest.store import ChromaStore

    root = (tmp_path / "watched").resolve()
    root.mkdir()
    settings = _settings(tmp_path)
    store = ChromaStore(settings.data_dir, settings.collection, "hash")
    opened: list[str] = []
    real_index_file = watcher.index_file

    def recording(path, *args, **kwargs):
        opened.append(Path(path).name)
        return real_index_file(path, *args, **kwargs)

    monkeypatch.setattr(watcher, "index_file", recording)
    stop = threading.Event()
    thread = threading.Thread(
        target=watcher.watch_folder,
        args=(root, HashEmbedder(), store, settings),
        kwargs={"debounce_seconds": 0.1, "poll_seconds": 0.1, "stop": stop},
        daemon=True,
    )
    thread.start()
    try:
        time.sleep(0.3)  # let the observer start
        (root / "~$Report.docx").write_bytes(_lock_bytes())
        (root / "~$notes.md").write_bytes(_lock_bytes())
        (root / "good.md").write_text("a note written after the document was opened. " * 3)
        deadline = time.monotonic() + 5
        while "good.md" not in opened and time.monotonic() < deadline:
            time.sleep(0.05)
        time.sleep(0.5)  # past the debounce of the lock files, written first
        (root / "~$Report.docx").unlink()  # Office deletes it when the document closes
        time.sleep(0.5)
    finally:
        stop.set()
        thread.join(timeout=5)
    assert "good.md" in opened, "the watcher never indexed the ordinary note"
    assert not [n for n in opened if n.startswith("~$")]
    assert [Path(p).name for p in store.list_paths()] == ["good.md"]
