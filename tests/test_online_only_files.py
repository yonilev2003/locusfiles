"""A file that exists only in the cloud is not read, because reading it would download it first.

OneDrive "Files On-Demand" on Windows and iCloud Drive "dataless" files on macOS look like normal files in a folder, and
the first read makes the operating system fetch the content: minutes of waiting, disk space, a hang when offline. The
walker used to read them all. It now leaves them out, says how many, and names the setting that includes them. The
checks below fake the placeholder markers, because no placeholder can be made on a test machine; what they cannot show
is that a real OneDrive or iCloud placeholder carries exactly these markers (Microsoft documents the Windows
attributes, Apple's is the SF_DATALESS flag): that needs a real cloud folder."""

from __future__ import annotations

import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("chromadb")

from locus.config import DEFAULT_EXTENSIONS, Settings  # noqa: E402
from locus.ingest import indexer  # noqa: E402
from locus.ingest.embedder import HashEmbedder  # noqa: E402
from locus.ingest.indexer import index_folder, iter_files, not_indexable, online_only  # noqa: E402
from locus.ingest.store import ChromaStore  # noqa: E402

RECALL_ON_DATA_ACCESS = 0x00400000
RECALL_ON_OPEN = 0x00040000
OFFLINE = 0x00001000
ARCHIVE = 0x00000020
SF_DATALESS = 0x40000000


def fake_stat(**extra):
    base = {"st_mode": stat.S_IFREG | 0o644, "st_nlink": 1, "st_size": 10}
    return SimpleNamespace(**{**base, **extra})


@pytest.mark.parametrize("attrs", [RECALL_ON_DATA_ACCESS, RECALL_ON_OPEN, OFFLINE, ARCHIVE | RECALL_ON_DATA_ACCESS])
def test_windows_placeholder_attributes_mark_a_file_online_only(attrs):
    assert online_only(fake_stat(st_file_attributes=attrs)) is True


def test_a_macos_dataless_file_is_online_only():
    assert online_only(fake_stat(st_flags=SF_DATALESS)) is True


@pytest.mark.parametrize(
    "extra", [{}, {"st_file_attributes": ARCHIVE}, {"st_file_attributes": 0}, {"st_flags": 0}, {"st_flags": 0x2}]
)
def test_an_ordinary_file_is_not(extra):
    assert online_only(fake_stat(**extra)) is False


def test_the_walker_leaves_it_out_unless_the_user_allows_it(monkeypatch):
    monkeypatch.delenv("LOCUS_INCLUDE_ONLINE_ONLY", raising=False)
    st = fake_stat(st_file_attributes=RECALL_ON_DATA_ACCESS)
    assert not_indexable(st) == "online_only"
    monkeypatch.setenv("LOCUS_INCLUDE_ONLINE_ONLY", "1")
    assert not_indexable(st) is None


def test_other_reasons_still_win(monkeypatch):
    monkeypatch.delenv("LOCUS_INCLUDE_ONLINE_ONLY", raising=False)
    assert not_indexable(fake_stat(st_mode=stat.S_IFIFO, st_file_attributes=RECALL_ON_DATA_ACCESS)) == "not_regular"


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.delenv("LOCUS_INCLUDE_ONLINE_ONLY", raising=False)
    root = tmp_path / "notes"
    root.mkdir()
    (root / "local.md").write_text("the zebra release plan")
    (root / "cloud-only.md").write_text("a file that is only in the cloud")  # 32 bytes, local.md has 22
    # Fake the marker for the longer file only; the real file is on disk and would be read if the check did not stop it.
    monkeypatch.setattr(indexer, "online_only", lambda st: st.st_size == 32)
    settings = Settings(
        data_dir=tmp_path / "data", collection="cloud", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=100, overlap_tokens=10, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip
    embedder = HashEmbedder()
    store = ChromaStore(settings.data_dir, settings.collection, embedder.name)
    return root, settings, embedder, store


def test_iter_files_skips_it_and_reports_the_reason(world):
    root, settings, *_ = world
    skipped: list[tuple[str, str]] = []
    files = [p.name for p in iter_files(root, settings, lambda reason, p: skipped.append((reason, p.name)))]
    assert files == ["local.md"] and ("online_only", "cloud-only.md") in skipped


def test_the_run_never_opens_it_and_says_how_many_and_how_to_include_them(world, monkeypatch):
    root, settings, embedder, store = world
    opened: list[str] = []
    real_sha = indexer.file_sha256
    monkeypatch.setattr(indexer, "file_sha256", lambda p: (opened.append(Path(p).name), real_sha(p))[1])
    lines: list[str] = []
    stats = index_folder(root, embedder, store, settings, log=lines.append)
    assert stats.files_indexed == 1 and [Path(p).name for p in store.list_paths()] == ["local.md"]
    assert "cloud-only.md" not in opened
    line = next(line for line in lines if "exist only in the cloud" in line)
    assert "1 file(s)" in line and "LOCUS_INCLUDE_ONLINE_ONLY=1" in line
    assert "cloud-only" not in line  # counts only, like the hard-link line


def test_the_user_can_include_them(world, monkeypatch):
    root, settings, embedder, store = world
    monkeypatch.setenv("LOCUS_INCLUDE_ONLINE_ONLY", "1")
    stats = index_folder(root, embedder, store, settings, log=lambda _m: None)
    assert stats.files_indexed == 2
