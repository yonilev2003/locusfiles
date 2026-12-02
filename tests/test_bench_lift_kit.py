"""The Lift kit, part 1 (bench/lift_kit.py): drawing, prompts and running, with a stub script as the assistant."""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import lift_kit  # noqa: E402

STUB = """\
import sys
print("argv count:", len(sys.argv) - 1)
print("prompt:", sys.argv[1])
print("root:", sys.argv[2])
print("SOURCES: some/dir/a.pdf; b.pdf")
"""


needs_posix = pytest.mark.skipif(sys.platform == "win32", reason="the kit splits --cmd with POSIX quoting")


@pytest.fixture
def stub(tmp_path: Path) -> str:
    path = tmp_path / "stub.py"
    path.write_text(STUB, encoding="utf-8")
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(path))} {{prompt}} {{root}}"


# --- drawing ---------------------------------------------------------------------------------------------------------


def test_draw_is_pinned_independent_of_order_and_depends_on_the_seed():
    ids = ["a", "b", "c", "d", "e", "f"]
    assert lift_kit.draw_ids(ids, 20261201, 3) == ["a", "f", "c"]  # literal: a change of method must be deliberate
    assert lift_kit.draw_ids(list(reversed(ids)), 20261201, 3) == ["a", "f", "c"]
    assert lift_kit.draw_ids(ids, 1, 3) != lift_kit.draw_ids(ids, 20261201, 3)
    assert len(lift_kit.draw_ids([str(i) for i in range(100)])) == lift_kit.PER_DATASET


def test_committed_draw_has_ids_and_the_seed_only():
    drawn = json.loads(lift_kit.DRAWN.read_text("utf-8"))
    assert drawn["seed"] == lift_kit.SEED
    assert set(drawn["datasets"]) == {"financebench", "parashoot"}
    for name, d in drawn["datasets"].items():
        assert len(d["ids"]) == len(set(d["ids"])) == lift_kit.PER_DATASET, name
        assert set(d) == {"data_sha256", "questions_in_dataset", "ids"}  # no question text, no answers
    text = lift_kit.DRAWN.read_text("utf-8")
    assert not any("\u0590" <= ch <= "\u05ff" for ch in text), "dataset text must not be committed"


# --- prompts and sources ---------------------------------------------------------------------------------------------


def test_arms_a_and_b_get_the_same_prompt_and_c_is_told_it_has_no_tools():
    q = "What was the revenue?"
    a, b, c = (lift_kit.build_prompt(arm, q) for arm in ("locus", "files", "bare"))
    assert a == b and a.startswith(q) and "SOURCES:" in a
    assert "locus" not in a.lower()  # arm A is not told to use Locus
    assert c.startswith(q) and "no tools" in c and c != a
    with pytest.raises(ValueError):
        lift_kit.build_prompt("D", q)


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("It was 5.\nSOURCES: a.pdf; dir/b.txt", ["a.pdf", "dir/b.txt"]),
        ("x\nsources: `a.pdf`;'b.pdf'  \n", ["a.pdf", "b.pdf"]),
        ("x\nSOURCES: none", []),
        ("no citation line at all", []),
        ("SOURCES: old.pdf\nmore text\nSOURCES: new.pdf", ["new.pdf"]),
    ],
)
def test_parse_sources(answer, expected):
    assert lift_kit.parse_sources(answer) == expected


# --- running ---------------------------------------------------------------------------------------------------------


@needs_posix
def test_the_prompt_is_one_argument_and_never_reaches_a_shell(stub, tmp_path):
    nasty = "x\"; echo INJECTED; $(touch /tmp/should-not-exist) {root} 'quote'"
    rec = lift_kit.run_one(stub, nasty, "/the/root", timeout=60)
    assert rec["returncode"] == 0
    assert "argv count: 2" in rec["stdout"]
    assert f"prompt: {nasty}" in rec["stdout"]  # a literal {root} inside the question is not substituted
    assert "root: /the/root" in rec["stdout"]
    assert rec["sources"] == ["some/dir/a.pdf", "b.pdf"]
    assert not Path("/tmp/should-not-exist").exists()


def test_a_command_without_a_prompt_placeholder_is_refused():
    with pytest.raises(SystemExit):
        lift_kit.run_one("echo hello", "q", "/r", timeout=5)


@needs_posix
def test_failures_and_timeouts_are_recorded_not_raised(tmp_path):
    fail = lift_kit.run_one(f"{shlex.quote(sys.executable)} -c 'import sys; sys.exit(3)' {{prompt}}", "q", "/r", 30)
    assert fail["returncode"] == 3
    slow = lift_kit.run_one(f"{shlex.quote(sys.executable)} -c 'import time; time.sleep(30)' {{prompt}}", "q", "/r", 1)
    assert slow["returncode"] == -1 and slow["stderr"] == "timeout"


class Q:
    def __init__(self, id: str, text: str = "question?"):
        self.id, self.text = id, text


@needs_posix
def test_a_run_can_be_resumed_and_adds_nothing_twice(stub, tmp_path):
    out = tmp_path / "runs.jsonl"
    qs = [Q("q1"), Q("q2")]
    assert lift_kit.run_arm("ds", qs, "locus", stub, "/r", out, 60) == 2
    assert lift_kit.run_arm("ds", qs, "locus", stub, "/r", out, 60) == 0
    assert lift_kit.run_arm("ds", qs + [Q("q3")], "locus", stub, "/r", out, 60) == 1
    assert lift_kit.run_arm("ds", qs, "files", stub, "/r", out, 60) == 2  # another arm is another run
    assert len(lift_kit.load_runs(out)) == 5
