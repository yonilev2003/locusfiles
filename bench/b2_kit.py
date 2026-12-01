#!/usr/bin/env python3
"""B2 kit, part 1: draw the questions, build the prompts, run an assistant command once per question and arm.
Part 2 (blind judging items and scoring) is bench/b2_score.py. The definitions are in bench/README.md.

    python bench/b2_kit.py draw                     # writes bench/b2-drawn.json (ids and seed only, no question text)
    python bench/b2_kit.py run --arm A --cmd 'my-assistant --mcp-config locus.json -p {prompt}'
    python bench/b2_kit.py run --arm B --cmd 'my-assistant --add-dir {root} -p {prompt}'
    python bench/b2_kit.py run --arm C --cmd 'my-assistant --no-tools -p {prompt}'

Same assistant and model in all arms, a new process (a new conversation) per question. A: Locus connected, no
instruction to use it. B: ordinary read access to the same folder. C: no tools.
`--cmd` is split into arguments without a shell. `{prompt}` becomes one argument whatever the question contains;
`{root}` is the folder holding the dataset's documents (what Locus indexes in arm A, what arm B may read).
The assistant's flags (connect Locus, folder access, no tools) are the maintainer's to set; only a stub has run against
this kit. Raw outputs go to bench/data/b2/runs.jsonl (git-ignored: they hold the datasets' question text).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SEED = 20261201  # fixed and recorded: the date the kit was written
PER_DATASET = 30
ARMS = ("A", "B", "C")
DRAWN = HERE / "b2-drawn.json"
RUNS = HERE / "data" / "b2" / "runs.jsonl"
SOURCES_FORMAT = (
    "Finish with one line that starts with SOURCES: followed by the relative path of every file your answer "
    "relies on, separated by semicolons."
)


def draw_ids(ids: list[str], seed: int = SEED, n: int = PER_DATASET) -> list[str]:
    """The n ids with the smallest sha256(f"{seed}:{id}"). Independent of the input order and of Python's random
    module, so the same seed gives the same questions on any machine."""
    return sorted(ids, key=lambda i: hashlib.sha256(f"{seed}:{i}".encode()).hexdigest())[:n]


def build_prompt(arm: str, question: str) -> str:
    """The same question text and answer format in every arm. A and B are identical; C is told it has nothing."""
    if arm in ("A", "B"):
        return f"{question}\n\nAnswer from the user's own files. {SOURCES_FORMAT}"
    if arm == "C":
        return (
            f"{question}\n\nAnswer from your own knowledge only: you have no tools and no files. "
            "End with the line SOURCES: none"
        )
    raise ValueError(f"arm must be one of {ARMS}")


def parse_sources(answer: str) -> list[str]:
    """The paths on the last line that starts with SOURCES: (case-insensitive); empty for none or no such line."""
    for line in reversed(answer.strip().splitlines()):
        if line.strip().upper().startswith("SOURCES:"):
            parts = [p.strip().strip("`'\"") for p in line.split(":", 1)[1].split(";")]
            return [p for p in parts if p and p.lower() != "none"]
    return []


def run_one(template: str, prompt: str, root: str, timeout: int) -> dict:
    if "{prompt}" not in template:
        raise SystemExit("--cmd must contain {prompt}")
    values = {"{prompt}": prompt, "{root}": root}
    # One pass over each argument, so text inside a question that looks like a placeholder is never substituted.
    argv = [re.sub(r"\{prompt\}|\{root\}", lambda m: values[m.group(0)], part) for part in shlex.split(template)]
    start = time.monotonic()
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        code, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        code, out, err = -1, partial, "timeout"
    return {
        "returncode": code,
        "seconds": round(time.monotonic() - start, 1),
        "stdout": out,
        "stderr": err[-4000:],
        "answer": out.strip(),
        "sources": parse_sources(out),
    }


def load_runs(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()] if path.exists() else []


def run_arm(name: str, qs: list, arm: str, template: str, root: str, out: Path, timeout: int) -> int:
    """Run every drawn question of one dataset in one arm; skip those already in `out` (a run can be resumed)."""
    done = {(r["dataset"], r["id"], r["arm"]) for r in load_runs(out)}
    out.parent.mkdir(parents=True, exist_ok=True)
    ran = 0
    for q in qs:
        if (name, q.id, arm) in done:
            continue
        rec = {"dataset": name, "id": q.id, "arm": arm, **run_one(template, build_prompt(arm, q.text), root, timeout)}
        with out.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        ran += 1
    return ran


def drawn_questions(name: str, drawn: dict) -> tuple[str, list]:
    import corpora
    import fetch

    if not fetch.fetch(name, pin=False):
        raise SystemExit(f"{name}: data does not match bench/public/pinned.json")
    root, qs = corpora.DATASETS[name]()
    by_id = {q.id: q for q in qs}
    return str(root.resolve()), [by_id[i] for i in drawn["datasets"][name]["ids"]]


def dump_drawn(payload: dict) -> str:
    """Indented JSON with each id list on one line."""
    text = json.dumps(payload, indent=1, ensure_ascii=False)
    pat = r'("ids": )(\[[^\]]*\])'
    return re.sub(pat, lambda m: m.group(1) + json.dumps(json.loads(m.group(2)), separators=(", ", ": ")), text) + "\n"


def cmd_draw() -> int:
    import corpora
    import fetch

    pinned = json.loads((HERE / "public" / "pinned.json").read_text("utf-8"))
    datasets = {}
    for name in corpora.DATASETS:
        if not fetch.fetch(name, pin=False):
            raise SystemExit(f"{name}: data does not match bench/public/pinned.json")
        _, qs = corpora.DATASETS[name]()
        datasets[name] = {
            "data_sha256": pinned[name]["sha256"],
            "questions_in_dataset": len(qs),
            "ids": draw_ids([q.id for q in qs]),
        }
    payload = {
        "seed": SEED,
        "method": f"the {PER_DATASET} ids with the smallest sha256('<seed>:<id>'); ids only, text is re-derived",
        "datasets": datasets,
    }
    DRAWN.write_text(dump_drawn(payload), encoding="utf-8")
    counts = ", ".join(f"{k} {len(v['ids'])}" for k, v in datasets.items())
    print(f"wrote {DRAWN.name}: {counts}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    drawn = json.loads(DRAWN.read_text("utf-8"))
    for name in drawn["datasets"] if args.dataset == "all" else [args.dataset]:
        root, qs = drawn_questions(name, drawn)
        n = run_arm(name, qs, args.arm, args.cmd, root, Path(args.out), args.timeout)
        print(f"{name} arm {args.arm}: ran {n} of {len(qs)} questions (the rest were already in {args.out})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("draw", help="draw the questions with the recorded seed")
    run = sub.add_parser("run", help="run one arm")
    run.add_argument("--arm", required=True, choices=ARMS)
    run.add_argument("--cmd", required=True, help="assistant command with {prompt} (and optionally {root})")
    run.add_argument("--dataset", default="all")
    run.add_argument("--timeout", type=int, default=600)
    run.add_argument("--out", default=str(RUNS))
    args = ap.parse_args()
    return cmd_draw() if args.command == "draw" else cmd_run(args)


if __name__ == "__main__":
    raise SystemExit(main())
