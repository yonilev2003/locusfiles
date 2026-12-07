"""Offline tests of the baseline driver bench/harness/b3.py: run list, arm-health gate, reruns, report."""

import argparse
import csv
import json
import os
import stat
import sys
from pathlib import Path

import pytest

HARNESS = Path(__file__).resolve().parents[1] / "bench" / "harness"
sys.path.insert(0, str(HARNESS))

import b3  # noqa: E402
import score  # noqa: E402

FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
tools = args[args.index("--tools") + 1] if "--tools" in args else ""
mcp = json.load(open(args[args.index("--mcp-config") + 1]))["mcpServers"]
mode = os.environ.get("FAKE_MODE", "ok")
mark = os.environ.get("FAKE_MARK", "")
bad = mode == "bad" or (mode == "bad_once" and mark and not os.path.exists(mark))
if mode == "bad_once" and mark and not os.path.exists(mark):
    open(mark, "w").write("x")
listed = [t for t in tools.split(",") if t]
if bad:
    listed = ["Read"]  # an arm that was given the wrong tools
print(json.dumps({"type": "system", "subtype": "init", "model": "fake", "tools": listed,
                  "mcp_servers": [{"name": n, "status": "connected"} for n in mcp]}))
if listed:
    print(json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Read", "input": {"file_path": "/x/corpus/a.md"}}]}}))
print(json.dumps({"type": "result", "is_error": False, "num_turns": 2, "duration_ms": 5, "result": "the answer",
                  "terminal_reason": "completed",
                  "usage": {"input_tokens": 5, "cache_read_input_tokens": 10, "cache_creation_input_tokens": 3,
                            "output_tokens": 7}}))
"""


def _good_init(arm: str) -> dict:
    tools = {
        "N": ["Read", "Grep", "Glob"],
        "NB": ["Read", "Grep", "Glob", "Bash"],
        "Z": [],
        "F": ["mcp__fs__read_text_file", "mcp__fs__list_directory", "mcp__fs__search_files"],
        "R": ["mcp__rag__query_documents", "mcp__rag__list_files"],
        "L02": ["mcp__locus__locus_search", "mcp__locus__locus_list_sources"],
    }[arm]
    server = {"F": "fs", "R": "rag", "L02": "locus"}.get(arm)
    return {"tools": tools, "mcp_servers": [{"name": server, "status": "connected"}] if server else []}


@pytest.mark.parametrize("arm", ["N", "NB", "Z", "F", "R", "L02"])
def test_b3_gate_accepts_the_expected_tools(arm: str) -> None:
    assert b3.check_init(arm, _good_init(arm)) == ""


def test_b3_gate_rejects_arms_without_their_tools() -> None:
    assert b3.check_init("N", None) == "no init event"
    assert b3.check_init("N", {"tools": ["Read", "Grep", "Glob", "Bash"], "mcp_servers": []})
    assert b3.check_init("Z", {"tools": ["Read"], "mcp_servers": []})
    failed = _good_init("F")
    failed["mcp_servers"] = [{"name": "fs", "status": "failed"}]
    assert "servers" in b3.check_init("F", failed)
    assert "not listed" in b3.check_init(
        "L02", {"tools": ["mcp__locus__locus_help"], "mcp_servers": [{"name": "locus", "status": "connected"}]}
    )
    mixed = _good_init("R")
    mixed["tools"].append("Bash")
    assert "outside" in b3.check_init("R", mixed)
    assert b3.check_init("F", {"tools": ["mcp__fs__a"], "mcp_servers": [{"name": "fs", "status": "connected"}]})
    assert b3.check_init("XX", _good_init("N")) == "unknown arm XX"


def _plan(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict:
    monkeypatch.setattr(b3, "tool_version", lambda cmd: "stub")
    monkeypatch.setattr(b3, "locus_stats", lambda *a: {"files": "1", "chunks": "2"})
    args = argparse.Namespace(corpora_root=str(tmp_path / "c"), data_root=str(tmp_path / "d"), locus_bin="locus")
    return b3.make_plan(args)


def test_b3_plan_is_deterministic_and_complete(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    one, two = _plan(monkeypatch, tmp_path), _plan(monkeypatch, tmp_path)
    assert one["runs"] == two["runs"]
    assert len(one["runs"]) == 10 * 4 + 16 * 6  # c1-core: N F L02 Z; c2-v2: N NB F R L02 Z
    first = [r["arm"] for r in one["runs"] if r["qid"] == "C1-Q1"]
    assert first == ["F", "Z", "N", "L02"]  # seed 1207 and the question id fix the order; a change is visible here
    for qid in {r["qid"] for r in one["runs"]}:
        arms = [r["arm"] for r in one["runs"] if r["qid"] == qid]
        assert sorted(arms) == sorted(set(arms))
    assert {r["split"] for r in one["runs"] if r["corpus"] == "c1"} == {"core"}
    assert {r["split"] for r in one["runs"] if r["corpus"] == "c2"} == {"dev", "heldout"}
    assert one["pins"]["seed"] == 1207 and one["pins"]["files"]["bench/PREREG.md"]


def _setup_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mode: str, runs: list[tuple[str, str]]
) -> tuple[Path, argparse.Namespace]:
    fake = tmp_path / "bin"
    fake.mkdir()
    script = fake / "claude"
    script.write_text(FAKE_CLAUDE, encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_MODE", mode)
    monkeypatch.setenv("FAKE_MARK", str(tmp_path / "mark"))
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    out = tmp_path / "out"
    out.mkdir()
    plan = {
        "pins": {"corpora": {"c1": str(corpus)}, "neutral": str(tmp_path / "n"), "neutral_r": str(tmp_path / "nr")},
        "runs": [
            {
                "id": i + 1,
                "arm": arm,
                "corpus": "c1",
                "qid": qid,
                "questions": "bench/questions/c1-core.json",
                "split": "core",
            }
            for i, (arm, qid) in enumerate(runs)
        ],
    }
    (out / "runlist.json").write_text(json.dumps(plan), encoding="utf-8")
    args = argparse.Namespace(out=out, max_runs=0, arms="", pause_file="", stop_file="")
    return out, args


def _attempts(out: Path) -> list[dict]:
    return [json.loads(line) for line in (out / "attempts.jsonl").read_text(encoding="utf-8").splitlines()]


def test_b3_run_writes_results_and_resumes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    out, args = _setup_run(monkeypatch, tmp_path, "ok", [("N", "C1-Q1"), ("Z", "C1-Q1")])
    assert b3.run_batch(args) == 0
    n = json.loads((out / "N" / "C1-Q1.summary.json").read_text(encoding="utf-8"))
    assert n["complete"] and n["tool_calls"] == 1 and n["tokens_processed"] == 25
    assert json.loads((out / "N" / "C1-Q1.b3.json").read_text(encoding="utf-8"))["infra_fault"] == ""
    assert [a["outcome"] for a in _attempts(out)] == ["ok", "ok"]
    assert b3.run_batch(args) == 0  # nothing left: no new attempts
    assert len(_attempts(out)) == 2


def test_b3_infra_fault_is_voided_and_rerun_once(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    out, args = _setup_run(monkeypatch, tmp_path, "bad_once", [("Z", "C1-Q1")])
    assert b3.run_batch(args) == 0
    assert [a["outcome"] for a in _attempts(out)] == ["infra", "ok"]
    assert (out / "void" / "Z" / "C1-Q1.a1.jsonl").exists()
    assert json.loads((out / "Z" / "C1-Q1.b3.json").read_text(encoding="utf-8"))["attempt"] == 2


def test_b3_two_infra_faults_in_a_row_stop_the_batch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    runs = [("Z", "C1-Q1"), ("Z", "C1-Q2"), ("Z", "C1-Q3")]
    out, args = _setup_run(monkeypatch, tmp_path, "bad", runs)
    assert b3.run_batch(args) == 4
    assert len(_attempts(out)) == 4  # two runs, two attempts each; the third run never starts
    assert not (out / "Z" / "C1-Q3.summary.json").exists()


def test_b3_stop_file_and_max_runs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    out, args = _setup_run(monkeypatch, tmp_path, "ok", [("Z", "C1-Q1"), ("Z", "C1-Q2")])
    stop = tmp_path / "STOP"
    stop.write_text("x", encoding="utf-8")
    args.stop_file = str(stop)
    assert b3.run_batch(args) == 0
    assert not (out / "attempts.jsonl").exists()
    stop.unlink()
    args.max_runs = 1
    assert b3.run_batch(args) == 0
    assert len(_attempts(out)) == 1


def test_b3_report_never_prints_core_or_held_out_questions(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / "runlist.json").write_text(json.dumps({"pins": {}, "runs": []}), encoding="utf-8")
    scores = tmp_path / "scores.csv"
    rows = [
        ("N", "C1-Q1", "1"),
        ("F", "C1-Q1", "0.5"),
        ("N", "C2V2-D01", "1"),
        ("F", "C2V2-D01", ""),
        ("N", "C2V2-H01", "0.5"),
        ("F", "C2V2-H01", "0"),
        ("N", "C2V2-H03", "1"),
    ]
    scores.write_text(
        "arm,qid,item,final,flags,disagree\n" + "\n".join(f"{a},{q},S1,{f},," for a, q, f in rows) + "\n",
        encoding="utf-8",
    )
    assert b3.report(argparse.Namespace(out=out, scores=scores)) == 0
    text = capsys.readouterr().out
    per_question = text.split("== per question, dev only")[1]
    assert "C2V2-D01" in per_question and "DISAGREE" in per_question
    assert "C1-Q1" not in per_question and "C2V2-H" not in per_question
    totals = text.split("== per question, dev only")[0]
    assert "c1 core    N" in totals and "c2 heldout N   points 0.5 of 1 | no-answer 1/1" in totals
    assert "C1-Q1" not in text and "C2V2-H01" not in text and "C2V2-H03" not in text


# ---- bench/harness/score.py ----


FAKE_SCORER = """#!/usr/bin/env python3
import json, re, sys
prompt = sys.stdin.read()
ids = re.findall(r"(?m)^### (S\\d{4})$", prompt)
if "BREAK" in prompt:
    print(json.dumps({"result": "I cannot score these."}))
else:
    got = {i: {"score": 1 if n % 2 == 0 else 0.5, "flags": [], "note": "ok"} for n, i in enumerate(ids)}
    print(json.dumps({"result": "```json\\n" + json.dumps(got) + "\\n```", "modelUsage": {"claude-fake-1": {}}}))
"""

KEY = (
    "# Key\n\n*Frozen. Notes for scorers: either path is fine.*\n\n"
    "| Q | Required facts | Expected paths |\n|---|---|---|\n"
    "| Q1 | fact one | `a/one.md`, `a/two.md` |\n| Q9 (enumeration) | list | `a/three.md` |\n"
)


def test_b3_score_derived_key_and_conventions(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    keys = tmp_path / "keys"
    keys.mkdir()
    (keys / "c1-core-answer-key.md").write_text(KEY, encoding="utf-8")
    monkeypatch.setattr(score, "KEYS", keys)
    derived = score.key_text("c1-core", tmp_path / "out").read_text(encoding="utf-8")
    assert "| C1-Q1 | fact one" in derived and "| C1-Q9 | list" in derived and "| Q1 |" not in derived
    assert (keys / "c1-core-answer-key.md").read_text(encoding="utf-8") == KEY  # the key itself is only read
    assert score.conventions(derived) == "*Frozen. Notes for scorers: either path is fine.*"
    assert score.expected_paths(derived, "C1-Q1") == ["a/one.md", "a/two.md"]
    assert score.expected_paths(derived, "C1-Q7") == []


def test_b3_score_items_and_json() -> None:
    sheet = "# Scoring sheet\n\nintro\n\n## S0001\n**Question (x):** q\n\n**Answer:**\n\nfoo\n\n## S0002\nsecond\n"
    items = score.split_items(sheet)
    assert list(items) == ["S0001", "S0002"] and items["S0002"] == "second" and "foo" in items["S0001"]
    assert score.parse_json('text {"S0001": {"score": 1}} more')["S0001"]["score"] == 1
    with pytest.raises(ValueError):
        score.parse_json("no object here")


def _scoring_setup(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> argparse.Namespace:
    fake = tmp_path / "bin"
    fake.mkdir()
    exe = fake / "claude"
    exe.write_text(FAKE_SCORER, encoding="utf-8")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{fake}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(score, "SETS", {"c1-core": score.SETS["c1-core"]})
    out = tmp_path / "out"
    d = out / "c1-core"
    d.mkdir(parents=True)
    body = "\n\n".join(f"## S{i:04d}\n**Question (C1-Q{i}):** q{i}\n\n**Answer:**\n\nanswer {i}" for i in range(1, 6))
    (d / "sheet.md").write_text("# Scoring sheet\n\n" + body + "\n", encoding="utf-8")
    (d / "key.derived.md").write_text(KEY, encoding="utf-8")
    blind = {f"S{i:04d}": {"arm": "N" if i % 2 else "F", "qid": f"C1-Q{i}"} for i in range(1, 6)}
    (d / "blind-map.json").write_text(json.dumps(blind), encoding="utf-8")
    return argparse.Namespace(out=out, scorer="opus", model="", batch=2)


def test_b3_score_runs_resumes_and_merges_without_naming_questions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    a = _scoring_setup(monkeypatch, tmp_path)
    assert score.run_scorer(a) == 0
    data = json.loads((a.out / "c1-core" / "scores-opus.json").read_text(encoding="utf-8"))
    assert len(data["scores"]) == 5 and data["models"] == ["claude-fake-1"] and data["scorer"] == "opus"
    capsys.readouterr()
    assert score.run_scorer(a) == 0 and capsys.readouterr().out == ""  # every item is scored: no new batch
    other = json.loads(json.dumps(data))
    other["scorer"] = "sonnet"
    other["scores"]["S0001"]["score"] = 0  # a disagreement on one item
    (a.out / "c1-core" / "scores-sonnet.json").write_text(json.dumps(other), encoding="utf-8")
    assert score.merge_scores(a) == 0
    text = capsys.readouterr().out
    assert "1 items with a disagreement" in text and "C1-Q" not in text
    csv_text = (a.out / "scores.csv").read_text(encoding="utf-8")
    assert "C1-Q1" in csv_text and "yes" in csv_text


def test_b3_score_fails_loudly_when_the_scorer_does_not_answer_in_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    a = _scoring_setup(monkeypatch, tmp_path)
    sheet = a.out / "c1-core" / "sheet.md"
    sheet.write_text(sheet.read_text(encoding="utf-8") + "\n## S0006\nBREAK\n", encoding="utf-8")
    assert score.run_scorer(a) == 5


def test_b3_score_extras_count_cited_paths_and_searching(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    keys = tmp_path / "keys"
    keys.mkdir()
    (keys / "c1-core-answer-key.md").write_text(KEY, encoding="utf-8")
    monkeypatch.setattr(score, "KEYS", keys)
    qfile = tmp_path / "q.json"
    qfile.write_text(json.dumps({"C1-Q1": "q"}), encoding="utf-8")
    monkeypatch.setattr(score, "ROOT", tmp_path)
    monkeypatch.setattr(score, "SETS", {"c1-core": ("q.json", "c1-core-answer-key.md", True)})
    runs = tmp_path / "runs"
    for arm, answer, calls in (("N", "see One.md and two.md", 3), ("Z", "see one.md", 0)):
        (runs / arm).mkdir(parents=True)
        s = {"arm": arm, "qid": "C1-Q1", "answer": answer, "tool_calls": calls}
        (runs / arm / "C1-Q1.summary.json").write_text(json.dumps(s), encoding="utf-8")
    out = tmp_path / "out"
    assert score.make_extras(argparse.Namespace(runs=runs, out=out)) == 0
    rows = {r["arm"]: r for r in csv.DictReader((out / "extras.csv").open(encoding="utf-8"))}
    assert (rows["N"]["expected"], rows["N"]["cited"], rows["N"]["searched"]) == ("2", "2", "1")
    assert (rows["Z"]["cited"], rows["Z"]["searched"]) == ("1", "0")  # the closed-book arm never searched
