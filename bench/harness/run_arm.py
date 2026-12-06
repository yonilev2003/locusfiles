#!/usr/bin/env python3
"""Run one question through one arm with headless Claude Code, fresh session, and record the run.

Arms: N stock Read/Grep/Glob; NB stock plus Bash; F the reference filesystem MCP;
R mcp-local-rag (shell-less); L02 the published Locus 0.2.0; LN the release candidate;
Z no tools at all (a closed-book control: what the model answers from memory).
(Q, qmd, is added when it installs.)
Same system prompt, same model and effort for every arm; one server per session; the question text comes from a
questions file and the answer key is never read by this script.

    python bench/harness/run_arm.py --arm N --qid Q1 --questions bench/questions/c1.json \\
        --corpus /path/to/corpus --out runs/2026-12-07 [--model sonnet] [--effort medium] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recorder import summarize  # noqa: E402

SYSTEM = (
    "You are answering a question about a folder of project documents located at {corpus}. "
    "Find the answer in those documents with the tools you have; do not answer from general knowledge. "
    "Cite the file paths you relied on. If you cannot find something, say so plainly."
)
CLOSED_BOOK = (
    "You are answering a question about a folder of documents that you cannot open or search: you have no tools. "
    "Answer from your own knowledge only if you actually know the answer, and say plainly when you do not."
)
FS_SERVER = "@modelcontextprotocol/server-filesystem@2.4.2"
RAG_SERVER = "mcp-local-rag@0.23.4"
ARM_NAMES = ("N", "NB", "F", "R", "L02", "LN", "Z")


def arm_config(
    arm: str, corpus: Path, neutral: Path, locus_bin: str = "", locus_data: str = "", work: Path | None = None
) -> dict[str, Any]:
    """MCP servers, built-in tools, allowed tools and working directory of an arm."""
    if arm == "N":
        return {
            "mcp": {"mcpServers": {}},
            "tools": "Read,Grep,Glob",
            "allowed": ["Read", "Grep", "Glob"],
            "cwd": corpus,
        }
    if arm == "NB":
        return {
            "mcp": {"mcpServers": {}},
            "tools": "Read,Grep,Glob,Bash",
            "allowed": ["Read", "Grep", "Glob", "Bash"],
            "cwd": corpus,
        }
    if arm == "F":
        srv = {"fs": {"command": "npx", "args": ["-y", FS_SERVER, str(corpus)]}}
        return {"mcp": {"mcpServers": srv}, "tools": "", "allowed": ["mcp__fs"], "cwd": corpus}
    if arm == "R":
        base = (work or neutral) / "rag"
        env = {
            "BASE_DIR": str(corpus),
            "DB_PATH": str(base / "db"),
            "CACHE_DIR": str(base / "models"),
            "NODE_USE_ENV_PROXY": "1",
        }
        srv = {"rag": {"command": "npx", "args": ["-y", RAG_SERVER], "env": env}}
        allowed = [
            "mcp__rag__query_documents",
            "mcp__rag__read_chunk_neighbors",
            "mcp__rag__list_files",
            "mcp__rag__status",
        ]
        return {"mcp": {"mcpServers": srv}, "tools": "", "allowed": allowed, "cwd": neutral}
    if arm in ("L02", "LN"):
        if not (locus_bin and locus_data):
            raise SystemExit(
                f"arm {arm} needs --locus-bin and --locus-data (an index of the corpus built with that version)"
            )
        env = {"LOCUS_DATA_DIR": locus_data, "LOCUS_EMBEDDER": "local"}
        srv = {"locus": {"command": locus_bin, "args": ["serve"], "env": env}}
        return {"mcp": {"mcpServers": srv}, "tools": "", "allowed": ["mcp__locus"], "cwd": neutral}
    if arm == "Z":
        return {"mcp": {"mcpServers": {}}, "tools": "", "allowed": [], "cwd": neutral, "system": CLOSED_BOOK}
    raise SystemExit(f"unknown arm {arm!r}; known: {', '.join(ARM_NAMES)}")


def build_command(
    question: str, cfg_path: Path, cfg: dict[str, Any], corpus: Path, model: str, effort: str
) -> list[str]:
    cmd = [
        "claude",
        "-p",
        question,
        "--model",
        model,
        "--output-format",
        "stream-json",
        "--verbose",
        "--setting-sources",
        "",
        "--no-session-persistence",
        "--mcp-config",
        str(cfg_path),
        "--strict-mcp-config",
        "--tools",
        cfg["tools"],
        *(["--allowedTools", *cfg["allowed"]] if cfg["allowed"] else []),
        "--append-system-prompt",
        cfg.get("system", SYSTEM).format(corpus=corpus),
        "--max-budget-usd",
        "4",  # a safety rail per run; never reported
    ]
    if effort:
        cmd += ["--effort", effort]
    return cmd


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arm", required=True, choices=ARM_NAMES)
    ap.add_argument("--qid", required=True)
    ap.add_argument("--questions", required=True, type=Path, help="JSON object {qid: question text}")
    ap.add_argument("--corpus", required=True, type=Path, help="the corpus at its one fixed path")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--neutral", type=Path, default=Path("/tmp/bench-neutral"), help="empty cwd for shell-less arms")
    ap.add_argument("--locus-bin", default="")
    ap.add_argument("--locus-data", default="")
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--effort", default="medium", help="pinned for every arm; empty string = CLI default")
    ap.add_argument("--timeout", type=int, default=1500)
    ap.add_argument("--dry-run", action="store_true", help="print the command and stop")
    a = ap.parse_args(argv)

    question = json.loads(a.questions.read_text(encoding="utf-8"))[a.qid]
    a.neutral.mkdir(parents=True, exist_ok=True)
    cfg = arm_config(a.arm, a.corpus, a.neutral, a.locus_bin, a.locus_data)
    out_dir = a.out / a.arm
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = out_dir / "mcp.json"
    cfg_path.write_text(json.dumps(cfg["mcp"]), encoding="utf-8")
    cmd = build_command(question, cfg_path, cfg, a.corpus, a.model, a.effort)
    if a.dry_run:
        print(json.dumps(cmd, ensure_ascii=False))
        return 0
    env = dict(os.environ)
    env.pop("LOCUS_EMBEDDER", None)
    env["MCP_TIMEOUT"] = "180000"
    env["MCP_TOOL_TIMEOUT"] = "300000"
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=cfg["cwd"], env=env, capture_output=True, text=True, timeout=a.timeout)
    wall = round(time.time() - t0, 1)
    (out_dir / f"{a.qid}.jsonl").write_text(proc.stdout, encoding="utf-8")
    (out_dir / f"{a.qid}.stderr").write_text(proc.stderr[-4000:], encoding="utf-8")
    summary = {
        "arm": a.arm,
        "qid": a.qid,
        "model": a.model,
        "effort": a.effort or "default",
        "exit": proc.returncode,
        "wall_s": wall,
    }
    summary.update(summarize(proc.stdout, str(a.corpus)))
    (out_dir / f"{a.qid}.summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("answer", "tools")}, ensure_ascii=False))
    return 0 if summary["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
