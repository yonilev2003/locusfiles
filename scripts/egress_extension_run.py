"""More commands under the same Python-level egress guard as benchmark B4 (test embedder, no network namespace).

Repeats and extends `bench/b4_no_egress.py`: it imports that file for the corpus and the guard environment and does
not change it. Prints one line per command or session and writes nothing into the repository. Run:

    python scripts/egress_extension_run.py > docs/security/egress-extension-run.txt

What it runs: index, status, status --json, feedback --print, setup --list, license and doctor (no terminal on
stdin); then `locus serve` over stdio with initialize, tools/list, locus_search, locus_diagnose_connection
(check_remote=false) and locus_help, waiting for each answer; then two sessions showing what the guard sees when
the assistant calls the two tools that can reach Locus's website without LOCUS_ENABLE_HOSTED (a dummy key and
locus_account_status; no key and locus_diagnose_connection with check_remote=true). The guard refuses every
non-local connection, so no request is completed; a refused attempt is still recorded.

Limits: Python-level only (native code is not seen), the test embedder, Linux in the run that is committed.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "bench"))
import b4_no_egress as b4  # noqa: E402  (the benchmark file itself is not changed)

INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "egress-probe", "version": "0"},
    },
}


def make_env(work: Path, log: Path, key: str | None) -> dict:
    env = b4.base_env(work / "data", log, "hash")
    env["PYTHONPATH"] = os.pathsep.join([str(REPO / "src"), env["PYTHONPATH"]])
    env.pop("LOCUS_ENABLE_HOSTED", None)
    env.pop("LOCUS_API_KEY", None)
    if key:
        env["LOCUS_API_KEY"] = key
    return env


def describe(found: list[dict]) -> str:
    """Counts only. A target on loopback is the configured proxy (the guard treats the proxy as non-local)."""
    kinds = sorted({f"{a['kind']}" for a in found})
    return f"{len(found)} {kinds}" if found else "0"


class Serve:
    """`locus serve` over stdio; waits for each answer instead of closing stdin early."""

    def __init__(self, env: dict) -> None:
        self.p = subprocess.Popen(
            [*b4.CLI, "serve"],
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self.n = 1
        self.send(INIT)
        self.ok = self.recv(1, 120) is not None
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def send(self, msg: dict) -> None:
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()

    def recv(self, want: int, timeout: float = 120) -> dict | None:
        end = time.time() + timeout
        while time.time() < end:
            line = self.p.stdout.readline()
            if not line:
                return None
            if line.strip().startswith("{"):
                d = json.loads(line)
                if d.get("id") == want:
                    return d
        return None

    def call(self, method: str, params: dict | None = None) -> dict | None:
        self.n += 1
        self.send({"jsonrpc": "2.0", "id": self.n, "method": method, **({"params": params} if params else {})})
        return self.recv(self.n)

    def tool(self, name: str, **arguments) -> dict | None:
        return self.call("tools/call", {"name": name, "arguments": arguments})

    def tool_names(self) -> list[str]:
        r = self.call("tools/list")
        return [t["name"] for t in r["result"]["tools"]] if r else []

    def close(self) -> None:
        self.p.stdin.close()
        self.p.wait(timeout=60)


def commands_part(work: Path) -> None:
    log = work / "commands.log"
    env = make_env(work, log, None)
    corpus = b4.make_corpus(work / "corpus")

    def run(label: str, argv: list[str], stdin: str | None = None) -> None:
        before = len(b4.attempts(log))
        done = subprocess.run(argv, env=env, capture_output=True, text=True, input=stdin, timeout=180)
        print(f"{label}: exit {done.returncode}, guard attempts {describe(b4.attempts(log)[before:])}")

    run("index", [*b4.CLI, "index", str(corpus), "-y"])
    run("status", [*b4.CLI, "status"])
    run("status --json", [*b4.CLI, "status", "--json"])
    run("feedback --print", [*b4.CLI, "feedback", "--print"])
    run("setup --list", [*b4.CLI, "setup", "--list"])
    run("license", [*b4.CLI, "license"])
    run("doctor (stdin not a terminal)", [*b4.CLI, "doctor"], stdin="")

    print("\nserve over stdio, waiting for each answer:")
    s = Serve(env)
    print("initialize:", "ok" if s.ok else "NO ANSWER")
    print("tools/list:", s.tool_names())
    r = s.tool("locus_search", query="quarterly budget review")
    text = r["result"]["content"][0]["text"] if r else ""
    print(
        f"locus_search: {'answered' if r else 'NO ANSWER'}, {len(text)} chars, mentions a corpus file: {'doc' in text}"
    )
    print(
        "locus_diagnose_connection(check_remote=false):",
        "answered" if s.tool("locus_diagnose_connection", check_remote=False) else "NO ANSWER",
    )
    print("locus_help:", "answered" if s.tool("locus_help", query="what leaves my computer") else "NO ANSWER")
    s.close()
    print("guard attempts during the whole run above, serve included:", describe(b4.attempts(log)))


def assistant_reachable_part(work: Path) -> None:
    for label, key, tool, args in (
        (
            "no key, no LOCUS_ENABLE_HOSTED, locus_diagnose_connection(check_remote=true)",
            None,
            "locus_diagnose_connection",
            {"check_remote": True},
        ),
        (
            "dummy LOCUS_API_KEY, no LOCUS_ENABLE_HOSTED, locus_account_status",
            "locus_live_dummy_not_a_real_key",
            "locus_account_status",
            {},
        ),
    ):
        sub = work / ("key" if key else "nokey")
        sub.mkdir()
        log = sub / "guard.log"
        s = Serve(make_env(sub, log, key))
        print(f"\n{label}:")
        print("tools:", s.tool_names())
        print("guard attempts before any tool call:", describe(b4.attempts(log)))
        s.tool(tool, **args)
        print(
            "guard attempts after the call:",
            describe(b4.attempts(log)),
            "(refused by the guard; with a proxy set the recorded target is the proxy)",
        )
        s.close()


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="locus-egress-ext-"))
    print("proxy variable set in this run:", any(os.environ.get(k) for k in ("HTTPS_PROXY", "https_proxy")))
    commands_part(work)
    assistant_reachable_part(work)
    return 0


if __name__ == "__main__":
    sys.exit(main())
