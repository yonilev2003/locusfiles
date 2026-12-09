#!/usr/bin/env python3
"""Build corpus 1b (the same files with neutral names) from a copy of corpus 1, and check it.

Usage: python make_corpus_1b.py CORPUS_1 OUT

CORPUS_1 is the `text/` folder of rust-lang/rfcs at commit 3413cff9191dbc3d0f3853d2dca633a48aa26fc9 (658 files).
OUT must not exist yet. Every file is copied byte for byte to OUT/doc-NNNN.<ext> as `results/rfcsanon-name-map.json`
says (a seeded shuffle, seed 20261209), with no subfolders. The script then prints the corpus SHA-256: over the file
names in sorted order, each name's UTF-8 bytes followed by the file's bytes. The pre-registered value is
f1cb5ad82f8aeedde6012f1e8eb70c1b36218a575cd2e28657e073a5e31ae77f. Standard library only."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

EXPECTED = "f1cb5ad82f8aeedde6012f1e8eb70c1b36218a575cd2e28657e073a5e31ae77f"
MAP = Path(__file__).resolve().parent / "results" / "rfcsanon-name-map.json"


def corpus_sha256(folder: Path) -> str:
    digest = hashlib.sha256()
    for name in sorted(p.name for p in folder.iterdir()):
        digest.update(name.encode("utf-8"))
        digest.update((folder / name).read_bytes())
    return digest.hexdigest()


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    source, out = Path(sys.argv[1]), Path(sys.argv[2])
    mapping = json.loads(MAP.read_text(encoding="utf-8"))["map"]
    found = sorted(p.relative_to(source).as_posix() for p in source.rglob("*") if p.is_file())
    if found != sorted(mapping):
        print(f"{source} does not hold the 658 files of the name map (found {len(found)})", file=sys.stderr)
        return 1
    out.mkdir(parents=True)
    for old, new in mapping.items():
        shutil.copyfile(source / old, out / new)
    sha = corpus_sha256(out)
    print(sha, "matches the pre-registered value" if sha == EXPECTED else "DOES NOT match the pre-registered value")
    return 0 if sha == EXPECTED else 1


if __name__ == "__main__":
    sys.exit(main())
