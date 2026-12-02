#!/usr/bin/env python3
"""Lift kit, part 1: draw the questions, build the prompts, run an assistant command once per question and arm.
Part 2 (blind judging items and scoring) is bench/lift_score.py. The definitions are in bench/README.md.

    python bench/lift_kit.py draw                     # writes bench/lift-drawn.json (ids and seed only)
    python bench/lift_kit.py run --arm locus --cmd 'my-assistant --mcp-config locus.json -p {prompt}'
    python bench/lift_kit.py run --arm files --cmd 'my-assistant --add-dir {root} -p {prompt}'
    python bench/lift_kit.py run --arm bare --cmd 'my-assistant --no-tools -p {prompt}'

Same assistant and model in all arms, a new process (a new conversation) per question. locus: Locus connected, no
instruction to use it. files: ordinary read access to the same folder. bare: no tools.
`--cmd` is split into arguments without a shell. `{prompt}` becomes one argument whatever the question contains;
`{root}` is the folder holding the dataset's documents (what Locus indexes for `locus`, what `files` may read).
The assistant's flags (connect Locus, folder access, no tools) are the maintainer's to set; only a stub has run against
this kit. Raw outputs go to bench/data/lift/runs.jsonl (git-ignored: they hold the datasets' question text).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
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
DRAWN_DATASETS = ("financebench", "parashoot")  # the committed draw; new datasets need their own draw
ARMS = ("locus", "files", "bare")  # Locus connected / ordinary read access / no tools
DRAWN = HERE / "lift-drawn.json"
RUNS = HERE / "data" / "lift" / "runs.jsonl"
SOURCES_FORMAT = (
    "Finish with one line that starts with SOURCES: followed by the relative path of every file your answer "
    "relies on, separated by semicolons."
)


def draw_ids(ids: list[str], seed: int = SEED, n: int = PER_DATASET) -> list[str]:
    """The n ids with the smallest sha256(f"{seed}:{id}"). Independent of the input order and of Python's random
    module, so the same seed gives the same questions on any machine."""
    return sorted(ids, key=lambda i: hashlib.sha256(f"{seed}:{i}".encode()).hexdigest())[:n]


def build_prompt(arm: str, question: str) -> str:
    """Same question and format for every arm; `locus` and `files` are identical, `bare` is told it has no tools."""
    if arm in ("locus", "files"):
        return f"{question}\n\nAnswer from the user's own files. {SOURCES_FORMAT}"
    if arm == "bare":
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


def extract_stream(stdout: str) -> tuple[str, list[str] | None]:
    """(answer, names of the tools called) from `--output-format stream-json` lines; (stdout, None) for anything else.
    The answer is the final "result" message, else the last assistant text. Lines that are not JSON are ignored."""
    answer, last_text, tools, seen = None, "", [], False
    for line in stdout.splitlines():
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if not isinstance(msg, dict):
            continue
        seen = seen or msg.get("type") in ("system", "assistant", "user", "result")
        if msg.get("type") == "result" and isinstance(msg.get("result"), str):
            answer = msg["result"]
        content = (msg.get("message") or {}).get("content") if msg.get("type") == "assistant" else None
        for block in content if isinstance(content, list) else []:
            if block.get("type") == "tool_use":
                tools.append(str(block.get("name")))
            elif block.get("type") == "text":
                last_text = block.get("text", "")
    if not seen:
        return stdout.strip(), None
    return (answer if answer is not None else last_text).strip(), tools


def run_one(template: str, prompt: str, root: str, timeout: int, env: dict | None = None, mcp: str = "") -> dict:
    if "{prompt}" not in template:
        raise SystemExit("--cmd must contain {prompt}")
    values = {"{prompt}": prompt, "{root}": root, "{mcp}": mcp}
    # One pass over each argument, so text inside a question that looks like a placeholder is never substituted.
    pattern = r"\{prompt\}|\{root\}|\{mcp\}"
    argv = [re.sub(pattern, lambda m: values[m.group(0)], part) for part in shlex.split(template)]
    start = time.monotonic()
    cwd = root if root and Path(root).is_dir() else None  # the assistant works inside the dataset's folder
    try:
        proc = subprocess.run(
            argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, cwd=cwd,
            env={**os.environ, **(env or {})},
        )  # fmt: skip
        code, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        code, out, err = -1, partial, "timeout"
    answer, tools = extract_stream(out)
    return {
        "returncode": code,
        "seconds": round(time.monotonic() - start, 1),
        "stdout": out,
        "stderr": err[-4000:],
        "answer": answer,
        "sources": parse_sources(answer),
        "tool_calls": tools,
    }


def load_runs(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()] if path.exists() else []


def run_arm(
    name: str,
    qs: list,
    arm: str,
    template: str,
    root: str,
    out: Path,
    timeout: int,
    env: dict | None = None,
    mcp: str = "",
) -> int:
    """Run every drawn question of one dataset in one arm; skip those already in `out` (a run can be resumed)."""
    done = {(r["dataset"], r["id"], r["arm"]) for r in load_runs(out)}
    out.parent.mkdir(parents=True, exist_ok=True)
    ran = 0
    for q in qs:
        if (name, q.id, arm) in done:
            continue
        result = run_one(template, build_prompt(arm, q.text), root, timeout, env, mcp)
        rec = {"dataset": name, "id": q.id, "arm": arm, **result}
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
    for name in DRAWN_DATASETS:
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


LIFT_DIR = HERE / "data" / "lift"


def mcp_path(name: str) -> str:
    return str(LIFT_DIR / f"mcp-{name}.json")


def cmd_mcp_config(args: argparse.Namespace) -> int:
    """Write one MCP configuration per dataset that starts Locus on the index `b1.py --embedder E` built."""
    LIFT_DIR.mkdir(parents=True, exist_ok=True)
    for name in json.loads(DRAWN.read_text("utf-8"))["datasets"]:
        data_dir = HERE / "data" / "index" / f"{name}-{args.embedder}"
        env = {"LOCUS_DATA_DIR": str(data_dir), "LOCUS_COLLECTION": "bench_b1", "LOCUS_EMBEDDER": args.embedder}
        config = {"mcpServers": {"locus": {"command": args.python, "args": ["-m", "locus.mcp_server"], "env": env}}}
        Path(mcp_path(name)).write_text(json.dumps(config, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {mcp_path(name)} (index: {data_dir}{'' if data_dir.is_dir() else ' - NOT BUILT YET'})")
    return 0


def parse_env(items: list[str] | None) -> dict:
    pairs = [i.split("=", 1) for i in items or []]
    if any(len(p) != 2 for p in pairs):
        raise SystemExit("--env needs KEY=VALUE")
    return dict(pairs)


def cmd_run(args: argparse.Namespace) -> int:
    drawn = json.loads(DRAWN.read_text("utf-8"))
    env = parse_env(args.env)
    for name in drawn["datasets"] if args.dataset == "all" else [args.dataset]:
        root, qs = drawn_questions(name, drawn)
        if args.command == "check":  # one question, nothing saved: is the arm wired as intended?
            rec = run_one(args.cmd, build_prompt(args.arm, qs[0].text), root, args.timeout, env, mcp_path(name))
            head = f"[{name} arm {args.arm}] exit {rec['returncode']}, {rec['seconds']} s"
            print(f"{head}, tools called: {rec['tool_calls']}")
            print(f"  answer (first 300 characters): {rec['answer'][:300]!r}")
            print(f"  sources parsed: {rec['sources']}")
            print(f"  stderr tail: {rec['stderr'][-300:]!r}")
            continue
        n = run_arm(name, qs, args.arm, args.cmd, root, Path(args.out), args.timeout, env, mcp_path(name))
        print(f"{name} arm {args.arm}: ran {n} of {len(qs)} questions (the rest were already in {args.out})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("draw", help="draw the questions with the recorded seed")
    mc = sub.add_parser("mcp-config", help="write the MCP configuration that starts Locus on a built index")
    mc.add_argument("--embedder", default="local", choices=["local", "hash"])
    mc.add_argument("--python", default=sys.executable, help="interpreter that has Locus installed")
    for name, text in (("run", "run one arm"), ("check", "run the first drawn question of one arm, save nothing")):
        run = sub.add_parser(name, help=text)
        run.add_argument("--arm", required=True, choices=ARMS)
        run.add_argument("--cmd", required=True, help="assistant command with {prompt}; also {root} and {mcp}")
        run.add_argument("--env", action="append", help="KEY=VALUE for the assistant process (repeatable)")
        run.add_argument("--dataset", default="all")
        run.add_argument("--timeout", type=int, default=600)
        run.add_argument("--out", default=str(RUNS))
    args = ap.parse_args()
    if args.command == "draw":
        return cmd_draw()
    return cmd_mcp_config(args) if args.command == "mcp-config" else cmd_run(args)


if __name__ == "__main__":
    raise SystemExit(main())
