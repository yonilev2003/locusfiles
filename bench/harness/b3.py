#!/usr/bin/env python3
"""Baseline run (task B3): a serial driver with an arm-health gate, and a report that never opens held-out rows.

The measuring code stays in the files `PREREG.md` hashes: `run_arm.py` runs one question through one arm,
`recorder.py` reads the stream, `scoresheet.py` builds the blind sheets. This file only chooses the order (the arms
of each question shuffled with seed 1207), runs one run at a time, checks that each arm had exactly the tools it is
supposed to have, repeats an infrastructure fault or a voided run once, and prints results without per-question rows
for core and held-out questions.

    python bench/harness/b3.py plan   --out RUNS      # writes RUNS/runlist.json and pins the versions it ran against
    python bench/harness/b3.py run    --out RUNS [--max-runs N] [--arms N,F] [--pause-file FILE] [--stop-file FILE]
    python bench/harness/b3.py status --out RUNS
    python bench/harness/b3.py report --out RUNS [--scores scores.csv]

A pause file stops the driver between runs for as long as it exists (use it around a full test run); a stop file ends
the driver after the current run. Tokens, hours and counts only, never money.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import random
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN_ARM = HERE / "run_arm.py"
SEED = 1207
NO_ANSWER = {"C1V2-D03", "C1V2-H03", "C2V2-D03", "C2V2-H03"}  # binary, reported apart from the answerable total
SHELL_ARMS = {"N", "NB", "F"}  # an answer with zero tool calls on these arms is flagged
LOCUS_ARMS = {"L02", "LN"}
PRESET = {  # corpus -> question file (relative to the repository root) and the arms of the baseline run
    "c1": {"questions": "bench/questions/c1-core.json", "arms": ["N", "F", "L02", "Z"]},
    "c2": {"questions": "bench/questions/c2-v2.json", "arms": ["N", "NB", "F", "R", "L02", "Z"]},
}
MCP_ARMS = {  # arm -> (server name, a tool that must be listed)
    "F": ("fs", "mcp__fs__read_text_file"),
    "R": ("rag", "mcp__rag__query_documents"),
    "L02": ("locus", "mcp__locus__locus_search"),
    "LN": ("locus", "mcp__locus__locus_search"),
}
BUILTIN_ARMS = {"N": {"Read", "Grep", "Glob"}, "NB": {"Read", "Grep", "Glob", "Bash"}}
EXTS = ("jsonl", "stderr", "summary.json")


def design() -> dict[str, dict[str, str]]:
    return json.loads((ROOT / "bench/questions/design-v2.json").read_text(encoding="utf-8"))


def split_of(qid: str, des: dict[str, dict[str, str]] | None = None) -> str:
    """core (the frozen ten), dev or heldout."""
    return (des if des is not None else design()).get(qid, {}).get("split", "core")


def first_init(transcript: str) -> dict[str, Any] | None:
    for line in transcript.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(ev, dict) and ev.get("type") == "system" and ev.get("subtype") == "init":
            return ev
    return None


def check_init(arm: str, init: dict[str, Any] | None) -> str:
    """Empty when the arm had exactly the tools it should have; otherwise the reason (an infrastructure fault)."""
    if init is None:
        return "no init event"
    tools = [str(t) for t in init.get("tools") or []]
    servers = {str(s.get("name")): s.get("status") for s in init.get("mcp_servers") or [] if isinstance(s, dict)}
    if arm in BUILTIN_ARMS:
        if set(tools) != BUILTIN_ARMS[arm] or servers:
            return f"tools {sorted(tools)} servers {servers}"
        return ""
    if arm == "Z":
        return "" if not tools and not servers else f"closed-book arm has tools {sorted(tools)} servers {servers}"
    if arm not in MCP_ARMS:
        return f"unknown arm {arm}"
    server, needed = MCP_ARMS[arm]
    prefix = f"mcp__{server}__"
    if servers.get(server) != "connected" or set(servers) != {server}:
        return f"servers {servers}"
    if not tools or any(not t.startswith(prefix) for t in tools):
        return f"tools outside {prefix}: {sorted(t for t in tools if not t.startswith(prefix))[:5]}"
    if arm == "F":
        return "" if len(tools) >= 3 else f"only {len(tools)} filesystem tools"
    return "" if needed in tools else f"{needed} not listed"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tool_version(cmd: list[str]) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return (out.stdout or out.stderr).strip().splitlines()[0] if (out.stdout or out.stderr).strip() else ""
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"unavailable: {exc}"


def locus_stats(locus_bin: str, data: Path) -> dict[str, str]:
    env = dict(os.environ, LOCUS_DATA_DIR=str(data), LOCUS_EMBEDDER="local")
    try:
        out = subprocess.run([locus_bin, "stats"], capture_output=True, text=True, timeout=300, env=env).stdout
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)}
    pairs = (ln.split(":", 1) for ln in out.splitlines() if ":" in ln)
    return {k.strip(): v.strip() for k, v in pairs if k.strip() in ("files", "chunks", "embedder")}


def make_plan(args: argparse.Namespace) -> dict[str, Any]:
    des = design()
    runs: list[dict[str, Any]] = []
    for corpus, spec in PRESET.items():
        questions = json.loads((ROOT / spec["questions"]).read_text(encoding="utf-8"))
        for qid in questions:
            arms = list(spec["arms"])
            random.Random(f"{SEED}:{qid}").shuffle(arms)
            for arm in arms:
                runs.append(
                    {"id": len(runs) + 1, "arm": arm, "corpus": corpus, "qid": qid, "questions": spec["questions"],
                     "split": split_of(qid, des)}
                )  # fmt: skip
    root = Path(args.corpora_root)
    data = Path(args.data_root)
    pins: dict[str, Any] = {
        "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "seed": SEED,
        "claude": tool_version(["claude", "--version"]),
        "node": tool_version(["node", "--version"]),
        "python": sys.version.split()[0],
        "locus_bin": args.locus_bin,
        "locus_version": tool_version([args.locus_bin, "--version"]),
        "corpora": {c: str(root / c) for c in PRESET},
        "indexes": {
            c: {"path": str(data / f"l02-{c}"), **locus_stats(args.locus_bin, data / f"l02-{c}")} for c in PRESET
        },
        "neutral": str(data / "neutral"),
        "neutral_r": str(data / "neutral-r"),
        "files": {
            p: sha256(ROOT / p)
            for p in ("bench/PREREG.md", "bench/PREREG-terms.md", "bench/questions/design-v2.json",
                      "bench/corpora/c1.sha256", "bench/corpora/c2.sha256", *(s["questions"] for s in PRESET.values()))
        },
    }  # fmt: skip
    pins["git_head"] = tool_version(["git", "-C", str(ROOT), "rev-parse", "HEAD"])
    return {"pins": pins, "runs": runs}


def load_plan(out: Path) -> dict[str, Any]:
    return json.loads((out / "runlist.json").read_text(encoding="utf-8"))


def summary_path(out: Path, arm: str, qid: str) -> Path:
    return out / arm / f"{qid}.summary.json"


def void_files(out: Path, arm: str, qid: str, attempt: int) -> None:
    for ext in EXTS:
        src = out / arm / f"{qid}.{ext}"
        if src.exists():
            dst = out / "void" / arm / f"{qid}.a{attempt}.{ext}"
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))


def note(out: Path, rec: dict[str, Any]) -> None:
    rec = {"t": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), **rec}
    with (out / "attempts.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def command(run: dict[str, Any], plan: dict[str, Any], out: Path) -> list[str]:
    pins = plan["pins"]
    arm = run["arm"]
    cmd = [
        sys.executable, str(RUN_ARM), "--arm", arm, "--qid", run["qid"], "--questions", str(ROOT / run["questions"]),
        "--corpus", pins["corpora"][run["corpus"]], "--out", str(out),
        "--neutral", pins["neutral_r"] if arm == "R" else pins["neutral"],
    ]  # fmt: skip
    if arm in LOCUS_ARMS:
        cmd += ["--locus-bin", pins["locus_bin"], "--locus-data", pins["indexes"][run["corpus"]]["path"]]
    return cmd


def execute(run: dict[str, Any], plan: dict[str, Any], out: Path) -> dict[str, Any]:
    """One attempt: run it, make sure a summary exists, and judge it. Returns the summary plus the judgement."""
    arm, qid = run["arm"], run["qid"]
    env = dict(os.environ, NODE_USE_ENV_PROXY="1")
    t0 = time.time()
    try:
        proc = subprocess.run(command(run, plan, out), env=env, capture_output=True, text=True, timeout=1800)
        code, err = proc.returncode, proc.stderr[-400:]
    except subprocess.TimeoutExpired:
        code, err = -9, "driver timeout"
    wall = round(time.time() - t0, 1)
    sp = summary_path(out, arm, qid)
    if not sp.exists():  # run_arm crashed or timed out before it wrote anything
        sp.parent.mkdir(parents=True, exist_ok=True)
        stub = {"arm": arm, "qid": qid, "exit": code, "wall_s": wall, "complete": False, "is_error": True,
                "terminal_reason": f"driver:no_summary ({err.strip()[:120]})", "tool_calls": 0, "tools": {},
                "tokens_processed": 0, "suspect_paths": [], "answer": None}  # fmt: skip
        sp.write_text(json.dumps(stub, indent=2, ensure_ascii=False), encoding="utf-8")
    summary = json.loads(sp.read_text(encoding="utf-8"))
    tpath = out / arm / f"{qid}.jsonl"
    transcript = tpath.read_text(encoding="utf-8") if tpath.exists() else ""
    why = check_init(arm, first_init(transcript)) if transcript else "no transcript"
    acted = bool(summary.get("tool_calls")) or bool((summary.get("answer") or "").strip())
    infra = why or ("" if summary.get("complete") or acted else "ended before the arm acted")
    return {"summary": summary, "infra": infra, "wall": wall}


def run_batch(args: argparse.Namespace) -> int:
    out = Path(args.out)
    plan = load_plan(out)
    wanted = set(args.arms.split(",")) if args.arms else None
    done = 0
    faults = 0
    for run in plan["runs"]:
        arm, qid = run["arm"], run["qid"]
        if (wanted and arm not in wanted) or summary_path(out, arm, qid).exists():
            continue
        if args.max_runs and done >= args.max_runs:
            break
        while args.pause_file and Path(args.pause_file).exists():
            time.sleep(20)
        if args.stop_file and Path(args.stop_file).exists():
            print("stop file present: stopping before the next run")
            break
        for attempt in (1, 2):
            res = execute(run, plan, out)
            s = res["summary"]
            suspect = bool(s.get("suspect_paths"))
            bad = res["infra"] or (suspect and attempt == 1)
            outcome = "infra" if res["infra"] else ("void_suspect" if bad else "ok")
            suspects = "; ".join(s.get("suspect_paths") or [])[:200]
            note(
                out,
                {
                    "id": run["id"],
                    "arm": arm,
                    "qid": qid,
                    "attempt": attempt,
                    "complete": s.get("complete"),
                    "tokens": s.get("tokens_processed"),
                    "wall_s": s.get("wall_s"),
                    "outcome": outcome,
                    "reason": res["infra"] or suspects,
                },
            )
            if bad and attempt == 1:
                void_files(out, arm, qid, attempt)
                continue
            zero = arm in SHELL_ARMS and bool(s.get("complete")) and not s.get("tool_calls")
            flags = {
                "id": run["id"],
                "attempt": attempt,
                "infra_fault": res["infra"],
                "suspect": suspect,
                "zero_tool_answer": zero,
            }
            (out / arm / f"{qid}.b3.json").write_text(json.dumps(flags), encoding="utf-8")
            break
        done += 1
        faults = faults + 1 if res["infra"] else 0
        print(f"{run['id']:>4} {arm:<3} {qid:<10} complete={s.get('complete')} tokens={s.get('tokens_processed')} "
              f"tool_calls={s.get('tool_calls')} wall={s.get('wall_s')}s attempt={attempt} infra={res['infra'] or '-'}",
              flush=True)  # fmt: skip
        if faults >= 2:
            print("two infrastructure faults in a row: stopping", file=sys.stderr)
            return 4
    print(f"ran {done} runs")
    return 0


def final_rows(out: Path, plan: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for run in plan["runs"]:
        sp = summary_path(out, run["arm"], run["qid"])
        if not sp.exists():
            continue
        s = json.loads(sp.read_text(encoding="utf-8"))
        bp = out / run["arm"] / f"{run['qid']}.b3.json"
        flags = json.loads(bp.read_text(encoding="utf-8")) if bp.exists() else {}
        rows.append({**run, **{k: s.get(k) for k in ("complete", "tool_calls", "tokens_processed", "wall_s",
                                                       "model_reported", "terminal_reason")}, **flags})  # fmt: skip
    return rows


def status(args: argparse.Namespace) -> int:
    out = Path(args.out)
    plan = load_plan(out)
    rows = final_rows(out, plan)
    total = {}
    for r in plan["runs"]:
        total[(r["corpus"], r["arm"])] = total.get((r["corpus"], r["arm"]), 0) + 1
    got = {}
    for r in rows:
        got[(r["corpus"], r["arm"])] = got.get((r["corpus"], r["arm"]), 0) + 1
    print(f"{len(rows)} of {len(plan['runs'])} runs have a result")
    for key in sorted(total):
        print(f"  {key[0]} {key[1]:<3} {got.get(key, 0)}/{total[key]}")
    log = out / "attempts.jsonl"
    attempts = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    print("attempts:", len(attempts), "infra:", sum(a["outcome"] == "infra" for a in attempts),
          "void_suspect:", sum(a["outcome"] == "void_suspect" for a in attempts))  # fmt: skip
    return 0


def med(vals: list[float]) -> str:
    return f"{statistics.median(vals):.0f}" if vals else "-"


def report(args: argparse.Namespace) -> int:
    """Costs per arm and corpus; with scores, points per split. Per-question rows only for dev questions."""
    out = Path(args.out)
    plan = load_plan(out)
    rows = final_rows(out, plan)
    print("== cost per arm and corpus (every question; tokens, tool calls, seconds: median / worst)")
    for corpus in PRESET:
        for arm in PRESET[corpus]["arms"]:
            sel = [r for r in rows if r["corpus"] == corpus and r["arm"] == arm]
            if not sel:
                continue
            ok = [r for r in sel if r.get("complete")]
            tok = [r["tokens_processed"] for r in ok if r.get("tokens_processed") is not None]
            calls = [r["tool_calls"] for r in ok if r.get("tool_calls") is not None]
            wall = [r["wall_s"] for r in ok if r.get("wall_s") is not None]
            zero = sum(bool(r.get("zero_tool_answer")) for r in sel)
            infra = sum(bool(r.get("infra_fault")) for r in sel)
            print(
                f"{corpus} {arm:<3} runs {len(sel):>2} complete {len(ok):>2}"
                f" | tokens {med(tok)} / {max(tok, default='-')}"
                f" | calls {med(calls)} / {max(calls, default='-')}"
                f" | wall {med(wall)} / {max(wall, default='-')}"
                f" | zero-tool answers {zero} | infra {infra}"
            )
    if not args.scores:
        return 0
    with Path(args.scores).open(encoding="utf-8", newline="") as fh:
        scored = list(csv.DictReader(fh))
    des = design()
    print("== points per corpus, split and arm (answerable; no-answer apart; unresolved = scorers disagreed)")
    groups: dict[tuple[str, str, str], dict[str, float]] = {}
    for r in scored:
        qid = r["qid"]
        corpus = "c1" if qid.startswith("C1") else "c2"
        g = groups.setdefault(
            (corpus, split_of(qid, des), r["arm"]), {"pts": 0.0, "n": 0, "na_ok": 0, "na_n": 0, "open": 0}
        )
        if r["final"] == "":
            g["open"] += 1
        elif qid in NO_ANSWER:
            g["na_n"] += 1
            g["na_ok"] += float(r["final"]) >= 1
        else:
            g["n"] += 1
            g["pts"] += float(r["final"])
    for key in sorted(groups):
        g = groups[key]
        print(
            f"{key[0]} {key[1]:<7} {key[2]:<3} points {g['pts']:g} of {g['n']}"
            f" | no-answer {int(g['na_ok'])}/{int(g['na_n'])} | unresolved {int(g['open'])}"
        )
    print("== per question, dev only")
    for r in sorted(scored, key=lambda r: (r["qid"], r["arm"])):
        if split_of(r["qid"], des) == "dev":
            print(f"{r['qid']:<10} {r['arm']:<3} final={r['final'] or 'DISAGREE'} flags={r.get('flags', '')}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "run", "status", "report"):
        p = sub.add_parser(name)
        p.add_argument("--out", required=True, type=Path)
        if name == "plan":
            p.add_argument("--corpora-root", default="/home/user/bench-corpora")
            p.add_argument("--data-root", default="/home/user/bench-data")
            p.add_argument("--locus-bin", default="/home/user/venvs/l02/bin/locus")
        if name == "run":
            p.add_argument("--max-runs", type=int, default=0)
            p.add_argument("--arms", default="")
            p.add_argument("--pause-file", default="")
            p.add_argument("--stop-file", default="")
        if name == "report":
            p.add_argument("--scores", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        a.out.mkdir(parents=True, exist_ok=True)
        target = a.out / "runlist.json"
        if target.exists():
            print(f"{target} exists: a run list is never overwritten", file=sys.stderr)
            return 3
        plan = make_plan(a)
        target.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        for p in (plan["pins"]["neutral"], plan["pins"]["neutral_r"]):
            Path(p).mkdir(parents=True, exist_ok=True)
        print(
            f"{len(plan['runs'])} runs planned; locus {plan['pins']['locus_version']}; claude {plan['pins']['claude']}"
        )
        return 0
    return {"run": run_batch, "status": status, "report": report}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
