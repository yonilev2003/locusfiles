"""Offline tests of the benchmark harness in bench/harness (recorder, arm table, pre-registration, aggregation)."""

import json
import sys
from pathlib import Path

import pytest

HARNESS = Path(__file__).resolve().parents[1] / "bench" / "harness"
sys.path.insert(0, str(HARNESS))

import aggregate  # noqa: E402
import prereg  # noqa: E402
import recorder  # noqa: E402
import run_arm  # noqa: E402

CORPUS = "/data/corpus/c1"


def _stream(extra_tool_input: dict | None = None) -> str:
    events = [
        {"type": "system", "subtype": "init", "model": "model-x"},
        {
            "type": "assistant",
            "message": {"content": [{"type": "tool_use", "name": "Grep", "input": {"pattern": "x", "path": CORPUS}}]},
        },
        {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "tool_use", "name": "Read", "input": extra_tool_input or {"file_path": f"{CORPUS}/a.md"}}
                ]
            },
        },
        {
            "type": "result",
            "num_turns": 3,
            "duration_ms": 1234,
            "is_error": False,
            "terminal_reason": "completed",
            "result": "the answer",
            "total_cost_usd": 0.5,
            "usage": {
                "input_tokens": 10,
                "cache_read_input_tokens": 100,
                "cache_creation_input_tokens": 20,
                "output_tokens": 5,
            },
            "permission_denials": [],
        },
    ]
    return "\n".join(json.dumps(e) for e in events)


def test_summary_counts_tokens_and_tools_and_has_no_money_field():
    s = recorder.summarize(_stream(), CORPUS)
    assert s["complete"] is True
    assert s["tokens_processed"] == 10 + 100 + 20 + 5
    assert s["tool_calls"] == 2 and s["tools"] == {"Grep": 1, "Read": 1}
    assert s["model_reported"] == "model-x" and s["suspect_paths"] == []
    assert not [k for k in s if "cost" in k.lower() and k != "cache_creation" or "usd" in k.lower()]


def test_reads_of_keys_or_the_repository_are_flagged_but_the_corpus_path_is_not():
    bad = _stream({"file_path": "/home/user/locus/docs/eval/headtohead/key/answer-key.md"})
    s = recorder.summarize(bad, CORPUS)
    assert len(s["suspect_paths"]) == 1
    inside = recorder.summarize(
        _stream({"file_path": "/home/user/locusfiles/bench/corpora/c1/a.md"}), "/home/user/locusfiles/bench/corpora/c1"
    )
    assert inside["suspect_paths"] == []


def test_a_killed_run_is_incomplete_with_zero_tokens():
    s = recorder.summarize("not json\n", CORPUS)
    assert s["complete"] is False and s["is_error"] is True and s["tokens_processed"] == 0


def test_arm_commands_pin_fresh_isolated_sessions_with_the_same_prompt():
    corpus, neutral = Path(CORPUS), Path("/tmp/n")
    cmds = {}
    for arm in ("N", "NB", "F", "R"):
        cfg = run_arm.arm_config(arm, corpus, neutral)
        cmds[arm] = run_arm.build_command("q?", Path("/tmp/mcp.json"), cfg, corpus, "sonnet", "medium")
    for cmd in cmds.values():
        i = cmd.index("--setting-sources")
        assert cmd[i + 1] == "" and "--strict-mcp-config" in cmd and "--no-session-persistence" in cmd
        assert cmd[cmd.index("--effort") + 1] == "medium" and cmd[cmd.index("--model") + 1] == "sonnet"
    prompts = {c[c.index("--append-system-prompt") + 1] for c in cmds.values()}
    assert len(prompts) == 1
    assert run_arm.arm_config("N", corpus, neutral)["mcp"] == {"mcpServers": {}}
    assert "Bash" in run_arm.arm_config("NB", corpus, neutral)["allowed"]
    assert run_arm.arm_config("F", corpus, neutral)["mcp"]["mcpServers"]["fs"]["args"][-1] == CORPUS
    with pytest.raises(SystemExit):
        run_arm.arm_config("LN", corpus, neutral)  # a Locus arm needs its binary and index
    cfg = run_arm.arm_config("LN", corpus, neutral, "/venv/bin/locus", "/data/idx")
    assert cfg["mcp"]["mcpServers"]["locus"]["env"]["LOCUS_DATA_DIR"] == "/data/idx" and cfg["tools"] == ""


def test_preregistration_round_trip_detects_a_changed_file(tmp_path, capsys):
    q = tmp_path / "q.json"
    q.write_text(json.dumps({"Q1": "one", "Q2": "two"}), encoding="utf-8")
    key = tmp_path / "outside" / "key.json"
    key.parent.mkdir()
    key.write_text(json.dumps({"Q1": "a", "Q2": "b"}), encoding="utf-8")
    out = tmp_path / "PREREG.md"
    assert prereg.main(["write", "--out", str(out), "--root", str(tmp_path), "--key", f"c1={key}", str(q)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "q.json" in text and "key:c1" in text and "| 2 |" in text
    assert prereg.main(["verify", str(out), "--root", str(tmp_path)]) == 0
    q.write_text(json.dumps({"Q1": "one changed", "Q2": "two"}), encoding="utf-8")
    assert prereg.main(["verify", str(out), "--root", str(tmp_path)]) == 1
    assert "CHANGED: q.json" in capsys.readouterr().out
    key.unlink()
    q.write_text(json.dumps({"Q1": "one", "Q2": "two"}), encoding="utf-8")
    assert prereg.main(["verify", str(out), "--root", str(tmp_path)]) == 0
    assert prereg.main(["verify", str(out), "--root", str(tmp_path), "--strict"]) == 1


def test_aggregate_reports_medians_and_worst_case(tmp_path, capsys):
    for i, (tok, calls) in enumerate([(100, 2), (300, 4), (200, 3)]):
        d = tmp_path / "N"
        d.mkdir(exist_ok=True)
        summary = {
            "arm": "N",
            "qid": f"Q{i}",
            "complete": True,
            "tokens_processed": tok,
            "tool_calls": calls,
            "num_turns": calls + 1,
            "wall_s": 10.0 + i,
        }
        (d / f"Q{i}.summary.json").write_text(json.dumps(summary), encoding="utf-8")
    assert aggregate.main([str(tmp_path), "--summary"]) == 0
    row = capsys.readouterr().out.splitlines()[1].split(",")
    assert row[0] == "N" and row[1] == "3"
    assert "200" in row and "300" in row
