"""bench/private_eval.py: the table is right on a tiny folder, nothing about the folder or the questions is printed, and
nothing is written inside the repository. Offline (the deterministic test embedder)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("chromadb")

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import private_eval  # noqa: E402

REPO = BENCH.parent


@pytest.fixture
def setup(tmp_path):
    folder = tmp_path / "notes"
    folder.mkdir()
    (folder / "zebra.md").write_text("zebra stripes camouflage savanna herd " * 8)
    (folder / "pricing.md").write_text("subscription pricing tiers annual discount invoice " * 8)
    (folder / "garden.md").write_text("tomato seedlings compost watering greenhouse " * 8)
    questions = tmp_path / "q.csv"
    questions.write_text(
        "question,expected\n"
        "zebra stripes camouflage savanna herd,zebra.md\n"
        "annual discount subscription pricing tiers,pricing.md\n"
        "tomato seedlings compost greenhouse,garden.md|pricing.md\n"
        "a question about a file that is not there,missing.md\n",
        encoding="utf-8",
    )
    return folder, questions, tmp_path


def run(capsys, *argv):
    code = private_eval.main([*argv, "--embedder", "hash"])
    return code, capsys.readouterr().out


def repo_files() -> set[str]:
    return {str(p.relative_to(REPO)) for p in REPO.rglob("*") if ".git" not in p.parts and p.is_file()}


def test_the_table_counts_hits_and_unindexed_expectations(setup, capsys):
    folder, questions, _ = setup
    code, out = run(capsys, "--folder", str(folder), "--questions", str(questions))
    assert code == 0
    row = out.strip().splitlines()[-1]
    cells = [c.strip() for c in row.strip("|").split("|")]
    assert cells[1:4] == ["3", "4", "3/4"] and cells[-1] == "1"  # 3 files; recall@1 3/4; 1 expected file not indexed
    assert cells[4].startswith("3/4 (0.750;")
    assert "Wilson 95%" in out


def test_nothing_about_the_questions_or_the_files_is_printed(setup, capsys):
    folder, questions, _ = setup
    _, out = run(capsys, "--folder", str(folder), "--questions", str(questions), "--misses")
    for secret in ("zebra", "pricing", "tomato", "garden.md", "missing.md", str(folder)):
        assert secret not in out
    assert "missed rows (1 = first data row): 4" in out


def test_nothing_is_written_inside_the_repository(setup, capsys):
    folder, questions, _ = setup
    before = repo_files()
    run(capsys, "--folder", str(folder), "--questions", str(questions))
    assert repo_files() == before


def test_the_temporary_index_is_deleted_unless_kept(setup, capsys):
    # two different folders: Chroma caches its client per path inside one process, and the script runs once per process
    folder, questions, tmp = setup
    gone, kept = tmp / "work-gone", tmp / "work-kept"
    run(capsys, "--folder", str(folder), "--questions", str(questions), "--workdir", str(gone))
    assert not gone.exists()
    run(capsys, "--folder", str(folder), "--questions", str(questions), "--workdir", str(kept), "--keep")
    assert kept.exists()


def test_a_jsonl_questions_file_works(setup, capsys):
    folder, _, tmp = setup
    path = tmp / "q.jsonl"
    path.write_text(json.dumps({"question": "zebra stripes savanna herd", "expected": "zebra.md"}) + "\n")
    _, out = run(capsys, "--folder", str(folder), "--questions", str(path))
    assert "1/1" in out


@pytest.mark.parametrize("where", ["folder", "questions", "workdir"])
def test_anything_inside_the_repository_is_refused(setup, capsys, where):
    folder, questions, tmp = setup
    args = {"folder": str(folder), "questions": str(questions), "workdir": str(tmp / "w")}
    args[where] = (
        str(REPO / "tests")
        if where == "folder"
        else str(REPO / "README.md")
        if where == "questions"
        else str(REPO / "w")
    )
    with pytest.raises(SystemExit, match="outside this repository|must not end up in git"):
        private_eval.main(
            [
                "--folder",
                args["folder"],
                "--questions",
                args["questions"],
                "--workdir",
                args["workdir"],
                "--embedder",
                "hash",
            ]
        )


def test_a_row_missing_a_value_is_an_error_naming_the_row_only(setup, tmp_path):
    folder, _, tmp = setup
    bad = tmp / "bad.csv"
    bad.write_text("question,expected\nsome private question,\n", encoding="utf-8")
    with pytest.raises(SystemExit) as caught:
        private_eval.main(["--folder", str(folder), "--questions", str(bad), "--embedder", "hash"])
    assert "row 1" in str(caught.value) and "private" not in str(caught.value)


def test_rank_and_summary_arithmetic():
    assert private_eval.rank_of(["a", "b", "c"], ["c", "z"]) == 3
    assert private_eval.rank_of(["a", "b"], ["x"]) == 0
    s = private_eval.summarise([1, 2, 0, 5])
    assert (s["recall_at_1"], s["recall_at_5"], s["mrr_at_5"]) == (1, 3, round((1 + 0.5 + 0.2) / 4, 4))
