"""A Windows directory junction inside an indexed folder is not followed.

os.walk leaves a symlink alone but enters a junction as if it were a folder, so on a GitHub Windows runner a junction
pointing outside the indexed folder, or at Downloads, was walked and its files were indexed (Python 3.11 and 3.12,
2026-12-08; `locus read` refused the same files, but search returned their text). A junction cannot be made on a
Mac or a Linux machine, so the tests make is_junction answer True for one folder; the Windows probe is the real check
(scripts/os_probe.py, P04 and P06b)."""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

pytest.importorskip("chromadb")

from locus.config import DEFAULT_EXTENSIONS, Settings  # noqa: E402
from locus.ingest import indexer, scan  # noqa: E402
from locus.ingest.indexer import is_junction, iter_files  # noqa: E402
from locus.ingest.scan import StatScan  # noqa: E402


@pytest.fixture
def tree(tmp_path, monkeypatch):
    root = (tmp_path / "notes").resolve()
    for rel in ("keep.md", "docs/inside.md", "junction-dir/outside-target.md"):
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"text of {rel}")
    marked = {str(root / "junction-dir")}
    monkeypatch.setattr(indexer, "is_junction", lambda p: str(p) in marked)
    monkeypatch.setattr(scan, "is_junction", lambda p: str(p) in marked)
    settings = Settings(
        data_dir=tmp_path / "data", collection="junction", embedder="hash", voyage_model="", openai_model="",
        local_model="", chunk_tokens=100, overlap_tokens=10, max_file_mb=5, extensions=DEFAULT_EXTENSIONS,
    )  # fmt: skip
    return root, settings


def test_the_walker_does_not_enter_it_and_says_why(tree):
    root, settings = tree
    skipped: list[tuple[str, str]] = []
    files = sorted(p.name for p in iter_files(root, settings, lambda reason, p: skipped.append((reason, p.name))))
    assert files == ["inside.md", "keep.md"] and ("symlink", "junction-dir") in skipped


def test_the_stat_scan_agrees_with_the_walker(tree):
    root, settings = tree
    walked = sorted(str(p) for p in iter_files(root, settings))
    scanned = sorted(path for path, _mtime in StatScan(root, settings, None, None, lambda: False, ()).files())
    assert scanned == walked and not any("outside-target" in p for p in scanned)


def test_is_junction_is_never_true_off_windows(tmp_path, monkeypatch):
    monkeypatch.setattr(indexer, "_on_windows", lambda: False)
    assert is_junction(tmp_path) is False


def test_on_windows_python_311_the_reparse_tag_decides(tmp_path, monkeypatch):
    monkeypatch.setattr(indexer, "_on_windows", lambda: True)
    monkeypatch.delattr(os.path, "isjunction", raising=False)
    tag = 0xA0000003  # IO_REPARSE_TAG_MOUNT_POINT
    monkeypatch.setattr(os, "lstat", lambda p: SimpleNamespace(st_reparse_tag=tag))
    assert is_junction(tmp_path) is True
    monkeypatch.setattr(os, "lstat", lambda p: SimpleNamespace(st_reparse_tag=0xA000000C))
    assert is_junction(tmp_path) is False  # a true symlink has its own check
    monkeypatch.setattr(os, "lstat", lambda p: (_ for _ in ()).throw(OSError("gone")))
    assert is_junction(tmp_path) is False


def test_on_windows_python_312_it_uses_os_path_isjunction(tmp_path, monkeypatch):
    monkeypatch.setattr(indexer, "_on_windows", lambda: True)
    monkeypatch.setattr(os.path, "isjunction", lambda p: os.path.basename(str(p)) == "j", raising=False)
    assert is_junction(tmp_path / "j") is True and is_junction(tmp_path / "other") is False
