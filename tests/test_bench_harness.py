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
import scoresheet  # noqa: E402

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
    bad = _stream({"file_path": "/srv/private/answer-key.md"})
    s = recorder.summarize(bad, CORPUS)
    assert len(s["suspect_paths"]) == 1
    repo = recorder.summarize(_stream({"file_path": "/home/user/locus/notes.txt"}), CORPUS)
    assert len(repo["suspect_paths"]) == 1
    kept = recorder.summarize(_stream({"command": "cat /home/user/bench-keys/c1-v2.md"}), CORPUS)
    assert len(kept["suspect_paths"]) == 1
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


def test_closed_book_arm_has_no_tools_and_its_own_prompt():
    corpus, neutral = Path(CORPUS), Path("/tmp/n")
    cfg = run_arm.arm_config("Z", corpus, neutral)
    cmd = run_arm.build_command("q?", Path("/tmp/mcp.json"), cfg, corpus, "sonnet", "medium")
    assert cmd[cmd.index("--tools") + 1] == "" and "--allowedTools" not in cmd
    assert "no tools" in cmd[cmd.index("--append-system-prompt") + 1]
    assert cmd[cmd.index("--setting-sources") + 1] == "" and "--strict-mcp-config" in cmd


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


def _write_run(runs: Path, arm: str, qid: str, answer: str, complete: bool = True) -> None:
    d = runs / arm
    d.mkdir(parents=True, exist_ok=True)
    summary = {"arm": arm, "qid": qid, "complete": complete, "answer": answer}
    (d / f"{qid}.summary.json").write_text(json.dumps(summary), encoding="utf-8")


def test_scoresheet_hides_the_arm_shuffles_deterministically_and_scores_an_incomplete_run_zero(tmp_path):
    runs = tmp_path / "runs"
    for arm in ("LN", "NB"):
        for qid in ("Q1", "Q2"):
            _write_run(runs, arm, qid, f"answer {arm} {qid} via mcp__locus__locus_search and Bash")
    _write_run(runs, "NB", "Q3", "", complete=False)
    questions = tmp_path / "q.json"
    questions.write_text(json.dumps({"Q1": "one?", "Q2": "two?", "Q3": "three?"}), encoding="utf-8")
    key = tmp_path / "key.md"
    key.write_text("| Q1 | a |\n| Q2 | b |\n| Q3 | c |\n", encoding="utf-8")
    out_a, out_b = tmp_path / "a", tmp_path / "b"
    for out in (out_a, out_b):
        assert (
            scoresheet.main(
                [
                    "make",
                    "--runs",
                    str(runs),
                    "--questions",
                    str(questions),
                    "--key",
                    str(key),
                    "--out",
                    str(out),
                    "--seed",
                    "7",
                ]
            )
            == 0
        )
    sheet = (out_a / "sheet.md").read_text(encoding="utf-8")
    assert "mcp__" not in sheet and "Bash" not in sheet and "locus_search" not in sheet
    assert "arm" not in sheet.lower().replace("scoring sheet (arms hidden", "")  # no arm field anywhere on the sheet
    assert (out_a / "sheet.md").read_text() == (out_b / "sheet.md").read_text()  # same seed, same order
    blind = json.loads((out_a / "blind-map.json").read_text(encoding="utf-8"))
    assert sum(1 for v in blind.values() if v.get("auto_zero")) == 1  # the unfinished run is not on the sheet

    template = json.loads((out_a / "scores-template.json").read_text(encoding="utf-8"))
    one = {"scorer": "a", "scores": {k: {"score": 1, "flags": []} for k in template}}
    two = {
        "scorer": "b",
        "scores": {k: {"score": 1 if i else 0.5, "flags": ["declined"]} for i, k in enumerate(template)},
    }
    (tmp_path / "a.json").write_text(json.dumps(one), encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps(two), encoding="utf-8")
    csv_path = tmp_path / "scores.csv"
    assert (
        scoresheet.main(
            [
                "merge",
                "--map",
                str(out_a / "blind-map.json"),
                "--scores",
                str(tmp_path / "a.json"),
                "--scores",
                str(tmp_path / "b.json"),
                "--out",
                str(csv_path),
            ]
        )
        == 0
    )
    rows = csv_path.read_text(encoding="utf-8").splitlines()
    assert len(rows) == 1 + 5  # four scored items plus the incomplete run
    assert sum(1 for r in rows if r.endswith(",yes")) == 1  # one disagreement, not averaged away
    assert any(r.startswith("NB,Q3,") and ",0," in r and "incomplete" in r for r in rows)


def test_scoresheet_merge_refuses_a_missing_or_invalid_score(tmp_path):
    blind = {"S0001": {"arm": "LN", "qid": "Q1"}}
    (tmp_path / "m.json").write_text(json.dumps(blind), encoding="utf-8")
    (tmp_path / "s.json").write_text(json.dumps({"scorer": "a", "scores": {"S0001": {"score": 0.7}}}), encoding="utf-8")
    assert (
        scoresheet.main(
            [
                "merge",
                "--map",
                str(tmp_path / "m.json"),
                "--scores",
                str(tmp_path / "s.json"),
                "--out",
                str(tmp_path / "o.csv"),
            ]
        )
        == 2
    )
