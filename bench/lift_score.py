#!/usr/bin/env python3
"""Lift kit, part 2: blind judging items and scoring (definitions: bench/README.md; part 1: bench/lift_kit.py).

    python bench/lift_score.py judge-items            # runs.jsonl -> judge-items.jsonl (no arm labels) + judge-map.json
    python bench/lift_score.py score --judgments judged.jsonl

The judge gets only judge-items.jsonl (question, key facts, answer, raw transcript; order shuffled by a fixed seed) and
returns one line per item: {"id": "j007", "pass": true, "reason": "...", "cause": "a"|"b"|"c" (optional)}. "pass" means
correct by the key facts AND supported by the passage the assistant was given (items with the no-tools note: correct
alone). That a cited path has the file name of an expected file is computed here.
Reported: pass rates of the three arms (Wilson 95%); Locus lift (locus minus bare, paired, with its interval) on all
questions and on those the bare assistant failed; Locus minus plain file access on those; failure causes as the judge
gave them (a: did not search, b: search missed, c: found but wrong). Every row is always reported, also when its
interval contains zero.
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
        if r["arm"] == "bare":  # no passages exist for a no-tools answer; this says nothing about locus versus files
            entry["note"] = "No tools or files were available here: pass means correct by the key facts alone."
        items.append(entry)
        mapping[item] = {"dataset": r["dataset"], "id": r["id"], "arm": r["arm"]}
    return items, mapping


def cites_expected(sources: list[str], expected: str) -> bool:
    name = expected.replace("\\", "/").rsplit("/", 1)[-1]
    return any(s.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] == name for s in sources)


def _pick(ok: dict, arm: str, group: list[str]) -> list[bool]:
    return [ok[arm][i] for i in group]


def isolation(runs: list[dict]) -> dict:
    """Runs whose own tool-call log breaks the arm's definition: `bare` called any tool, `locus` called a tool that is
    not Locus's, `files` called an MCP tool. Runs with no tool log (not stream-json output) cannot be checked and are
    counted."""
    bad, unchecked = {"locus": 0, "files": 0, "bare": 0}, 0
    for r in runs:
        calls = r.get("tool_calls")
        if calls is None:
            unchecked += 1
        elif r["arm"] == "bare" and calls:
            bad["bare"] += 1
        elif r["arm"] == "locus" and any(not c.startswith("mcp__locus__") for c in calls):
            bad["locus"] += 1
        elif r["arm"] == "files" and any(c.startswith("mcp__") for c in calls):
            bad["files"] += 1
    return {"runs_breaking_their_arm": bad, "runs_without_tool_log": unchecked}


def rate(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": k / n if n else 0.0, "ci_low": lo, "ci_high": hi}


def passed(name: str, arm: str, qid: str, judged: dict, by_key: dict, expected: dict) -> bool:
    """The judge said pass AND (for `locus` and `files`) a cited file is an expected file. `bare` has none to cite."""
    j, r = judged.get((name, qid, arm)), by_key.get((name, qid, arm))
    if j is None or r is None:
        return False
    return bool(j.get("pass")) and (arm == "bare" or cites_expected(r["sources"], expected[(name, qid)]))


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
    pooled: dict[str, tuple[list[bool], list[bool]]] = {k: ([], []) for k in ("all", "hard", "files")}
    for name, ids in drawn.items():
        ok = {arm: {i: passed(name, arm, i, judged, by_key, expected) for i in ids} for arm in ARMS}
        bare_pass = [i for i in ids if ok["bare"][i]]
        hard = [i for i in ids if not ok["bare"][i]]  # the questions the bare assistant failed
        causes: dict[str, dict[str, int]] = {"locus": {}, "files": {}}
        for arm in causes:
            for i in hard:
                if not ok[arm][i]:
                    calls = (by_key.get((name, i, arm)) or {}).get("tool_calls")
                    cause = (judged.get((name, i, arm)) or {}).get("cause") or ("a" if calls == [] else "unclassified")
                    causes[arm][cause] = causes[arm].get(cause, 0) + 1
        result["datasets"][name] = {
            "drawn": len(ids),
            "arms": {arm: rate(sum(ok[arm].values()), len(ids)) for arm in ARMS},
            "bare_passes": {**rate(len(bare_pass), len(ids)), "ids": sorted(bare_pass)},
            "bare_failures": len(hard),
            "locus_minus_bare_all_questions": paired_difference(_pick(ok, "locus", ids), _pick(ok, "bare", ids), SEED),
            "locus_minus_bare_where_bare_failed": paired_difference(
                _pick(ok, "locus", hard), _pick(ok, "bare", hard), SEED
            ),
            "locus_minus_files_where_bare_failed": paired_difference(
                _pick(ok, "locus", hard), _pick(ok, "files", hard), SEED
            ),
            "failure_causes_where_bare_failed": causes,
        }
        for key, (x, y, group) in {
            "all": ("locus", "bare", ids),
            "hard": ("locus", "bare", hard),
            "files": ("locus", "files", hard),
        }.items():
            pooled[key][0].extend(_pick(ok, x, group))
            pooled[key][1].extend(_pick(ok, y, group))
    result["pooled"] = {
        "locus_minus_bare_all_questions": paired_difference(*pooled["all"], SEED),
        "locus_minus_bare_where_bare_failed": paired_difference(*pooled["hard"], SEED),
        "locus_minus_files_where_bare_failed": paired_difference(*pooled["files"], SEED),
    }
    return result


def _rate_text(r: dict) -> str:
    return f"{r['k']}/{r['n']} ({r['ci_low']:.2f} to {r['ci_high']:.2f})"


def _diff_text(p: dict) -> str:
    return f"{p['difference']:+.3f} ({p['ci_low']:+.3f} to {p['ci_high']:+.3f})"


def markdown(result: dict) -> str:
    """Three rows are always shown: Locus lift on every question, Locus lift on the questions the bare assistant failed,
    and Locus against plain file access on those. None is left out, whatever it shows."""
    lines = [
        "| dataset | questions | bare passes | files passes | locus passes |",
        "|---|---|---|---|---|",
    ]
    for name, d in result["datasets"].items():
        a = d["arms"]
        lines.append(
            f"| {name} | {d['drawn']} | {_rate_text(a['bare'])} | {_rate_text(a['files'])} | {_rate_text(a['locus'])} |"
        )
    lines += [
        "",
        "| dataset | bare failed | Locus lift (all) | Locus lift (bare failed) | Locus minus files (bare failed) |",
        "|---|---|---|---|---|",
    ]
    for name, d in result["datasets"].items():
        keys = (
            "locus_minus_bare_all_questions",
            "locus_minus_bare_where_bare_failed",
            "locus_minus_files_where_bare_failed",
        )
        cells = [f"{_diff_text(d[k])}, p={d[k]['p_exact']:.3f}" for k in keys]
        lines.append(f"| {name} | {d['bare_failures']} of {d['drawn']} | " + " | ".join(cells) + " |")
    for label, key in (
        ("all questions", "locus_minus_bare_all_questions"),
        ("where bare failed", "locus_minus_bare_where_bare_failed"),
        ("Locus minus files, where bare failed", "locus_minus_files_where_bare_failed"),
    ):
        p = result["pooled"][key]
        lines.append(f"Pooled, {label} (n={p['n']}): {_diff_text(p)}; {p['method']}.")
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
