#!/usr/bin/env python3
"""Fetch benchmark corpus C1: the `text/` folder of rust-lang/rfcs at one pinned commit, and verify it.

    python bench/corpora/fetch_c1.py --dest /home/user/bench-corpora/c1            # fetch and verify
    python bench/corpora/fetch_c1.py --dest /home/user/bench-corpora/c1 --write-manifest   # first time only
    python bench/corpora/fetch_c1.py --dest DIR --verify-only

The corpus itself is not committed (third-party text, MIT or Apache-2.0 per the repository's two licence files);
only this script and `c1.sha256` (SHA-256 of every file) are. The corpus is used read-only, at one fixed path, and
the answer key lives outside it.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

URL = "https://github.com/rust-lang/rfcs"
COMMIT = "3413cff9191dbc3d0f3853d2dca633a48aa26fc9"  # HEAD on 2026-12-06; the short form in the plan is 3413cff
MANIFEST = Path(__file__).resolve().parent / "c1.sha256"
EXPECTED_MD_FILES = 656
KEEP = ("LICENSE-MIT", "LICENSE-APACHE")


def run(*cmd: str) -> None:
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_hashes(dest: Path) -> dict[str, str]:
    return {p.relative_to(dest).as_posix(): digest(p) for p in sorted(dest.rglob("*")) if p.is_file()}


def fetch(dest: Path) -> None:
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f"{dest} is not empty; use --verify-only or choose a new --dest")
    work = dest.parent / f".{dest.name}-fetch"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        run("git", "init", "-q", str(work))
        run("git", "-C", str(work), "remote", "add", "origin", URL)
        run("git", "-C", str(work), "fetch", "-q", "--depth", "1", "origin", COMMIT)
        run("git", "-C", str(work), "checkout", "-q", "FETCH_HEAD")
        shutil.copytree(work / "text", dest / "text")
        for name in KEEP:
            if (work / name).exists():
                shutil.copy2(work / name, dest / name)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def verify(dest: Path) -> int:
    got = file_hashes(dest)
    want = {}
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        digest_, _, name = line.partition("  ")
        if digest_ and name:
            want[name] = digest_
    md = sum(1 for n in got if n.startswith("text/") and n.endswith(".md"))
    bad = sorted(n for n in want if got.get(n) != want[n])
    extra = sorted(set(got) - set(want))
    print(
        f"files {len(got)}, markdown in text/ {md} (expected {EXPECTED_MD_FILES}), "
        f"differing {len(bad)}, extra {len(extra)}"
    )
    for n in (bad + extra)[:10]:
        print("  ", n)
    return 0 if not bad and not extra and md == EXPECTED_MD_FILES else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dest", type=Path, required=True)
    ap.add_argument("--write-manifest", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    a = ap.parse_args(argv)
    if not a.verify_only:
        fetch(a.dest)
    if a.write_manifest:
        MANIFEST.write_text("".join(f"{h}  {n}\n" for n, h in file_hashes(a.dest).items()), encoding="utf-8")
        print(f"wrote {MANIFEST} ({len(file_hashes(a.dest))} files)")
        return 0
    return verify(a.dest)


if __name__ == "__main__":
    sys.exit(main())
