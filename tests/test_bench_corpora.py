"""The committed benchmark corpus C2 matches its SHA-256 manifest, and the manifest has no stray entries."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("make_c2", ROOT / "bench" / "corpora" / "make_c2.py")
assert SPEC and SPEC.loader
make_c2 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(make_c2)


def test_c2_matches_manifest():
    got = make_c2.file_hashes(make_c2.COMMITTED)
    want = {}
    for line in make_c2.MANIFEST.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        want[name] = digest
    assert len(got) == make_c2.EXPECTED_FILES
    assert got == want


def test_c2_has_each_kind_of_file():
    names = [p.suffix for p in make_c2.COMMITTED.rglob("*") if p.is_file()]
    for ext in (".docx", ".xlsx", ".pptx", ".pdf", ".txt", ".md", ".csv"):
        assert ext in names
    assert sum(1 for n in names if n == ".pdf") == 4
