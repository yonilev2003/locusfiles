#!/usr/bin/env python3
"""Pre-registration hasher: write and verify bench/PREREG.md (SHA-256 of every question file and key).

    python bench/harness/prereg.py write --out bench/PREREG.md [--note TEXT] [--key LABEL=PATH ...] FILE [FILE ...]
    python bench/harness/prereg.py verify bench/PREREG.md [--root DIR] [--strict]

Paths are stored relative to --root (default: the current directory). A key kept outside the repository is
hashed in place with --key: only its hash is recorded, its content is never copied. The commit that adds
PREREG.md, made before the first run, is the pre-registration; this file is only its index.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

HEADER = "| label | path | sha256 | bytes | questions |\n| --- | --- | --- | ---: | ---: |"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_questions(path: Path) -> str:
    if path.suffix != ".json":
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return str(len(data)) if isinstance(data, (dict, list)) else ""


def rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())


def write(out: Path, files: list[Path], keys: list[str], root: Path, note: str) -> None:
    rows = []
    for f in files:
        rows.append(("file", rel(f, root), sha256_of(f), f.stat().st_size, count_questions(f)))
    for spec in keys:
        label, _, p = spec.partition("=")
        kp = Path(p)
        rows.append((f"key:{label}", str(kp.resolve()), sha256_of(kp), kp.stat().st_size, count_questions(kp)))
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%MZ")
    lines = [f"# Pre-registration (hashes written {now}, before any run)", ""]
    if note:
        lines += [note, ""]
    lines += [HEADER]
    lines += [f"| {a} | `{b}` | `{c}` | {d} | {e} |" for a, b, c, d, e in rows]
    lines += ["", "Verify: `python bench/harness/prereg.py verify bench/PREREG.md`", ""]
    out.write_text("\n".join(lines), encoding="utf-8")


def verify(prereg: Path, root: Path, strict: bool) -> int:
    bad = missing = checked = 0
    for line in prereg.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 5 or not cells[2].startswith("`") or len(cells[2].strip("`")) != 64:
            continue
        path = Path(cells[1].strip("`"))
        want = cells[2].strip("`")
        target = path if path.is_absolute() else root / path
        if not target.exists():
            missing += 1
            print(f"unavailable here: {path}")
            continue
        checked += 1
        if sha256_of(target) != want:
            bad += 1
            print(f"CHANGED: {path}")
    print(f"checked {checked}, changed {bad}, unavailable {missing}")
    return 1 if bad or (strict and missing) else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("write")
    w.add_argument("--out", type=Path, required=True)
    w.add_argument("--root", type=Path, default=Path.cwd())
    w.add_argument("--note", default="")
    w.add_argument("--key", action="append", default=[], metavar="LABEL=PATH")
    w.add_argument("files", nargs="+", type=Path)
    v = sub.add_parser("verify")
    v.add_argument("prereg", type=Path)
    v.add_argument("--root", type=Path, default=Path.cwd())
    v.add_argument("--strict", action="store_true", help="a listed file that is not present counts as a failure")
    a = ap.parse_args(argv)
    if a.cmd == "write":
        write(a.out, a.files, a.key, a.root, a.note)
        return 0
    return verify(a.prereg, a.root, a.strict)


if __name__ == "__main__":
    sys.exit(main())
