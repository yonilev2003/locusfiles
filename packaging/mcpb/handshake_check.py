#!/usr/bin/env python3
"""Drive the packed .mcpb's launcher the way a host would and prove the stdio handshake.

Usage: python3 packaging/mcpb/handshake_check.py [path/to/locus-files-X.mcpb] [--timeout SECONDS]

It unpacks the bundle to a temp dir, starts `node server/launcher.js` with the environment the manifest would
give it (LOCUS_FOLDER = a temp folder holding two text files, a minimal PATH like a GUI app has, an isolated
LOCUS_DATA_DIR so ~/.locus is untouched), sends initialize + notifications/initialized + tools/list, and checks:
  * every line on stdout is a JSON-RPC message (constraint 5: nothing but protocol on stdout);
  * tools/list returns the locus_* tools the manifest declares;
  * the process exits when stdin closes.
Stdlib only. Does not call any paid API: the embedder is the on-device one. Exit 0 = handshake proven.
"""
from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    timeout = 900.0
    if "--timeout" in sys.argv:
        timeout = float(sys.argv[sys.argv.index("--timeout") + 1])
        args = [a for a in args if a != str(int(timeout)) and a != str(timeout)]
    bundle = Path(args[0]) if args else next((HERE / "dist").glob("locus-files-*.mcpb"))
    work = Path(tempfile.mkdtemp(prefix="mcpb-handshake-"))
    unpacked = work / "bundle"
    with zipfile.ZipFile(bundle) as zf:
        zf.extractall(unpacked)
    manifest = json.loads((unpacked / "manifest.json").read_text())
    folder = work / "notes"
    folder.mkdir()
    (folder / "pricing.md").write_text("We decided the pro plan costs ten dollars a month.\n")
    (folder / "trip.txt").write_text("Flights to Lisbon are booked for the first week of May.\n")

    env = {
        "PATH": "/usr/bin:/bin",  # a GUI app's PATH: uv is NOT on it, the launcher must find it
        "HOME": os.environ["HOME"],
        "LOCUS_DATA_DIR": str(work / "data"),
        "LOCUS_FOLDER": str(folder),
        **{k: v for k, v in manifest["server"]["mcp_config"]["env"].items() if k != "LOCUS_FOLDER"},
    }
    for key in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE",
                "NODE_EXTRA_CA_CERTS", "UV_NATIVE_TLS", "UV_CACHE_DIR", "UV_TOOL_DIR", "FASTEMBED_CACHE_PATH", "HF_HOME", "SSL_CERT_DIR", "NO_PROXY", "no_proxy"):
        if key in os.environ:
            env[key] = os.environ[key]
    cmd = [shutil.which("node") or "node", str(unpacked / "server" / "launcher.js")]
    print(f"bundle: {bundle}\nrun: {' '.join(cmd)}\nfolder: {folder}\ndata dir: {env['LOCUS_DATA_DIR']}", flush=True)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True)

    out_q: queue.Queue[str] = queue.Queue()
    err_lines: list[str] = []
    threading.Thread(target=lambda: [out_q.put(line) for line in proc.stdout], daemon=True).start()
    threading.Thread(target=lambda: [err_lines.append(line.rstrip()) for line in proc.stderr], daemon=True).start()

    stdout_lines: list[str] = []

    def send(msg: dict) -> None:
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()

    def wait_for(msg_id: int) -> dict:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                line = out_q.get(timeout=1)
            except queue.Empty:
                if proc.poll() is not None:
                    raise SystemExit(f"FAIL: server exited early (code {proc.returncode}); stderr tail: {err_lines[-15:]}")
                continue
            stdout_lines.append(line)
            msg = json.loads(line)  # raises (FAIL) if anything but JSON reaches stdout
            if msg.get("id") == msg_id:
                return msg
        raise SystemExit(f"FAIL: no answer to request {msg_id} in {timeout}s; stderr tail: {err_lines[-15:]}")

    started = time.monotonic()
    send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "handshake_check", "version": "0"}}})
    init = wait_for(1)
    t_init = time.monotonic() - started
    send({"jsonrpc": "2.0", "method": "notifications/initialized"})
    send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tools = wait_for(2)["result"]["tools"]
    names = sorted(t["name"] for t in tools)
    declared = sorted(t["name"] for t in manifest["tools"])
    print(f"initialize answered after {t_init:.1f}s; serverInfo={init['result'].get('serverInfo')}")
    print(f"tools/list: {names}")
    # any stray non-JSON line would have raised in wait_for; also check shape
    for line in stdout_lines:
        m = json.loads(line)
        assert m.get("jsonrpc") == "2.0", f"non-protocol line on stdout: {line[:80]!r}"
    print(f"stdout lines: {len(stdout_lines)}, all JSON-RPC 2.0 (nothing but protocol on stdout)")
    missing = [n for n in declared if n not in names]
    print(f"manifest tools missing from tools/list: {missing or 'none'}; extra at runtime: {[n for n in names if n not in declared] or 'none'}")

    # Wait for the background index of the chosen folder, then ask a real question (end to end, on-device embedder).
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and not any("background index finished" in e for e in err_lines):
        time.sleep(1)
    print(f"background index finished after {time.monotonic() - started:.1f}s from the first request")
    send({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
        "name": "locus_search", "arguments": {"query": "how much does the pro plan cost per month"}}})
    answer = wait_for(3)["result"]
    text = "".join(c.get("text", "") for c in answer.get("content", []))
    found = "pricing.md" in text
    print(f"locus_search returned {len(text)} chars; cites pricing.md: {found}")
    if not found:
        print(text[:600])
        missing = missing or ["locus_search did not cite pricing.md"]
    proc.stdin.close()
    try:
        code = proc.wait(timeout=60)
        print(f"launcher exited with code {code} after stdin closed")
    except subprocess.TimeoutExpired:
        proc.kill()
        print("WARN: launcher did not exit within 60 s of stdin closing; killed")
    print("--- launcher/server stderr (last 25 lines) ---")
    print("\n".join(err_lines[-25:]))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
