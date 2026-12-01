"""The B4 no-egress guard (bench/egress_guard/sitecustomize.py) and the pieces of bench/b4_no_egress.py that do not need
the engine. The guard runs in child interpreters, as in the benchmark."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import b4_no_egress  # noqa: E402


def guarded(code: str, log: Path | None, **extra: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()}
    env["PYTHONPATH"] = str(b4_no_egress.GUARD)
    if log is not None:
        env["LOCUS_EGRESS_LOG"] = str(log)
    env.update(extra)
    return subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)


def entries(log: Path) -> list[dict]:
    return [json.loads(x) for x in log.read_text("utf-8").splitlines()] if log.exists() else []


def test_a_non_local_connection_is_recorded_and_refused(tmp_path):
    log = tmp_path / "g.log"
    done = guarded("import socket; socket.create_connection(('192.0.2.1', 9), 2)", log)
    assert done.returncode != 0 and "egress guard" in done.stderr
    assert [(e["kind"], e["target"]) for e in entries(log)] == [("connect", "192.0.2.1:9")]


def test_an_error_swallowed_by_the_program_is_still_recorded(tmp_path):
    log = tmp_path / "g.log"
    code = "import socket\ntry:\n    socket.create_connection(('192.0.2.1', 9), 2)\nexcept OSError:\n    pass"
    assert guarded(code, log).returncode == 0
    assert len(entries(log)) == 1


def test_a_lookup_of_a_non_local_name_is_recorded_and_refused(tmp_path):
    log = tmp_path / "g.log"
    done = guarded("import socket; socket.getaddrinfo('canary.invalid', 80)", log)
    assert done.returncode != 0
    assert entries(log)[0]["kind"] == "dns" and entries(log)[0]["target"] == "canary.invalid"


@pytest.mark.skipif(not hasattr(socket, "AF_UNIX"), reason="no Unix sockets on this platform")
def test_loopback_and_unix_sockets_are_not_recorded(tmp_path):
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    port = server.getsockname()[1]
    threading.Thread(target=server.accept, daemon=True).start()
    log = tmp_path / "g.log"
    # macOS limits a Unix socket path to 104 characters and pytest's temp folders there are longer.
    short = tempfile.mkdtemp(prefix="g")
    sock_path = os.path.join(short, "s.sock")
    code = (
        f"import socket\nsocket.create_connection(('127.0.0.1', {port}), 5).close()\n"
        f"u = socket.socket(socket.AF_UNIX)\nu.bind({sock_path!r})\nu.close()\n"
        "socket.getaddrinfo('localhost', 80)"
    )
    done = guarded(code, log)
    assert done.returncode == 0, done.stderr
    assert entries(log) == []
    server.close()


def test_a_connection_to_the_configured_proxy_counts_even_on_loopback(tmp_path):
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    port = server.getsockname()[1]
    log = tmp_path / "g.log"
    done = guarded(
        f"import socket; socket.create_connection(('127.0.0.1', {port}), 5)",
        log,
        HTTPS_PROXY=f"http://127.0.0.1:{port}",
    )
    assert done.returncode != 0
    assert [e["target"] for e in entries(log)] == [f"127.0.0.1:{port}"]
    server.close()


def test_the_guard_does_nothing_unless_a_log_file_is_named(tmp_path):
    done = guarded(
        "import socket\ntry:\n    socket.create_connection(('192.0.2.1', 9), 1)\nexcept OSError as e:\n    print(e)",
        None,
    )
    assert "egress guard" not in done.stdout and not list(tmp_path.iterdir())


def test_the_generated_folder_and_commands_are_consistent(tmp_path):
    corpus = b4_no_egress.make_corpus(tmp_path / "c")
    files = sorted(corpus.iterdir())
    assert len(files) == 12 and {f.suffix for f in files} == {".md", ".txt"}
    assert any("бюджет" in f.read_text("utf-8") for f in files)
    cmds = dict(b4_no_egress.commands(corpus))
    assert cmds["read"][-1] == str(files[0])  # reads a file that exists, so a refusal means a real problem
    assert set(cmds) == {"index", "query", "query --json", "sources", "read", "stats"}


def test_netns_availability_reports_a_reason_or_none():
    reason = b4_no_egress.netns_available()
    assert reason is None or isinstance(reason, str)
