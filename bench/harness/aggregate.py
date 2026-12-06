#!/usr/bin/env python3
"""Collect per-run summaries into one table: tokens, tool calls, time. Medians and worst cases, never only means.

python bench/harness/aggregate.py RUNS_DIR            # one CSV row per run
python bench/harness/aggregate.py RUNS_DIR --summary  # per arm: n, median and worst case
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path
from typing import Any

COLUMNS = [
    "arm",
    "qid",
    "complete",
    "wall_s",
    "tokens_processed",
    "output_tokens",
    "tool_calls",
    "num_turns",
    "suspect",
]
METRICS = ["tokens_processed", "tool_calls", "num_turns", "wall_s"]


def load(runs: Path) -> list[dict[str, Any]]:
    rows = []
    for f in sorted(runs.rglob("*.summary.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        d["suspect"] = len(d.get("suspect_paths") or [])
        rows.append(d)
    return rows


def per_arm(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for arm in sorted({r["arm"] for r in rows}):
        sel = [r for r in rows if r["arm"] == arm and r.get("complete")]
        item: dict[str, Any] = {
            "arm": arm,
            "n": len(sel),
            "incomplete": sum(1 for r in rows if r["arm"] == arm) - len(sel),
        }
        for m in METRICS:
            vals = [r[m] for r in sel if isinstance(r.get(m), (int, float))]
            item[f"{m}_median"] = statistics.median(vals) if vals else ""
            item[f"{m}_max"] = max(vals) if vals else ""
        out.append(item)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", type=Path)
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args(argv)
    rows = load(a.runs)
    if a.summary:
        table = per_arm(rows)
        fields = list(table[0]) if table else ["arm"]
        w = csv.DictWriter(sys.stdout, fieldnames=fields, lineterminator="\n")
    else:
        w = csv.DictWriter(sys.stdout, fieldnames=COLUMNS, extrasaction="ignore", lineterminator="\n")
        table = rows
    w.writeheader()
    w.writerows(table)
    return 0


if __name__ == "__main__":
    sys.exit(main())
