#!/usr/bin/env python3
"""Blind scoring sheets: hide the arm, shuffle the order, merge the scores back.

    python bench/harness/scoresheet.py make  --runs RUNS --questions Q.json --key KEY.md --out DIR [--seed 1]
    python bench/harness/scoresheet.py merge --map DIR/blind-map.json --scores DIR/scores-A.json [--scores ...] \\
        --out DIR/scores.csv

`make` reads every `RUNS/<arm>/<qid>.summary.json` whose question is in Q.json and writes, into DIR:
  sheet.md          what a scorer sees: question, key row, answer; no arm name, shuffled order, tool names masked
  blind-map.json    item id -> arm and question (never given to the scorer)
  scores-template.json   {item: {"score": null, "flags": [], "note": ""}} for each scorer to fill in
A run that did not finish has no answer to show: it is not put on the sheet and merge scores it 0 with the flag
`incomplete`, so an arm cannot hide a failure by being skipped.

`merge` takes one or two scorers' files ({"scorer": "name", "scores": {item: {"score": 1, "flags": []}}}) and writes a
CSV with one row per run. With two scorers, a disagreement is listed, never averaged away; the final score is left
empty for those rows. Allowed scores are 0, 0.5 and 1 (protocol.md).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from pathlib import Path

MASK = re.compile(r"mcp__\w+|\blocus_\w+|\b(?:Glob|Grep|Bash|Locus|locus)\b")
ALLOWED = {0, 0.5, 1}


def mask(text: str) -> str:
    return MASK.sub("[tool]", text)


def key_row(key_text: str, qid: str) -> str:
    for line in key_text.splitlines():
        if line.startswith(f"| {qid} |"):
            return line
    return "(no key row found)"


def collect(runs: Path, questions: dict[str, str]) -> list[dict]:
    items = []
    for path in sorted(runs.glob("*/*.summary.json")):
        s = json.loads(path.read_text(encoding="utf-8"))
        if s.get("qid") in questions:
            items.append(s)
    return items


def make(runs: Path, questions_path: Path, key_path: Path, out: Path, seed: int) -> int:
    questions = json.loads(questions_path.read_text(encoding="utf-8"))
    key_text = key_path.read_text(encoding="utf-8")
    runs_found = collect(runs, questions)
    shown = [s for s in runs_found if s.get("complete") and (s.get("answer") or "").strip()]
    order = list(range(len(shown)))
    random.Random(seed).shuffle(order)
    blind: dict[str, dict] = {}
    sheet = [
        "# Scoring sheet (arms hidden, order shuffled)",
        "",
        "Score each item 0, 0.5 or 1 against its key row. Flags: declined, hallucinated, completeness_unchecked. "
        "Tool names in the answers are masked; other traces of the method may remain.",
        "",
    ]
    for n, idx in enumerate(order, 1):
        s = shown[idx]
        item = f"S{n:04d}"
        blind[item] = {"arm": s["arm"], "qid": s["qid"]}
        sheet += [
            f"## {item}",
            f"**Question ({s['qid']}):** {questions[s['qid']]}",
            "",
            f"**Key:** {key_row(key_text, s['qid'])}",
            "",
            "**Answer:**",
            "",
            mask(s["answer"]).strip(),
            "",
        ]
    for s in runs_found:
        if s not in shown:
            blind[f"X-{s['arm']}-{s['qid']}"] = {"arm": s["arm"], "qid": s["qid"], "auto_zero": "incomplete"}
    out.mkdir(parents=True, exist_ok=True)
    (out / "sheet.md").write_text("\n".join(sheet) + "\n", encoding="utf-8")
    (out / "blind-map.json").write_text(json.dumps(blind, indent=2, ensure_ascii=False), encoding="utf-8")
    template = {k: {"score": None, "flags": [], "note": ""} for k in blind if not k.startswith("X-")}
    (out / "scores-template.json").write_text(json.dumps(template, indent=2), encoding="utf-8")
    print(f"{len(shown)} items on the sheet, {len(runs_found) - len(shown)} incomplete runs scored 0 at merge")
    return 0


def load_scores(paths: list[Path]) -> dict[str, dict[str, dict]]:
    scorers: dict[str, dict[str, dict]] = {}
    for p in paths:
        data = json.loads(p.read_text(encoding="utf-8"))
        name = data.get("scorer") or p.stem
        scorers[name] = data["scores"]
    return scorers


def merge(map_path: Path, score_paths: list[Path], out: Path) -> int:
    blind = json.loads(map_path.read_text(encoding="utf-8"))
    scorers = load_scores(score_paths)
    names = sorted(scorers)
    rows, problems = [], []
    for item, meta in blind.items():
        row = {"arm": meta["arm"], "qid": meta["qid"], "item": item}
        if meta.get("auto_zero"):
            row.update({f"score_{n}": 0 for n in names})
            row.update({"final": 0, "flags": meta["auto_zero"], "disagree": ""})
            rows.append(row)
            continue
        vals, flags = [], set()
        for n in names:
            entry = scorers[n].get(item)
            if entry is None or entry.get("score") not in ALLOWED:
                problems.append(f"{n}: {item} has no valid score")
                vals.append(None)
                continue
            vals.append(entry["score"])
            flags.update(entry.get("flags", []))
            row[f"score_{n}"] = entry["score"]
        agree = len(set(vals)) == 1 and vals[0] is not None
        row.update(
            {"final": vals[0] if agree else "", "flags": ";".join(sorted(flags)), "disagree": "" if agree else "yes"}
        )
        rows.append(row)
    if problems:
        print("\n".join(problems[:20]), file=sys.stderr)
        return 2
    fields = ["arm", "qid", "item", *[f"score_{n}" for n in names], "final", "flags", "disagree"]
    with out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["arm"], r["qid"])))
    disagreements = [r for r in rows if r["disagree"]]
    totals: dict[str, float] = {}
    for r in rows:
        if r["final"] != "":
            totals[r["arm"]] = totals.get(r["arm"], 0) + float(r["final"])
    print("agreed totals per arm:", {a: totals[a] for a in sorted(totals)})
    print(
        f"{len(disagreements)} disagreements listed, not averaged:", [f"{r['arm']}/{r['qid']}" for r in disagreements]
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--runs", type=Path, required=True)
    m.add_argument("--questions", type=Path, required=True)
    m.add_argument("--key", type=Path, required=True)
    m.add_argument("--out", type=Path, required=True)
    m.add_argument("--seed", type=int, default=1)
    g = sub.add_parser("merge")
    g.add_argument("--map", type=Path, required=True)
    g.add_argument("--scores", type=Path, action="append", required=True)
    g.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "make":
        return make(a.runs, a.questions, a.key, a.out, a.seed)
    return merge(a.map, a.scores, a.out)


if __name__ == "__main__":
    sys.exit(main())
