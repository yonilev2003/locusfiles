#!/usr/bin/env python3
"""Lift kit, part 2: blind judging items and scoring (definitions: bench/README.md; part 1: bench/lift_kit.py).

    python bench/lift_score.py judge-items            # runs.jsonl -> judge-items.jsonl (no arm labels) + judge-map.json
    python bench/lift_score.py score --judgments judged.jsonl

The judge gets only judge-items.jsonl (question, key facts, answer, raw transcript; order shuffled by a fixed seed) and
returns one line per item: {"id": "j007", "pass": true, "reason": "...", "cause": "a"|"b"|"c" (optional)}. "pass" means
correct by the key facts AND supported by the passage the assistant was given (items with the no-tools note: correct
alone). That a cited path has the file name of an expected file is computed here.
Arm C passes are reported as general knowledge and left out of A versus B. For the rest: pass rates (Wilson 95%),
failure causes as the judge gave them (a: did not search, b: search missed, c: found but wrong), and the paired
difference A minus B with its interval, always reported, also when it contains zero.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lift_kit import ARMS, DRAWN, RUNS, SEED, load_runs  # noqa: E402
from stats import paired_difference, wilson  # noqa: E402

LIFT_DIR = HERE / "data" / "lift"
ITEMS = LIFT_DIR / "judge-items.jsonl"
MAP = LIFT_DIR / "judge-map.json"
OUT = HERE / "results" / "lift-score.json"


def build_items(runs: list[dict], questions: dict[tuple[str, str], tuple[str, str]], seed: int = SEED):
    """Blind items, shuffled by sha256(seed, dataset, id, arm), plus the private item -> (dataset, id, arm) map.
    `questions` maps (dataset, id) to (question text, key facts)."""
    ordered = sorted(
        runs, key=lambda r: hashlib.sha256(f"{seed}:{r['dataset']}:{r['id']}:{r['arm']}".encode()).hexdigest()
    )
    items, mapping = [], {}
    for n, r in enumerate(ordered, 1):
        text, facts = questions[(r["dataset"], r["id"])]
        item = f"j{n:03d}"
        entry = {"id": item, "question": text, "key_facts": facts, "answer": r["answer"], "transcript": r["stdout"]}
        if r["arm"] == "C":  # no passages exist for a no-tools answer; this says nothing about A versus B
            entry["note"] = "No tools or files were available here: pass means correct by the key facts alone."
        items.append(entry)
        mapping[item] = {"dataset": r["dataset"], "id": r["id"], "arm": r["arm"]}
    return items, mapping


def cites_expected(sources: list[str], expected: str) -> bool:
    name = expected.replace("\\", "/").rsplit("/", 1)[-1]
    return any(s.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] == name for s in sources)


def isolation(runs: list[dict]) -> dict:
    """Runs whose own tool-call log breaks the arm's definition: C called any tool, A called a tool that is not
    Locus's, B called an MCP tool. Runs with no tool log (not stream-json output) cannot be checked and are counted."""
    bad, unchecked = {"A": 0, "B": 0, "C": 0}, 0
    for r in runs:
        calls = r.get("tool_calls")
        if calls is None:
            unchecked += 1
        elif r["arm"] == "C" and calls:
            bad["C"] += 1
        elif r["arm"] == "A" and any(not c.startswith("mcp__locus__") for c in calls):
            bad["A"] += 1
        elif r["arm"] == "B" and any(c.startswith("mcp__") for c in calls):
            bad["B"] += 1
    return {"runs_breaking_their_arm": bad, "runs_without_tool_log": unchecked}


def rate(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": k / n if n else 0.0, "ci_low": lo, "ci_high": hi}


def passed(name: str, arm: str, qid: str, judged: dict, by_key: dict, expected: dict) -> bool:
    """The judge said pass AND (for A and B) a cited file is an expected file. C has no files to cite."""
    j, r = judged.get((name, qid, arm)), by_key.get((name, qid, arm))
    if j is None or r is None:
        return False
    return bool(j.get("pass")) and (arm == "C" or cites_expected(r["sources"], expected[(name, qid)]))


def score(
    drawn: dict[str, list[str]],
    expected: dict[tuple[str, str], str],
    runs: list[dict],
    judged: dict[tuple[str, str, str], dict],
    allow_incomplete: bool = False,
) -> dict:
    """`judged` maps (dataset, id, arm) to the judge's line. Pure function: no files, no network."""
    by_key = {(r["dataset"], r["id"], r["arm"]): r for r in runs}
    missing = [
        (d, i, a)
        for d, ids in drawn.items()
        for i in ids
        for a in ARMS
        if (d, i, a) not in by_key or (d, i, a) not in judged
    ]
    if missing and not allow_incomplete:
        raise ValueError(f"{len(missing)} drawn question/arm pairs have no run or no judgment, first: {missing[:3]}")
    result: dict = {
        "seed": SEED,
        "missing_counted_as_failures": len(missing),
        "isolation": isolation(runs),
        "datasets": {},
    }
    pooled_a: list[bool] = []
    pooled_b: list[bool] = []
    for name, ids in drawn.items():
        general = [i for i in ids if passed(name, "C", i, judged, by_key, expected)]
        rest = [i for i in ids if i not in general]
        a = [passed(name, "A", i, judged, by_key, expected) for i in rest]
        b = [passed(name, "B", i, judged, by_key, expected) for i in rest]
        causes: dict[str, dict[str, int]] = {"A": {}, "B": {}}
        for arm, outcomes in (("A", a), ("B", b)):
            for i, ok in zip(rest, outcomes, strict=True):
                if not ok:
                    calls = (by_key.get((name, i, arm)) or {}).get("tool_calls")
                    cause = (judged.get((name, i, arm)) or {}).get("cause") or ("a" if calls == [] else "unclassified")
                    causes[arm][cause] = causes[arm].get(cause, 0) + 1
        result["datasets"][name] = {
            "drawn": len(ids),
            "general_knowledge_c_passes": {**rate(len(general), len(ids)), "ids": sorted(general)},
            "compared": len(rest),
            "arm_a": rate(sum(a), len(rest)),
            "arm_b": rate(sum(b), len(rest)),
            "failure_causes": causes,
            "a_minus_b": paired_difference(a, b, SEED),
        }
        pooled_a += a
        pooled_b += b
    result["pooled_a_minus_b"] = paired_difference(pooled_a, pooled_b, SEED)
    return result


def _rate_text(r: dict) -> str:
    return f"{r['k']}/{r['n']} ({r['ci_low']:.2f} to {r['ci_high']:.2f})"


def _diff_text(p: dict) -> str:
    return f"{p['difference']:+.3f} ({p['ci_low']:+.3f} to {p['ci_high']:+.3f})"


def markdown(result: dict) -> str:
    lines = [
        "| dataset | drawn | general knowledge (C passes) | compared | A passes | B passes | A minus B | p (exact) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, d in result["datasets"].items():
        g, p = d["general_knowledge_c_passes"], d["a_minus_b"]
        lines.append(
            f"| {name} | {d['drawn']} | {g['k']}/{g['n']} | {d['compared']} | {_rate_text(d['arm_a'])} "
            f"| {_rate_text(d['arm_b'])} | {_diff_text(p)} | {p['p_exact']:.3f} |"
        )
    p = result["pooled_a_minus_b"]
    lines += ["", f"Pooled A minus B over {p['n']} compared questions: {_diff_text(p)}; {p['method']}."]
    iso = result["isolation"]
    if any(iso["runs_breaking_their_arm"].values()) or iso["runs_without_tool_log"]:
        lines.append(f"WARNING: arm isolation check: {iso}. Results are not trustworthy until this is clean.")
    if result["missing_counted_as_failures"]:
        n = result["missing_counted_as_failures"]
        lines.append(f"WARNING: {n} missing run or judgment pairs were counted as failures.")
    return "\n".join(lines)


def _questions() -> tuple[dict, dict]:
    import corpora

    drawn = json.loads(DRAWN.read_text("utf-8"))["datasets"]
    texts, expected = {}, {}
    for name in drawn:
        _, qs = corpora.DATASETS[name]()
        for q in qs:
            texts[(name, q.id)] = (q.text, q.key_fact)
            expected[(name, q.id)] = q.expected
    return texts, expected


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("judge-items", help="write the blind items and the private map")
    sc = sub.add_parser("score", help="score the runs with the judge's lines")
    sc.add_argument("--judgments", required=True)
    sc.add_argument("--runs", default=str(RUNS))
    sc.add_argument("--allow-incomplete", action="store_true")
    args = ap.parse_args()
    texts, expected = _questions()
    if args.command == "judge-items":
        items, mapping = build_items(load_runs(RUNS), texts)
        LIFT_DIR.mkdir(parents=True, exist_ok=True)
        ITEMS.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8")
        MAP.write_text(json.dumps(mapping, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {len(items)} items to {ITEMS} (give the judge only that file) and the map to {MAP}")
        return 0
    mapping = json.loads(MAP.read_text("utf-8"))
    judged = {}
    for line in Path(args.judgments).read_text("utf-8").splitlines():
        if line.strip():
            j = json.loads(line)
            m = mapping[j["id"]]
            judged[(m["dataset"], m["id"], m["arm"])] = j
    drawn = {k: v["ids"] for k, v in json.loads(DRAWN.read_text("utf-8"))["datasets"].items()}
    result = score(drawn, expected, load_runs(Path(args.runs)), judged, args.allow_incomplete)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(markdown(result))
    print(f"\nwrote {OUT.relative_to(HERE.parent)} (counts and ids only, no question text)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
