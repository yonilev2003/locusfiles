#!/usr/bin/env python3
"""Change gates: checks that must keep passing as the code changes, and a one-page summary of a change.

    python scripts/gates.py check                  # run every gate; exit 1 if one fails; prints the baseline hash
    python scripts/gates.py check --expect-hash H  # also fail if the baseline is not the one the reviewer expects
    python scripts/gates.py update                 # rewrite gates/baseline.json from the tree (a maintainer action)
    python scripts/gates.py summary --base REF     # one page: what changed, tests added and removed, gate results

Gates, each named in its failure line:
  protected-calls     a function the baseline lists must still contain at least the listed number of calls to the
                      named function (for example `locus_read_file` must call `guard.read_refusal`). Found by parsing
                      the source, so a deleted call fails even if every test still passes.
  tests-not-removed   every test function the baseline lists must still exist in its file. A test that is added is
                      allowed (and reported, so the baseline can be updated); one that is removed or renamed fails.
  baseline-hash       only with --expect-hash: the baseline file's sha256 must equal the one given. This is what stops
                      a change from passing by quietly weakening the baseline in the same commit.

Standard library only. The baseline lives in gates/baseline.json and is changed only on purpose.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = Path("gates") / "baseline.json"

# What `update` records as protected: (file, function, dotted call, why). Adding an entry here is a decision.
PROTECTED = [
    (
        "src/locus/mcp_server.py",
        "locus_read_file",
        "guard.read_refusal",
        "folder rules apply to what the MCP read tool opens",
    ),
    (
        "src/locus/mcp_server.py",
        "locus_read_file",
        "secret_content",
        "credential-shaped files are refused by the MCP read tool",
    ),
    (
        "src/locus/service.py",
        "read_file",
        "guard.read_refusal",
        "folder rules apply to what the API and CLI read path opens",
    ),
]


def dotted(node: ast.AST) -> str:
    """`guard.read_refusal` for a call to guard.read_refusal(...); "" for anything that is not a plain name chain."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def count_calls(root: Path, file: str, function: str, call: str) -> int | None:
    """How many times `function` in `file` calls `call`; None when the file or the function is not there."""
    path = root / file
    if not path.is_file():
        return None
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == function:
            return sum(1 for n in ast.walk(node) if isinstance(n, ast.Call) and dotted(n.func) == call)
    return None


def test_names(root: Path) -> dict[str, list[str]]:
    """Test function names per test file (`name`, or `Class::name` for a method), found by parsing, not by running."""
    found: dict[str, list[str]] = {}
    for path in sorted((root / "tests").rglob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = [
            n.name
            for n in tree.body
            if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name.startswith("test")
        ]
        for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
            names += [
                f"{cls.name}::{m.name}"
                for m in cls.body
                if isinstance(m, ast.FunctionDef | ast.AsyncFunctionDef) and m.name.startswith("test")
            ]
        found[path.relative_to(root).as_posix()] = sorted(names)
    return found


def make_baseline(root: Path, protected=PROTECTED) -> dict:
    entries = []
    for file, function, call, why in protected:
        n = count_calls(root, file, function, call)
        if not n:
            raise SystemExit(f"cannot record {file}::{function} -> {call}: found {n} calls")
        entries.append({"file": file, "function": function, "call": call, "min_calls": n, "why": why})
    return {"protected_calls": entries, "tests": test_names(root)}


def dump(baseline: dict) -> str:
    """Stable JSON: the protected entries indented, each test file's names on one line."""
    out = json.dumps({"protected_calls": baseline["protected_calls"]}, indent=1)[:-2]  # drop the closing brace
    tests = ",\n".join(f"  {json.dumps(f)}: {json.dumps(n)}" for f, n in sorted(baseline["tests"].items()))
    return out + ',\n "tests": {\n' + tests + "\n }\n}\n"


def baseline_hash(root: Path) -> str:
    return hashlib.sha256((root / BASELINE).read_bytes()).hexdigest()


def run_gates(root: Path, expect_hash: str | None = None) -> list[tuple[str, bool, str]]:
    """(gate, passed, detail) for every failure and one passing line per gate."""
    baseline = json.loads((root / BASELINE).read_text(encoding="utf-8"))
    results: list[tuple[str, bool, str]] = []
    bad = []
    for e in baseline["protected_calls"]:
        n = count_calls(root, e["file"], e["function"], e["call"])
        if n is None or n < e["min_calls"]:
            where = "is missing" if n is None else f"calls {e['call']} {n} time(s)"
            bad.append(f"{e['file']}::{e['function']} {where}; the baseline needs {e['min_calls']} ({e['why']})")
    results += [("protected-calls", False, b) for b in bad] or [
        ("protected-calls", True, f"{len(baseline['protected_calls'])} entries")
    ]
    now = test_names(root)
    missing = [
        f"{f}::{name}" if f in now else f"{f} (the whole file)"
        for f, names in baseline["tests"].items()
        for name in (names if f in now else [""])
        if f not in now or name not in now[f]
    ]
    added = sum(len(set(names) - set(baseline["tests"].get(f, []))) for f, names in now.items())
    results += [("tests-not-removed", False, m) for m in sorted(set(missing))] or [
        (
            "tests-not-removed",
            True,
            f"{sum(map(len, baseline['tests'].values()))} tests present, {added} not in the baseline yet",
        )
    ]
    if expect_hash is not None:
        actual = baseline_hash(root)
        ok = actual == expect_hash
        results.append(("baseline-hash", ok, "matches" if ok else f"expected {expect_hash}, the baseline is {actual}"))
    return results


def cmd_check(root: Path, expect_hash: str | None) -> int:
    results = run_gates(root, expect_hash)
    for gate, ok, detail in results:
        print(f"{'PASS' if ok else 'FAIL'} {gate}: {detail}")
    print(f"baseline sha256: {baseline_hash(root)}")
    return 0 if all(ok for _, ok, _ in results) else 1


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout


def summary(root: Path, base: str) -> str:
    stat = git(root, "diff", "--shortstat", f"{base}...HEAD").strip() or "no changes"
    files = [line.split("\t") for line in git(root, "diff", "--numstat", f"{base}...HEAD").splitlines()]
    diff = git(root, "diff", "-U0", f"{base}...HEAD", "--", "tests")
    added = [
        ln[1:].split("(")[0].replace("def ", "").strip()
        for ln in diff.splitlines()
        if ln.startswith("+def test") or ln.startswith("+    def test")
    ]
    removed = [
        ln[1:].split("(")[0].replace("def ", "").strip()
        for ln in diff.splitlines()
        if ln.startswith("-def test") or ln.startswith("-    def test")
    ]
    lines = [f"# Change summary: {base}...HEAD", "", f"{stat}", "", f"Files ({len(files)}), largest changes first:"]
    for added_n, removed_n, name in sorted(
        files, key=lambda f: -(int(f[0]) + int(f[1])) if f[0].isdigit() and f[1].isdigit() else 0
    )[:12]:
        lines.append(f"- {name}: +{added_n} -{removed_n}")
    lines += ["", f"Tests added: {len(added)}; removed or renamed: {len(removed)}"]
    lines += [f"- removed: {name}" for name in removed[:10]]
    lines += ["", "Gates:"]
    lines += [f"- {'PASS' if ok else 'FAIL'} {gate}: {detail}" for gate, ok, detail in run_gates(root)]
    lines += ["", f"baseline sha256: {baseline_hash(root)}"]
    return "\n".join(lines[:60]) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="run the gates")
    check.add_argument("--expect-hash")
    sub.add_parser("update", help="rewrite the baseline from the tree")
    summ = sub.add_parser("summary", help="one-page change summary")
    summ.add_argument("--base", required=True)
    args = ap.parse_args()
    if args.command == "check":
        return cmd_check(ROOT, args.expect_hash)
    if args.command == "update":
        (ROOT / BASELINE).parent.mkdir(exist_ok=True)
        (ROOT / BASELINE).write_text(dump(make_baseline(ROOT)), encoding="utf-8")
        print(f"wrote {BASELINE}; baseline sha256: {baseline_hash(ROOT)}")
        return 0
    sys.stdout.write(summary(ROOT, args.base))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
