#!/usr/bin/env python3
"""B4: index and search with no outbound connection (definition: bench/README.md).

    python bench/b4_no_egress.py                  # prints a report and writes bench/results/b4-no-egress.json

Runs the engine's own command line (index, query, query --json, sources, read, stats) on a small generated folder, with
the deterministic test embedder, under two checks:
  1. python-guard: bench/egress_guard records and refuses every non-local connection or lookup made by Python code
     in the commands (a connection to the configured proxy counts as non-local).
  2. network namespace (Linux, `unshare -n`): the commands run with no network at all, so anything, including native
     code, that needs the network fails. Skipped, with the reason, where it is not allowed.
A pass needs every command to succeed and the guard log to be empty. The check must be able to fail, so it also runs
canaries (a connection to a documentation address, a lookup, the proxy) that the guard has to catch, and it records what
the real local embedder does when its model is missing (it asks huggingface.co unless HF_HUB_OFFLINE is set).
The local embedder with its model present could not be run here: the model host is blocked. See the report's
"not checked" lines.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GUARD = HERE / "egress_guard"
OUT = HERE / "results" / "b4-no-egress.json"
CLI = [sys.executable, "-c", "import sys; from locus.cli import main; sys.exit(main())"]

LOOPBACK = (
    "import socket\ntry:\n    socket.create_connection(('127.0.0.1', 9), 1)\nexcept ConnectionRefusedError:\n    pass"
)
EN = ["The quarterly budget review is on Tuesday.", "Revenue grew twelve percent over the previous year."]
OTHER = ["Квартальный бюджет утверждён на заседании правления.", "Выручка выросла по сравнению с прошлым годом."]


def make_corpus(root: Path) -> Path:
    root.mkdir(parents=True)
    for i in range(12):
        lines = [f"Generated test document {i}."] + (EN if i % 2 == 0 else OTHER) + [f"Item number {i}."]
        (root / f"doc{i:02d}.{'md' if i % 3 else 'txt'}").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return root


def netns_available() -> str | None:
    """None when `unshare -n` works, else the reason it does not."""
    if not sys.platform.startswith("linux") or shutil.which("unshare") is None:
        return "not Linux or no `unshare` command"
    done = subprocess.run(["unshare", "-n", "true"], capture_output=True, text=True)
    return None if done.returncode == 0 else (done.stderr.strip() or "unshare -n refused")


def run(cmd: list[str], env: dict, netns: bool, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["unshare", "-n", *cmd] if netns else cmd, env=env, capture_output=True, text=True, timeout=timeout
    )


def attempts(log: Path) -> list[dict]:
    return [json.loads(x) for x in log.read_text("utf-8").splitlines() if x.strip()] if log.exists() else []


def base_env(work: Path, log: Path, embedder: str = "hash") -> dict:
    env = dict(os.environ)
    env.update(LOCUS_DATA_DIR=str(work / f"data-{embedder}"), LOCUS_EMBEDDER=embedder, LOCUS_EGRESS_LOG=str(log))
    env["PYTHONPATH"] = os.pathsep.join([str(GUARD), env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    if embedder == "hash":
        env["LOCUS_ALLOW_TEST_EMBEDDER"] = "1"
    env.pop("HF_HUB_OFFLINE", None)
    return env


def commands(corpus: Path) -> list[tuple[str, list[str]]]:
    first = str(sorted(corpus.iterdir())[0])
    return [
        ("index", [*CLI, "index", str(corpus), "-y"]),
        ("query", [*CLI, "query", "quarterly budget review", "-k", "3"]),
        ("query --json", [*CLI, "query", "квартальный бюджет", "--json", "-k", "3"]),
        ("sources", [*CLI, "sources"]),
        ("read", [*CLI, "read", first]),
        ("stats", [*CLI, "stats"]),
    ]


def model_on_disk() -> bool:
    """True when the default on-device model loads with HF_HUB_OFFLINE=1, that is, without any network."""
    code = (
        "from locus.config import DEFAULT_LOCAL_MODEL as m\n"
        "from locus.ingest.embedder import LocalEmbedder\n"
        "LocalEmbedder(m)"
    )
    env = {**os.environ, "HF_HUB_OFFLINE": "1"}
    return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, timeout=300).returncode == 0


def check_mode(name: str, netns: bool, work: Path, embedder: str = "hash", hf_offline: bool = False) -> dict:
    log = work / f"{name}.log"
    env = base_env(work / name, log, embedder)
    if hf_offline:
        env["HF_HUB_OFFLINE"] = "1"
    (work / name).mkdir()
    corpus = make_corpus(work / name / "corpus")
    steps = {}
    for label, cmd in commands(corpus):
        done = run(cmd, env, netns)
        steps[label] = {"exit_code": done.returncode, "stderr_tail": done.stderr.strip().splitlines()[-1:] or []}
    found = attempts(log)
    ok = all(s["exit_code"] == 0 for s in steps.values()) and not found
    return {"passed": ok, "steps": steps, "connection_attempts": found}


def canaries(work: Path) -> dict:
    """The guard has to catch these; otherwise a clean result above would mean nothing."""
    log = work / "canary.log"
    env = base_env(work, log)
    tests = {
        "connect to 192.0.2.1:9 (documentation address)": "import socket; socket.create_connection(('192.0.2.1', 9))",
        "lookup of canary.invalid": "import socket; socket.getaddrinfo('canary.invalid', 80)",
        "connect to 127.0.0.1:9 (loopback, must NOT be caught)": LOOPBACK,
    }
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if proxy:
        tests["connect to the configured proxy (loopback, must be caught)"] = (
            "import socket, os, urllib.parse as u\n"
            "p = u.urlsplit(os.environ.get('HTTPS_PROXY') or os.environ['https_proxy'])\n"
            "socket.create_connection((p.hostname, p.port), 2)"
        )
    result, previous = {}, 0
    for label, code in tests.items():
        run([sys.executable, "-c", code], env, netns=False, timeout=30)
        now = len(attempts(log))
        result[label] = {"recorded": now - previous}
        previous = now
    expect = [v["recorded"] >= 1 for k, v in result.items() if "must NOT" not in k]
    loop_ok = [v["recorded"] == 0 for k, v in result.items() if "must NOT" in k]
    return {"caught_as_expected": all(expect) and all(loop_ok), "tests": result}


def local_model_probe(work: Path) -> dict:
    """What the real local embedder does when its model is not on this machine, with and without HF_HUB_OFFLINE."""
    out = {}
    for label, offline in (("model missing, HF_HUB_OFFLINE unset", False), ("model missing, HF_HUB_OFFLINE=1", True)):
        log = work / f"local-{int(offline)}.log"
        env = base_env(work / f"probe{int(offline)}", log, embedder="local")
        env["FASTEMBED_CACHE_PATH"] = str(work / f"empty-cache-{int(offline)}")
        if offline:
            env["HF_HUB_OFFLINE"] = "1"
        done = run([*CLI, "query", "anything"], env, netns=False, timeout=240)
        targets = sorted({a["target"] for a in attempts(log)})
        out[label] = {"exit_code": done.returncode, "attempted_targets": targets}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--embedder", default="hash", choices=["hash", "local"], help="local needs the model on disk")
    ap.add_argument("--out", default=None, help="where the JSON report is written")
    args = ap.parse_args()
    real = args.embedder == "local"
    out_path = Path(args.out or OUT.with_name("b4-no-egress-local.json" if real else OUT.name))
    if real and not model_on_disk():
        print(
            "the on-device model is not on disk: load it once with network access, then run this again", file=sys.stderr
        )
        return 3
    reason = netns_available()
    with tempfile.TemporaryDirectory(prefix="locus-b4-") as tmp:
        work = Path(tmp)
        report = {
            "embedder": "local:intfloat/multilingual-e5-small (the on-device model, already on disk)"
            if real
            else "hash-256 (deterministic TEST embedder; the real model is not available here)"
        }
        report["canaries"] = canaries(work)
        report["python_guard"] = check_mode("pyguard", False, work, args.embedder)
        if real:  # the model is on disk: does it still ask the network, with and without the offline switch?
            report["python_guard_hf_offline"] = check_mode("pyguard-offline", False, work, args.embedder, True)
        report["network_namespace"] = (
            check_mode("netns", True, work, args.embedder) if reason is None else {"skipped": reason}
        )
        if not real:
            report["local_embedder_without_its_model"] = local_model_probe(work)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    modes = ["python_guard", "python_guard_hf_offline", "network_namespace"]
    for key in [k for k in modes if k in report]:
        part = report[key]
        verdict = "SKIPPED: " + part["skipped"] if "skipped" in part else ("PASS" if part["passed"] else "FAIL")
        print(f"{key}: {verdict}")
    print(f"canaries caught as expected: {report['canaries']['caught_as_expected']}")
    for label, v in report.get("local_embedder_without_its_model", {}).items():
        print(f"local embedder, {label}: exit {v['exit_code']}, tried: {v['attempted_targets'] or 'nothing'}")
    ok = report["canaries"]["caught_as_expected"] and all(report[k].get("passed", True) for k in modes if k in report)
    print(f"wrote {out_path}", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
