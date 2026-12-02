"""scripts/gates.py: a deliberately bad patch and a deleted test each fail, and the failure names the gate."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("gates", REPO / "scripts" / "gates.py")
gates = importlib.util.module_from_spec(spec)
sys.modules["gates"] = gates
spec.loader.exec_module(gates)

PROTECTED = [
    ("src/locus/mod.py", "read", "guard.read_refusal", "folder rules apply"),
]


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    (tmp_path / "src" / "locus").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "locus" / "mod.py").write_text(
        "def read(p):\n    if guard.read_refusal(p):\n        return None\n    return open(p).read()\n"
    )
    (tmp_path / "tests" / "test_a.py").write_text(
        "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n\n\n"
        "class TestK:\n    def test_three(self):\n        pass\n"
    )
    (tmp_path / "gates").mkdir()
    (tmp_path / gates.BASELINE).write_text(gates.dump(gates.make_baseline(tmp_path, PROTECTED)))
    return tmp_path


def failures(root: Path, **kw) -> list[tuple[str, str]]:
    return [(g, d) for g, ok, d in gates.run_gates(root, **kw) if not ok]


def test_a_clean_tree_passes_every_gate(tree):
    assert failures(tree) == []


def test_dropping_the_protected_call_fails_the_protected_calls_gate(tree):
    mod = tree / "src" / "locus" / "mod.py"
    mod.write_text(mod.read_text().replace("guard.read_refusal(p)", "False"))
    ((gate, detail),) = failures(tree)
    assert gate == "protected-calls" and "mod.py::read" in detail and "guard.read_refusal" in detail


def test_removing_the_protected_function_fails_the_protected_calls_gate(tree):
    (tree / "src" / "locus" / "mod.py").write_text("def other():\n    pass\n")
    ((gate, detail),) = failures(tree)
    assert gate == "protected-calls" and "is missing" in detail


def test_a_deleted_test_fails_the_tests_not_removed_gate_and_names_it(tree):
    test = tree / "tests" / "test_a.py"
    test.write_text(test.read_text().replace("def test_two():\n    pass\n", ""))
    ((gate, detail),) = failures(tree)
    assert gate == "tests-not-removed" and detail == "tests" + "/test_a.py::test_two"


def test_a_deleted_test_method_and_a_deleted_file_are_caught(tree):
    test = tree / "tests" / "test_a.py"
    test.write_text(test.read_text().replace("    def test_three(self):\n        pass\n", "    pass\n"))
    assert failures(tree) == [("tests-not-removed", "tests" + "/test_a.py::TestK::test_three")]
    test.unlink()
    assert {g for g, _ in failures(tree)} == {"tests-not-removed"}
    assert all("tests" + "/test_a.py" in d for _, d in failures(tree))


def test_an_added_test_passes_and_is_counted(tree):
    (tree / "tests" / "test_b.py").write_text("def test_new():\n    pass\n")
    assert failures(tree) == []
    detail = next(d for g, ok, d in gates.run_gates(tree) if g == "tests-not-removed")
    assert "1 not in the baseline yet" in detail


def test_a_weakened_baseline_is_caught_by_the_expected_hash(tree):
    good = gates.baseline_hash(tree)
    assert failures(tree, expect_hash=good) == []
    (tree / gates.BASELINE).write_text((tree / gates.BASELINE).read_text().replace('"min_calls": 1', '"min_calls": 0'))
    ((gate, detail),) = failures(tree, expect_hash=good)
    assert gate == "baseline-hash" and good in detail


def test_the_command_prints_the_baseline_hash_and_exits_nonzero_on_failure(tree, capsys):
    (tree / "src" / "locus" / "mod.py").write_text("def read(p):\n    return open(p).read()\n")
    assert gates.cmd_check(tree, None) == 1
    out = capsys.readouterr().out
    assert "FAIL protected-calls" in out and f"baseline sha256: {gates.baseline_hash(tree)}" in out


def test_the_real_tree_passes_its_own_baseline():
    assert failures(REPO) == []


def test_the_dump_format_is_stable_json(tree):
    import json

    text = (tree / gates.BASELINE).read_text()
    assert json.loads(text) == gates.make_baseline(tree, PROTECTED)
    assert gates.dump(json.loads(text)) == text
