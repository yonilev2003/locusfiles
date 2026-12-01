#!/usr/bin/env python3
"""A readable list of the questions B1 missed, for error analysis (definition: ops/NIGHT-PLAN.md).

    python bench/miss_report.py --dataset finqa --split dev --embedder local --n 100

Needs the saved index and the results file of the same run (`bench/results/b1-<embedder>-dev.json`, written by
`b1.py --split dev`). Draws N misses with a fixed seed, asks the index again for the top files of each, and writes
bench/data/misses/<dataset>-<split>.md (git-ignored: it contains the datasets' text) with, per miss, the question, the
dataset's short answer, the start of the expected file and of the file ranked first, and three checks the maintainer
can sort by: does the question name the company or year of the expected file (FinQA), is the answer text inside the
expected file at all (a wrong label shows here), and which rank the expected file did have (0 = outside the top 5).
Prints the counts of each check, not the text.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SEED = 20261201


def head(path: Path, n: int = 260) -> str:
    return re.sub(r"\s+", " ", path.read_text("utf-8", errors="replace")[: n * 3]).strip()[:n]


def checks(question, expected: str) -> dict:
    """Mechanical helpers for sorting a miss; they do not decide anything."""
    stem = Path(expected).stem  # FinQA: COMPANY__YEAR__page_N
    parts = stem.split("__")
    company, year = (parts[0], parts[1]) if len(parts) >= 3 else ("", "")
    q = question.text.lower()
    return {
        "question_names_the_year": bool(year) and year in q,
        "question_names_the_company_code": bool(company) and company.lower() in q,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--split", default="dev", choices=["dev"], help="only the development split is ever read")
    ap.add_argument("--embedder", required=True, choices=["hash", "local"])
    ap.add_argument("--n", type=int, default=100)
    args = ap.parse_args()
    import b1
    from corpora import DATA, DATASETS

    results = json.loads((HERE / "results" / f"b1-{args.embedder}-dev.json").read_text("utf-8"))[args.dataset]
    ranks = results["ranks_of_median_load"]
    root, qs = DATASETS[args.dataset](args.split)
    root = root.resolve()
    by_id = {q.id: q for q in qs}
    missed = sorted(i for i, r in ranks.items() if r == 0)
    picked = random.Random(SEED).sample(missed, min(args.n, len(missed)))
    _, emb, store = b1.open_engine(args.dataset, args.embedder, False)
    tally = {"misses_in_the_run": len(missed), "sampled": len(picked), "answer_text_not_in_expected_file": 0}
    lines = [f"# Misses: {args.dataset}, {args.split}, {args.embedder} (seed {SEED}); {len(picked)} of {len(missed)}\n"]
    for n, qid in enumerate(picked, 1):
        q = by_id[qid]
        top = b1.first_files(emb, store, root, q.text)
        extra = checks(q, q.expected)
        inside = bool(q.key_fact) and q.key_fact.strip().lower() in (root / q.expected).read_text("utf-8").lower()
        tally["answer_text_not_in_expected_file"] += not inside
        for k, v in extra.items():
            tally[k] = tally.get(k, 0) + bool(v)
        lines += [
            f"## {n}. {qid}",
            f"Q: {q.text[:300]}",
            f"Short answer: {q.key_fact[:120]!r}; answer text inside the expected file: {inside}; {extra}",
            f"Expected `{q.expected}`: {head(root / q.expected)}",
            f"Ranked first `{top[0] if top else None}`: {head(root / top[0]) if top else ''}",
            f"Top files: {top}\n",
        ]
    out = DATA / "misses"
    out.mkdir(exist_ok=True)
    (out / f"{args.dataset}-{args.split}.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(tally, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
