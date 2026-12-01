"""Lift kit with a Claude-Code-style assistant: reading stream-json output, the tool-call log, the working directory,
per-arm environment, the MCP configuration and the arm-isolation check. A stub script plays the assistant; the real
CLI's output format was NOT available when these were written, so they pin what the parser does with the expected
shape (the `check` command confirms it against the real thing)."""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import lift_kit  # noqa: E402
import lift_score  # noqa: E402

needs_posix = pytest.mark.skipif(sys.platform == "win32", reason="the kit splits --cmd with POSIX quoting")


def stream(*, tools=("mcp__locus__locus_search",), final="It is 42.\nSOURCES: a.pdf", text="thinking"):
    lines = [json.dumps({"type": "system", "subtype": "init"})]
    blocks = [{"type": "text", "text": text}] + [
        {"type": "tool_use", "id": f"t{i}", "name": n} for i, n in enumerate(tools)
    ]
    lines.append(json.dumps({"type": "assistant", "message": {"content": blocks}}))
    lines.append(json.dumps({"type": "user", "message": {"content": [{"type": "tool_result", "content": "passage"}]}}))
    if final is not None:
        lines.append(json.dumps({"type": "result", "subtype": "success", "result": final}))
    return "\n".join(lines) + "\n"


def test_the_final_result_is_the_answer_and_tool_names_are_collected():
    answer, tools = lift_kit.extract_stream(stream(tools=("mcp__locus__locus_search", "Read")))
    assert answer == "It is 42.\nSOURCES: a.pdf" and tools == ["mcp__locus__locus_search", "Read"]
    assert lift_kit.parse_sources(answer) == ["a.pdf"]


def test_without_a_result_message_the_last_assistant_text_is_used():
    assert lift_kit.extract_stream(stream(final=None, text="partial answer")) == (
        "partial answer",
        ["mcp__locus__locus_search"],
    )


def test_an_answer_with_no_tool_calls_has_an_empty_log_not_an_unknown_one():
    assert lift_kit.extract_stream(stream(tools=()))[1] == []


def test_plain_text_and_noise_are_not_mistaken_for_a_stream():
    assert lift_kit.extract_stream("The answer.\nSOURCES: none\n") == ("The answer.\nSOURCES: none", None)
    assert lift_kit.extract_stream('[1, 2]\n{"type": "other"}\nnot json\n') == (
        '[1, 2]\n{"type": "other"}\nnot json',
        None,
    )
    assert lift_kit.extract_stream("") == ("", None)


STUB = """\
import json, os, sys
info = f"cwd={os.getcwd()} env={os.environ.get('BENCH_X')} mcp={sys.argv[2]} root={sys.argv[3]}"
blocks = [{"type": "text", "text": info}, {"type": "tool_use", "name": "Read"}]
print(json.dumps({"type": "assistant", "message": {"content": blocks}}))
print(json.dumps({"type": "result", "result": info + "\\nSOURCES: x/b.pdf"}))
"""


@needs_posix
def test_the_assistant_runs_in_the_dataset_folder_with_its_env_and_mcp_path(tmp_path):
    stub = tmp_path / "stub.py"
    stub.write_text(STUB, encoding="utf-8")
    root = tmp_path / "docs"
    root.mkdir()
    cmd = f"{shlex.quote(sys.executable)} {shlex.quote(str(stub))} {{prompt}} {{mcp}} {{root}}"
    rec = lift_kit.run_one(cmd, "question", str(root), 60, env={"BENCH_X": "isolated"}, mcp="/m/cfg.json")
    assert f"cwd={root.resolve()}" in rec["answer"] or f"cwd={root}" in rec["answer"]
    assert "env=isolated" in rec["answer"] and "mcp=/m/cfg.json" in rec["answer"]
    assert rec["sources"] == ["x/b.pdf"] and rec["tool_calls"] == ["Read"]


def test_env_items_need_a_key_and_a_value():
    assert lift_kit.parse_env(["A=1", "B=x=y"]) == {"A": "1", "B": "x=y"} and lift_kit.parse_env(None) == {}
    with pytest.raises(SystemExit):
        lift_kit.parse_env(["NOPE"])


def test_the_mcp_configuration_starts_locus_on_the_index_the_benchmark_built(tmp_path, monkeypatch):
    monkeypatch.setattr(lift_kit, "LIFT_DIR", tmp_path)
    args = type("locus", (), {"embedder": "local", "python": "/venv/bin/python"})()
    assert lift_kit.cmd_mcp_config(args) == 0
    cfg = json.loads((tmp_path / "mcp-parashoot.json").read_text("utf-8"))["mcpServers"]["locus"]
    assert cfg["command"] == "/venv/bin/python" and cfg["args"] == ["-m", "locus.mcp_server"]
    assert cfg["env"]["LOCUS_COLLECTION"] == "bench_b1" and cfg["env"]["LOCUS_EMBEDDER"] == "local"
    assert cfg["env"]["LOCUS_DATA_DIR"].endswith("index/parashoot-local")


def run(arm, calls):
    return {"dataset": "d", "id": "q", "arm": arm, "tool_calls": calls}


def test_isolation_flags_runs_that_break_their_arm():
    runs = [
        run("locus", ["mcp__locus__locus_search"]),
        run("locus", ["Read"]),
        run("files", ["Read", "Grep"]),
        run("files", ["mcp__x__y"]),
        run("bare", []),
        run("bare", ["Read"]),
        run("bare", None),
    ]
    expected = {"runs_breaking_their_arm": {"locus": 1, "files": 1, "bare": 1}, "runs_without_tool_log": 1}
    assert lift_score.isolation(runs) == expected


def test_a_failed_answer_with_no_tool_calls_is_labelled_did_not_search():
    drawn = {"d": ["q1", "q2"]}
    expected = {("d", "q1"): "1.pdf", ("d", "q2"): "2.pdf"}
    runs, judged = [], {}
    for arm in ("locus", "files", "bare"):
        for q, calls in (("q1", []), ("q2", ["mcp__locus__locus_search"])):
            runs.append({"dataset": "d", "id": q, "arm": arm, "answer": "x", "sources": [], "tool_calls": calls})
            judged[("d", q, arm)] = {"pass": False}
    causes = lift_score.score(drawn, expected, runs, judged)["datasets"]["d"]["failure_causes_where_bare_failed"]
    assert causes["locus"] == {"a": 1, "unclassified": 1} and causes["files"] == {"a": 1, "unclassified": 1}
