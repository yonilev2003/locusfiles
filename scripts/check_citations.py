#!/usr/bin/env python3
"""Check the file:line citations in a Markdown file against this repository.

Usage:  python scripts/check_citations.py docs/security/threat-model.md [more.md ...]

Standard library only; it reads the working tree, so it runs from a clean checkout. For each Markdown
file it prints the number of lines in the file, the number of unique citations found, and every citation
that does not resolve. The exit status is 1 when any citation fails, else 0.

What counts as a citation (the regular expressions are LINE_RE and TEST_RE below):

* a path, then a colon, then a line or a range: ``src/locus/config.py:296``, ``src/locus/config.py:190-207``,
  ``src/locus/remote_guard.py:109-131,521-602``. Every number or range in a comma list is its own citation.
  A bare file name such as ``config.py:285`` is accepted when exactly one file of that name exists in the
  repository (more than one is reported as ambiguous).
* ``<tests dir>/<file>::test_name`` (a test file in the tests folder, then ``::`` and the function name), and a
  following ``::test_other`` in the same cell, which is read against the
  same file. The test function must be defined with ``def`` in that file.

A line citation resolves when the file exists and every cited line is between 1 and the file's line count.
That is all this script proves: it does not read the line and cannot tell whether the line supports the
claim. A person has to read the cited lines for that.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# A path (with or without directories) ending in a known extension, then ":" and a comma list of lines or ranges.
LINE_RE = re.compile(
    r"(?<![\w/.-])"
    r"(?P<path>(?:[\w.-]+/)*[\w.-]+\.(?:py|md|toml|json|yml|yaml|sh|csv|ts|txt))"
    r":(?P<spec>\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*)"
    r"(?![\w])"
)
# tests/<path>.py::name, optionally followed by ::other_name pieces that reuse the same file.
TEST_RE = re.compile(r"(?P<file>tests/[\w/.-]+\.py)(?P<names>(?:::\w+)+)")
CONT_RE = re.compile(r"`::(?P<name>\w+)`")

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".mypy_cache", ".ruff_cache", "build", "dist"}


def _find_by_name(name: str) -> list[Path]:
    found = []
    for path in ROOT.rglob(name):
        if path.is_file() and not (set(path.relative_to(ROOT).parts) & SKIP_DIRS):
            found.append(path)
    return found


def _line_count(path: Path, cache: dict[Path, int]) -> int:
    if path not in cache:
        cache[path] = len(path.read_text(encoding="utf-8", errors="replace").splitlines())
    return cache[path]


def _ranges(spec: str) -> list[tuple[int, int]]:
    out = []
    for part in spec.split(","):
        first, _, last = part.partition("-")
        out.append((int(first), int(last or first)))
    return out


def check_file(md: Path) -> tuple[int, set[str], set[str], list[str]]:
    """Return (lines in md, unique line citations, unique test citations, failures)."""
    text = md.read_text(encoding="utf-8")
    cache: dict[Path, int] = {}
    line_cites: set[str] = set()
    test_cites: set[str] = set()
    failures: list[str] = []

    for m in LINE_RE.finditer(text):
        raw_path = m.group("path")
        target = ROOT / raw_path
        if not target.is_file():
            if "/" in raw_path:
                failures.append(f"{raw_path}:{m.group('spec')}  file not found")
                continue
            matches = _find_by_name(raw_path)
            if len(matches) != 1:
                why = "file not found" if not matches else f"ambiguous ({len(matches)} files of that name)"
                failures.append(f"{raw_path}:{m.group('spec')}  {why}")
                continue
            target = matches[0]
        rel = target.relative_to(ROOT).as_posix()
        total = _line_count(target, cache)
        for first, last in _ranges(m.group("spec")):
            label = f"{rel}:{first}" if first == last else f"{rel}:{first}-{last}"
            line_cites.add(label)
            if first < 1 or last < first or last > total:
                failures.append(f"{label}  outside the file ({total} lines)")

    for m in TEST_RE.finditer(text):
        target = ROOT / m.group("file")
        for name in m.group("names").split("::")[1:]:
            label = f"{m.group('file')}::{name}"
            test_cites.add(label)
            if not target.is_file():
                failures.append(f"{label}  file not found")
            elif not re.search(rf"^\s*(?:async\s+)?def {re.escape(name)}\b", target.read_text(encoding="utf-8"), re.M):
                failures.append(f"{label}  no such def in that file")

    # A bare "`::test_b`" after a cited test file belongs to the last test file named before it.
    last_file = None
    for token in re.finditer(r"(?P<file>tests/[\w/.-]+\.py)(?:::\w+)+|(?P<cont>`::\w+`)", text):
        if token.group("file"):
            last_file = token.group("file")
            continue
        cont = CONT_RE.fullmatch(token.group("cont"))
        if cont and last_file:
            name = cont.group("name")
            label = f"{last_file}::{name}"
            test_cites.add(label)
            target = ROOT / last_file
            if not target.is_file() or not re.search(
                rf"^\s*(?:async\s+)?def {re.escape(name)}\b", target.read_text(encoding="utf-8"), re.M
            ):
                failures.append(f"{label}  no such def in that file")

    return len(text.splitlines()), line_cites, test_cites, sorted(set(failures))


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    bad = 0
    all_lines: set[str] = set()
    all_tests: set[str] = set()
    for arg in argv:
        md = Path(arg)
        if not md.is_absolute():
            md = Path.cwd() / md
        if not md.is_file():
            print(f"{arg}: not a file")
            bad += 1
            continue
        lines, line_cites, test_cites, failures = check_file(md)
        try:
            shown = md.relative_to(ROOT).as_posix()
        except ValueError:
            shown = arg
        print(
            f"{shown}: {lines} lines, {len(line_cites)} unique line citations, "
            f"{len(test_cites)} unique test citations, {len(failures)} failing"
        )
        for failure in failures:
            print(f"  FAIL {failure}")
        bad += len(failures)
        all_lines |= line_cites
        all_tests |= test_cites
    if len(argv) > 1:
        print(f"all files together: {len(all_lines)} unique line citations, {len(all_tests)} unique test citations")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
