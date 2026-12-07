#!/usr/bin/env python3
"""Blind model scoring for the baseline (task B3) and later runs.

    python bench/harness/score.py sheets --runs RUNS --out DIR     # one blind sheet per question set
    python bench/harness/score.py score  --out DIR --scorer opus   # headless claude, no tools, fresh session per batch
    python bench/harness/score.py merge  --out DIR                 # DIR/scores.csv; disagreements counted, not named
    python bench/harness/score.py extras --runs RUNS --out DIR     # citations and the decline check, from transcripts

The sheets come from `scoresheet.py` (arm hidden, order shuffled, tool names masked). The key of the frozen ten uses
the ids Q1 to Q10 and the question file C1-Q1 to C1-Q10, so a derived copy of that key with the prefix added is written
under DIR for the sheet; the key itself is only read. A scorer never has tools, and each batch is a fresh session.
Nothing here prints a per-question result: only counts. The decline check and the citation count are computed from the
transcripts and are never shown to a scorer.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import scoresheet  # noqa: E402

KEYS = Path("/home/user/bench-keys")
SETS = {  # name -> (question file, key file, add the C1- prefix to the key's ids)
    "c1-core": ("bench/questions/c1-core.json", "c1-core-answer-key.md", True),
    "c2-v2": ("bench/questions/c2-v2.json", "c2-v2-answer-key.md", False),
}
ALLOWED = {0, 0.5, 1}


def key_text(name: str, out: Path) -> Path:
    _, key_file, prefix = SETS[name]
    text = (KEYS / key_file).read_text(encoding="utf-8")
    if prefix:
        text = re.sub(r"(?m)^\| Q(\d+)( \([a-z]+\))? \|", r"| C1-Q\1 |", text)
    path = out / name / "key.derived.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def conventions(text: str) -> str:
    """The key's prose (its conventions and notes for scorers), not its title and not its table rows."""
    return "\n".join(ln for ln in text.splitlines() if ln.strip() and not ln.startswith(("|", "# ")))


def make_sheets(a: argparse.Namespace) -> int:
    for name, (qfile, _, _) in SETS.items():
        d = a.out / name
        rc = scoresheet.make(a.runs, ROOT / qfile, key_text(name, a.out), d, a.seed)
        if rc:
            return rc
    return 0


def split_items(sheet: str) -> dict[str, str]:
    parts = re.split(r"(?m)^## (S\d{4})\n", sheet)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)} if len(parts) > 2 else {}


def parse_json(text: str) -> dict[str, Any]:
    lo, hi = text.find("{"), text.rfind("}")
    if lo < 0 or hi <= lo:
        raise ValueError("no JSON object in the scorer's answer")
    return json.loads(text[lo : hi + 1])


def ask(model: str, prompt: str) -> tuple[str, list[str]]:
    cmd = [
        "claude", "-p", "--model", model, "--effort", "high", "--tools", "", "--setting-sources", "",
        "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--no-session-persistence",
        "--output-format", "json",
    ]  # fmt: skip
    proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=1500)
    if proc.returncode != 0:
        raise RuntimeError(f"claude exited {proc.returncode}: {proc.stderr[-300:]}")
    body = json.loads(proc.stdout)
    return str(body.get("result") or ""), sorted((body.get("modelUsage") or {}).keys())


def run_scorer(a: argparse.Namespace) -> int:
    template = (HERE / "scorer-prompt.md").read_text(encoding="utf-8")
    for name in SETS:
        d = a.out / name
        items = split_items((d / "sheet.md").read_text(encoding="utf-8"))
        target = d / f"scores-{a.scorer}.json"
        done: dict[str, Any] = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {"scores": {}}
        todo = [k for k in items if k not in done["scores"]]
        conv = conventions((d / "key.derived.md").read_text(encoding="utf-8"))
        models: set[str] = set(done.get("models", []))
        for i in range(0, len(todo), a.batch):
            ids = todo[i : i + a.batch]
            prompt = template.format(conventions=conv, items="\n\n".join(f"### {k}\n{items[k]}" for k in ids))
            for attempt in (1, 2):
                text, used = ask(a.model or a.scorer, prompt)
                try:
                    got = parse_json(text)
                    bad = [k for k in ids if k not in got or got[k].get("score") not in ALLOWED]
                    if not bad:
                        break
                    raise ValueError(f"missing or invalid scores for {len(bad)} items")
                except (ValueError, AttributeError) as exc:
                    if attempt == 2:
                        print(f"{name}: batch {i // a.batch} failed twice: {exc}", file=sys.stderr)
                        return 5
            models.update(used)
            done["scores"].update({k: got[k] for k in ids})
            done.update({"scorer": a.scorer, "models": sorted(models)})
            target.write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
            print(f"{name}: {len(done['scores'])}/{len(items)} items scored by {a.scorer}", flush=True)
    return 0


def merge_scores(a: argparse.Namespace) -> int:
    rows: list[dict[str, str]] = []
    for name in SETS:
        d = a.out / name
        files = sorted(d.glob("scores-*.json"))
        if not files:
            continue
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):  # merge prints arm/qid of disagreements
            rc = scoresheet.merge(d / "blind-map.json", files, d / "scores.csv")
        if rc:
            print(f"{name}: merge failed", file=sys.stderr)
            return rc
        with (d / "scores.csv").open(encoding="utf-8", newline="") as fh:
            part = list(csv.DictReader(fh))
        rows += part
        print(f"{name}: {len(files)} scorers, {sum(r['disagree'] == 'yes' for r in part)} items with a disagreement")
    allfields = sorted({k for r in rows for k in r})
    with (a.out / "scores.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=allfields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows in {a.out / 'scores.csv'}")
    return 0


def expected_paths(key: str, qid: str) -> list[str]:
    for line in key.splitlines():
        if line.startswith(f"| {qid} "):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            return re.findall(r"`([^`]+)`", cells[2]) if len(cells) > 2 else []
    return []


def make_extras(a: argparse.Namespace) -> int:
    out_rows = []
    for name, (qfile, _, _) in SETS.items():
        key = key_text(name, a.out).read_text(encoding="utf-8")
        for qid in json.loads((ROOT / qfile).read_text(encoding="utf-8")):
            paths = expected_paths(key, qid)
            for sp in sorted(a.runs.glob(f"*/{qid}.summary.json")):
                s = json.loads(sp.read_text(encoding="utf-8"))
                answer = (s.get("answer") or "").lower()
                cited = sum(Path(p).name.lower() in answer for p in paths)
                out_rows.append(
                    {"arm": s["arm"], "qid": qid, "expected": len(paths), "cited": cited,
                     "searched": int(s["arm"] != "Z" and int(s.get("tool_calls") or 0) > 0)}
                )  # fmt: skip
    with (a.out / "extras.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["arm", "qid", "expected", "cited", "searched"])
        w.writeheader()
        w.writerows(out_rows)
    print(f"{len(out_rows)} rows in {a.out / 'extras.csv'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("sheets", "score", "merge", "extras"):
        p = sub.add_parser(name)
        p.add_argument("--out", type=Path, required=True)
        if name in ("sheets", "extras"):
            p.add_argument("--runs", type=Path, required=True)
        if name == "sheets":
            p.add_argument("--seed", type=int, default=1207)
        if name == "score":
            p.add_argument("--scorer", required=True, help="a label for the file name, e.g. opus or sonnet")
            p.add_argument("--model", default="", help="the claude model alias (default: the scorer label)")
            p.add_argument("--batch", type=int, default=8)
    a = ap.parse_args(argv)
    return {"sheets": make_sheets, "score": run_scorer, "merge": merge_scores, "extras": make_extras}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
