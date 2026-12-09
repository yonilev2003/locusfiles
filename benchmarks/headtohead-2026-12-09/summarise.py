#!/usr/bin/env python3
"""Recompute the head-to-head tables in README.md from the files in this folder.

Usage: python summarise.py [--per-question]   (reads results/ and sessions/ next to this file)

Per run and arm (A = reference filesystem MCP server, B = Locus): correctness from each blind scorer, mapped from the
anonymous X/Y labels to arms with the sealed arm maps; source file paths named; tool calls, wall time and model cost
from the per-session summaries the runner wrote. Standard library only."""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES, SES = HERE / "results", HERE / "sessions"
QS = [f"Q{i}" for i in range(1, 11)]
RUNS = {  # label: (session folder, arm map)
    "corpus 1, run 1": ("rfcs-run1", "arm-map-run1-SEALED.json"),
    "corpus 1, run 2": ("rfcs-run2", "arm-map-run2-SEALED.json"),
    "corpus 1b, run 1": ("rfcsanon-run1", "arm-map-rfcsanon-run1-SEALED.json"),
    "corpus 1b, run 2": ("rfcsanon-run2", "arm-map-rfcsanon-run2-SEALED.json"),
}


def load(name: str):
    return json.loads((RES / name).read_text(encoding="utf-8"))


def by_arm(xy: dict, amap: dict) -> dict:
    """{"X": v, "Y": w} for one question -> {"A": ..., "B": ...} through the sealed map."""
    return {amap[label]: value for label, value in xy.items()}


def scorer1(run: str, amap: dict) -> dict:
    """Scorer 1: correct and path citations per arm, summed over the 10 questions."""
    out = {"A": {"correct": 0.0, "strict": 0.0, "paths": 0}, "B": {"correct": 0.0, "strict": 0.0, "paths": 0}}
    if run.startswith("corpus 1,"):
        data = load("rfcs-run1-scored.json")["scores"] if run.endswith("1") else load("rfcs-run2-scored-blind.json")
        for q in QS:
            for i, label in enumerate("XY"):
                arm = amap[q][label]
                out[arm]["correct"] += data["correct"][q][i]
                out[arm]["strict"] = None  # scorer 1 recorded no strict score for corpus 1 (see README)
                out[arm]["paths"] += data["citation"][q][i]
        return out
    data = load("rfcsanon-scorer1-blind.json")["run1" if run.endswith("1") else "run2"]
    for q in QS:
        for arm, s in by_arm(data[q], amap[q]).items():
            out[arm]["correct"] += s["correct"]
            out[arm]["strict"] += s["correct_strict"]
            out[arm]["paths"] += s["citations_path"]
    return out


def scorer2(run: str, amap: dict) -> dict:
    out = {"A": {"correct": 0.0, "strict": 0.0, "paths": 0}, "B": {"correct": 0.0, "strict": 0.0, "paths": 0}}
    if run.startswith("corpus 1,"):
        data = load("scorer2-blind.json")["run1" if run.endswith("1") else "run2"]
        for q in QS:
            for arm, s in by_arm(data[q], amap[q]).items():
                out[arm]["correct"] += s["correct"]
                out[arm]["strict"] += s.get("correct_if_no_wrong_fact_rule", s["correct"])
                out[arm]["paths"] += s["citations_path_only"]
        return out
    data = load("rfcsanon-scorer2-blind.json")["run1" if run.endswith("1") else "run2"]
    for q in QS:
        for arm, s in by_arm(data[q], amap[q]).items():
            out[arm]["correct"] += s["correct"]
            out[arm]["strict"] += s["correct_strict"]
            out[arm]["paths"] += s["citations_path"]
    return out


def sessions(folder: str) -> dict:
    out = {}
    for arm in "AB":
        rows = [json.loads((SES / folder / f"{q}-{arm}.json").read_text(encoding="utf-8")) for q in QS]
        out[arm] = {
            "calls": sum(r["tool_calls"] for r in rows),
            "wall_s": sum(r["wall_s"] for r in rows),
            "cost": sum(r.get("cost_usd") or 0 for r in rows),
            "capped": sum(1 for r in rows if r.get("subtype") not in ("success", None)),
        }
    return out


def _num(value: float | None) -> str:
    return "-" if value is None else f"{value:g}"


def per_question() -> None:
    """Correctness per question and arm, scorer 1 then scorer 2 (they agree on every one)."""
    print("| Run | Arm | " + " | ".join(QS) + " |")
    print("|---|---|" + "---|" * len(QS))
    for run, (_folder, mapfile) in RUNS.items():
        amap = load(mapfile)
        if run.startswith("corpus 1,"):
            data = load("rfcs-run1-scored.json")["scores"] if run.endswith("1") else load("rfcs-run2-scored-blind.json")
            s1 = {q: {amap[q][label]: data["correct"][q][i] for i, label in enumerate("XY")} for q in QS}
        else:
            data = load("rfcsanon-scorer1-blind.json")["run1" if run.endswith("1") else "run2"]
            s1 = {q: {arm: v["correct"] for arm, v in by_arm(data[q], amap[q]).items()} for q in QS}
        for arm in "AB":
            print(f"| {run} | {arm} | " + " | ".join(f"{s1[q][arm]:g}" for q in QS) + " |")


def main() -> None:
    print(
        "| Run | Arm | Correct, scorer 1 | Correct, scorer 2 | Strict (s1 / s2) | Paths named (s1 / s2) "
        "| Tool calls | Wall time (s) | Model cost (USD) | Stopped early |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|")
    totals: dict = {}
    for run, (folder, mapfile) in RUNS.items():
        amap = load(mapfile)
        s1, s2, ses = scorer1(run, amap), scorer2(run, amap), sessions(folder)
        corpus = run.split(",")[0]
        for arm in "AB":
            t = totals.setdefault((corpus, arm), {"c1": 0.0, "c2": 0.0, "calls": 0, "wall": 0.0, "cost": 0.0, "p1": 0})
            t["c1"] += s1[arm]["correct"]
            t["c2"] += s2[arm]["correct"]
            t["p1"] += s1[arm]["paths"]
            t["calls"] += ses[arm]["calls"]
            t["wall"] += ses[arm]["wall_s"]
            t["cost"] += ses[arm]["cost"]
            print(
                f"| {run} | {arm} | {s1[arm]['correct']:g} | {s2[arm]['correct']:g} "
                f"| {_num(s1[arm]['strict'])} / {_num(s2[arm]['strict'])} | {s1[arm]['paths']} / {s2[arm]['paths']} "
                f"| {ses[arm]['calls']:,} | {ses[arm]['wall_s']:,.0f} | {ses[arm]['cost']:.2f} | {ses[arm]['capped']} |"
            )
    print()
    print("| Corpus | Arm | Correct of 20 (s1 / s2) | Paths named, scorer 1 | Tool calls | Wall time | Model cost |")
    print("|---|---|---|---|---|---|---|")
    for (corpus, arm), t in totals.items():
        print(
            f"| {corpus} | {arm} | {t['c1']:g} / {t['c2']:g} | {t['p1']} | {t['calls']:,} "
            f"| {t['wall']:,.0f} s ({t['wall'] / 60:.1f} min) | ${t['cost']:.2f} |"
        )


if __name__ == "__main__":
    import sys

    per_question() if "--per-question" in sys.argv else main()
