"""H17 (scripts/rebuild_evidence.py): the evidence files, the manifest and the offline mode. No model, no network."""

from __future__ import annotations

import copy
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BENCH = REPO / "bench"


def _load():
    spec = importlib.util.spec_from_file_location(
        "rebuild_evidence_under_test", REPO / "scripts" / "rebuild_evidence.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


re_ = _load()
sys.path.insert(0, str(BENCH))
import reproduce  # noqa: E402


def mini_repo(tmp_path: Path) -> Path:
    """A copy of just what the script reads, so a test can change an input without touching the real files."""
    root = tmp_path / "repo"
    (root / "bench" / "public").mkdir(parents=True)
    for name in ("stats.py", "reproduce.py", "lift-drawn.json"):
        shutil.copy(BENCH / name, root / "bench" / name)
    shutil.copy(BENCH / "public" / "pinned.json", root / "bench" / "public" / "pinned.json")
    shutil.copytree(BENCH / "results", root / "bench" / "results", ignore=shutil.ignore_patterns("history"))
    return root


def snapshot(directory: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in sorted(directory.glob("*.json"))}


def test_offline_twice_is_byte_identical(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    assert re_.main(["--offline", "--out", str(a)]) == 0
    assert re_.main(["--offline", "--out", str(b)]) == 0
    first, second = snapshot(a), snapshot(b)
    assert first and first == second
    assert re_.main(["--offline", "--out", str(a)]) == 0  # over its own earlier output
    assert snapshot(a) == first


def test_offline_covers_every_committed_result_and_the_lift_draw(tmp_path):
    re_.main(["--offline", "--out", str(tmp_path)])
    names = {p.name for p in tmp_path.glob("*.json")}
    committed = {p.name for p in (BENCH / "results").glob("*.json")}
    assert committed <= names
    assert {"lift-drawn.json", "b5-reproduce.json", "manifest.json"} <= names
    b1 = json.loads((tmp_path / "b1-hash.json").read_text("utf-8"))
    ps = b1["datasets"]["parashoot"]
    assert ps["recall_at_5"]["n"] == ps["n_questions"] and 0 < ps["recall_at_5"]["k"] <= ps["n_questions"]
    lo, hi = ps["recall_at_5"]["wilson95"]
    assert lo < ps["recall_at_5"]["rate"] < hi
    assert all(d["consistency"]["all"] for d in b1["datasets"].values())


def test_manifest_lists_every_file_with_command_commit_and_hashes(tmp_path):
    re_.main(["--offline", "--out", str(tmp_path)])
    manifest = json.loads((tmp_path / "manifest.json").read_text("utf-8"))
    assert manifest["mode"] == "offline" and manifest["commit"]
    listed = {e["file"] for e in manifest["files"]}
    assert listed == {p.name for p in tmp_path.glob("*.json")} - {"manifest.json"}
    for e in manifest["files"]:
        assert e["command"].startswith(("python ", "not rebuildable")) and e["inputs"], e["file"]
        assert re_.sha256_file(tmp_path / e["file"]) == e["sha256"]
        for inp in e["inputs"]:
            assert re_.sha256_file(REPO / inp["path"]) == inp["sha256"]
    assert re_.verify(REPO, tmp_path) == []


def test_the_two_throughput_files_and_the_quantization_check_have_their_own_commands(tmp_path):
    re_.main(["--offline", "--out", str(tmp_path)])
    by_name = {e["file"]: e["command"] for e in json.loads((tmp_path / "manifest.json").read_text("utf-8"))["files"]}
    batched = by_name["throughput-local.json"]
    kept = by_name["throughput-local-one-file-at-a-time.json"]
    assert batched == "python bench/throughput.py --embedder local" and kept != batched
    assert kept.startswith("not rebuildable") and "before" in kept
    assert by_name["quantization-check.json"] == "python bench/quantization_check.py --pages 48 --arguana"


def test_the_command_is_normalised_when_the_interpreter_lives_under_the_repository(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    venv_python = repo / ".venv" / "bin" / "python"
    monkeypatch.setattr(sys, "executable", str(venv_python))
    cmd = [str(venv_python), str(repo / "bench" / "reproduce.py"), "--embedder", "hash", "--quick"]
    assert re_.normalise_command(cmd, repo) == "python bench/reproduce.py --embedder hash --quick"
    elsewhere = [str(tmp_path / "other" / "python"), str(repo / "bench" / "reproduce.py")]
    monkeypatch.setattr(sys, "executable", elsewhere[0])
    assert re_.normalise_command(elsewhere, repo) == "python bench/reproduce.py"


def test_verify_names_a_changed_evidence_file_a_missing_one_and_an_unlisted_one(tmp_path):
    re_.main(["--offline", "--out", str(tmp_path)])
    (tmp_path / "b3-hash.json").write_bytes((tmp_path / "b3-hash.json").read_bytes() + b" ")
    (tmp_path / "b4-no-egress.json").unlink()
    (tmp_path / "extra.json").write_text("{}\n")
    problems = re_.verify(REPO, tmp_path)
    assert any(p.startswith("b3-hash.json: sha256 differs") for p in problems)
    assert any(p.startswith("b4-no-egress.json: missing") for p in problems)
    assert any(p.startswith("extra.json: not listed") for p in problems)
    assert re_.main(["--verify", "--out", str(tmp_path)]) == 1


def test_verify_notices_an_input_that_changed_after_the_manifest_was_written(tmp_path):
    root = mini_repo(tmp_path)
    out = tmp_path / "out"
    assert re_.main(["--offline", "--repo", str(root), "--out", str(out)]) == 0
    assert re_.verify(root, out) == []
    target = root / "bench" / "results" / "b3-hash.json"
    target.write_text(target.read_text("utf-8").replace('"chunks": 3247', '"chunks": 3248'), "utf-8")
    assert re_.verify(root, out) == [
        "b3-hash.json: input bench/results/b3-hash.json changed since the manifest was written"
    ]


def test_a_b1_table_that_disagrees_with_its_ranks_is_flagged_and_fails_the_run(tmp_path):
    root = mini_repo(tmp_path)
    path = root / "bench" / "results" / "b1-hash.json"
    data = json.loads(path.read_text("utf-8"))
    ranks = data["parashoot"]["ranks_of_median_load"]
    first = next(q for q, r in ranks.items() if r == 0)
    ranks[first] = 1  # one more hit than the stored headline says
    path.write_text(json.dumps(data), "utf-8")
    out = tmp_path / "out"
    assert re_.main(["--offline", "--repo", str(root), "--out", str(out)]) == 1
    ps = json.loads((out / "b1-hash.json").read_text("utf-8"))["datasets"]["parashoot"]["consistency"]
    assert ps["recall_at_1_matches_ranks"] is False and ps["recall_at_5_matches_ranks"] is False and ps["all"] is False
    assert json.loads((out / "b5-reproduce.json").read_text("utf-8"))["all_b1_tables_consistent"] is False


def test_check_passes_on_fresh_files_and_fails_when_one_is_stale(tmp_path):
    root = mini_repo(tmp_path)
    out = tmp_path / "out"
    re_.main(["--offline", "--repo", str(root), "--out", str(out)])
    assert re_.main(["--offline", "--check", "--repo", str(root), "--out", str(out)]) == 0
    (out / "b4-no-egress.json").write_text("{}\n")
    assert re_.main(["--offline", "--check", "--repo", str(root), "--out", str(out)]) == 1


def test_the_committed_evidence_is_current():
    """Regenerate docs/evidence (scripts/rebuild_evidence.py --offline) whenever bench/results changes."""
    out = REPO / "docs" / "evidence"
    assert out.is_dir(), "docs/evidence does not exist: run python scripts/rebuild_evidence.py --offline"
    assert re_.main(["--offline", "--check", "--out", str(out)]) == 0
    assert re_.verify(REPO, out) == []


def test_offline_and_quick_exclude_each_other_and_check_needs_offline():
    with pytest.raises(SystemExit):
        re_.main(["--offline", "--quick"])
    with pytest.raises(SystemExit):
        re_.main(["--check"])


def canned_table() -> str:
    rows = [
        reproduce.exact("b1 ds n_questions", 1000, 1000),
        reproduce.within_pp("b1 ds recall_at_5", 0.3, 0.31, reproduce.RECALL_PP),
        reproduce.within_pp("b1 ds recall_at_1", 0.2, 0.30, reproduce.RECALL_PP),
        reproduce.row("b3 1000 index_seconds", 50.0, 61.0, "informational (machine dependent)", True),
    ]
    return reproduce.render(rows)


def test_the_comparison_table_of_reproduce_is_parsed_back_exactly():
    rows = re_.parse_check_table(canned_table())
    assert [r["check"] for r in rows] == [
        "b1 ds n_questions",
        "b1 ds recall_at_5",
        "b1 ds recall_at_1",
        "b3 1000 index_seconds",
    ]
    assert [r["ok"] for r in rows] == [True, True, False, True]
    assert rows[1]["rule"] == f"within {reproduce.RECALL_PP} points"
    assert re_.parse_check_table("nothing was printed") == []


def fake_rebuild(root: Path, monkeypatch, *, returncode=1, table=None):
    """Stand in for `python bench/reproduce.py`: its fresh results are the committed ones, its table is canned."""
    repro = root / "bench" / "data" / "repro"

    def fake(repo, embedder, quick):
        repro.mkdir(parents=True, exist_ok=True)
        for stem in ("b1-hash", "b3-hash", "b4-no-egress"):
            data = json.loads((root / "bench" / "results" / f"{stem}.json").read_text("utf-8"))
            if stem == "b3-hash" and quick:
                data = copy.deepcopy(data)
                data["rows"] = data["rows"][:1]
            (repro / f"{stem}.json").write_text(json.dumps(data), "utf-8")
        cmd = [sys.executable, str(repo / "bench" / "reproduce.py"), "--embedder", embedder] + (
            ["--quick"] if quick else []
        )
        return returncode, canned_table() if table is None else table, cmd

    monkeypatch.setattr(re_, "run_reproduce", fake)


def test_quick_rebuild_writes_next_to_the_data_not_over_the_published_evidence(tmp_path, monkeypatch):
    root = mini_repo(tmp_path)
    fake_rebuild(root, monkeypatch)
    assert re_.main(["--quick", "--repo", str(root)]) == 1  # the exit code of reproduce.py is passed on
    out = root / "bench" / "data" / "evidence-quick"
    assert (out / "manifest.json").is_file() and not (root / "docs" / "evidence").exists()
    manifest = json.loads((out / "manifest.json").read_text("utf-8"))
    assert manifest["mode"] == "quick rebuild"
    by_name = {e["file"]: e for e in manifest["files"]}
    for stem in ("b1-hash", "b3-hash", "b4-no-egress"):
        e = by_name[f"{stem}.json"]
        assert e["rebuilt_in_this_run"] is True
        assert e["command"] == "python bench/reproduce.py --embedder hash --quick"
        assert e["inputs"][0]["path"] == f"bench/data/repro/{stem}.json"
    assert by_name["b1-local.json"]["rebuilt_in_this_run"] is False  # needs the real model: not rebuilt here
    assert len(json.loads((out / "b3-hash.json").read_text("utf-8"))["rows"]) == 1
    b5 = json.loads((out / "b5-reproduce.json").read_text("utf-8"))
    assert b5["mode"] == "quick rebuild" and b5["reproduce_exit_code"] == 1
    assert (b5["checks_total"], b5["checks_within_tolerance"], b5["checks_that_differ"]) == (
        4,
        3,
        ["b1 ds recall_at_1"],
    )
    assert re_.verify(root, out) == []


def test_full_rebuild_writes_the_published_directory(tmp_path, monkeypatch):
    root = mini_repo(tmp_path)
    fake_rebuild(root, monkeypatch, returncode=0)
    assert re_.main(["--repo", str(root)]) == 0
    assert json.loads((root / "docs" / "evidence" / "manifest.json").read_text("utf-8"))["mode"] == "full rebuild"


def test_a_rebuild_that_printed_no_table_writes_nothing_and_fails(tmp_path, monkeypatch):
    root = mini_repo(tmp_path)
    fake_rebuild(root, monkeypatch, returncode=0, table="Traceback: the benchmark crashed\n")
    assert re_.main(["--quick", "--repo", str(root)]) == 1
    assert not (root / "bench" / "data" / "evidence-quick").exists()


def test_stale_fresh_results_are_deleted_before_a_rebuild(tmp_path, monkeypatch):
    root = mini_repo(tmp_path)
    repro = root / "bench" / "data" / "repro"
    repro.mkdir(parents=True)
    (repro / "b1-hash.json").write_text("{}")
    seen = {}

    def fake(repo, embedder, quick):
        seen["left_over"] = (repro / "b1-hash.json").exists()
        return 1, "no table", []

    monkeypatch.setattr(re_, "run_reproduce", fake)
    assert re_.main(["--quick", "--repo", str(root)]) == 1
    assert seen == {"left_over": False}
