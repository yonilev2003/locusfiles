"""The Lift kit, part 2 (bench/lift_score.py): blind judge items and scoring on canned data; every expected number was
worked out by hand."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import lift_score  # noqa: E402

# --- blind items -----------------------------------------------------------------------------------------------------


def _run(dataset, qid, arm, sources=(), answer="an answer"):
    return {
        "dataset": dataset,
        "id": qid,
        "arm": arm,
        "answer": answer,
        "stdout": answer + " [transcript]",
        "sources": list(sources),
    }


def test_judge_items_carry_no_arm_and_are_shuffled_the_same_way_every_time():
    runs = [_run("ds", f"q{i}", arm) for i in range(4) for arm in "ABC"]
    texts = {("ds", f"q{i}"): (f"text {i}", f"fact {i}") for i in range(4)}
    items, mapping = lift_score.build_items(runs, texts)
    again, _ = lift_score.build_items(list(reversed(runs)), texts)
    assert [i["id"] for i in items] == [f"j{n:03d}" for n in range(1, 13)]
    assert [i["question"] for i in items] == [i["question"] for i in again]
    for item in items:
        assert not {"arm", "dataset", "sources"} & set(item)
        assert ("note" in item) == (mapping[item["id"]]["arm"] == "C")
    assert sorted((m["id"], m["arm"]) for m in mapping.values()) == sorted((r["id"], r["arm"]) for r in runs)
    arms_in_order = [mapping[i["id"]]["arm"] for i in items]
    assert arms_in_order != sorted(arms_in_order), "items must not be grouped by arm"


# --- scoring ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sources", "expected", "ok"),
    [
        (["x/y/a.pdf"], "a.pdf", True),
        (["a.pdf"], "pdfs/a.pdf", True),
        (["C:\\docs\\a.pdf"], "a.pdf", True),
        (["b.pdf", "a.pdf"], "a.pdf", True),
        (["b.pdf"], "a.pdf", False),
        (["a.pdf.bak"], "a.pdf", False),
        ([], "a.pdf", False),
    ],
)
def test_cites_expected(sources, expected, ok):
    assert lift_score.cites_expected(sources, expected) is ok


def _canned():
    """Six questions. C passes q1 only, so five are compared. A passes q2, q3, q4 (q5 cites the wrong file, q6 fails):
    3 of 5. B passes q2 only: 1 of 5. Only A: q3, q4; only B: none. Difference +0.4, exact p = 2 * 1/4 = 0.5."""
    ids = [f"q{i}" for i in range(1, 7)]
    expected = {("ds", i): f"{i}.pdf" for i in ids}
    runs, judged = [], {}

    def add(arm, qid, passed, cites=None, cause=None):
        runs.append(_run("ds", qid, arm, sources=[cites or f"{qid}.pdf"]))
        judged[("ds", qid, arm)] = {"pass": passed, **({"cause": cause} if cause else {})}

    for i in ids:
        add("C", i, i == "q1")
    for i, ok in {"q1": True, "q2": True, "q3": True, "q4": True, "q5": True, "q6": False}.items():
        add("A", i, ok, cites="wrong.pdf" if i == "q5" else None, cause="b" if i == "q6" else None)
    for i, ok in {"q1": True, "q2": True, "q3": False, "q4": False, "q5": False, "q6": False}.items():
        add("B", i, ok, cause={"q3": "c", "q4": "a", "q6": "b"}.get(i))
    return {"ds": ids}, expected, runs, judged


def test_score_on_canned_data_matches_the_hand_computation():
    drawn, expected, runs, judged = _canned()
    res = lift_score.score(drawn, expected, runs, judged)
    d = res["datasets"]["ds"]
    assert d["general_knowledge_c_passes"]["k"] == 1 and d["general_knowledge_c_passes"]["ids"] == ["q1"]
    assert d["compared"] == 5
    assert (d["arm_a"]["k"], d["arm_a"]["n"]) == (3, 5)
    assert (d["arm_b"]["k"], d["arm_b"]["n"]) == (1, 5)
    assert d["failure_causes"] == {"A": {"unclassified": 1, "b": 1}, "B": {"c": 1, "a": 1, "unclassified": 1, "b": 1}}
    diff = d["a_minus_b"]
    assert (diff["only_a"], diff["only_b"], diff["both"], diff["neither"]) == (2, 0, 1, 2)
    assert diff["difference"] == pytest.approx(0.4)
    assert diff["p_exact"] == pytest.approx(0.5)
    assert diff["ci_low"] <= 0.4 <= diff["ci_high"]
    assert res["pooled_a_minus_b"]["n"] == 5
    assert "+0.400" in lift_score.markdown(res)


def test_an_incomplete_set_is_refused_unless_asked_for_and_then_counts_as_failures():
    drawn, expected, runs, judged = _canned()
    judged = {k: v for k, v in judged.items() if k != ("ds", "q2", "A")}
    with pytest.raises(ValueError, match="no run or no judgment"):
        lift_score.score(drawn, expected, runs, judged)
    res = lift_score.score(drawn, expected, runs, judged, allow_incomplete=True)
    assert res["missing_counted_as_failures"] == 1
    assert res["datasets"]["ds"]["arm_a"]["k"] == 2
    assert "WARNING" in lift_score.markdown(res)


def test_a_result_that_contains_zero_is_still_reported():
    drawn = {"ds": ["q1", "q2"]}
    expected = {("ds", "q1"): "1.pdf", ("ds", "q2"): "2.pdf"}
    runs, judged = [], {}
    for arm, passes in {"C": (False, False), "A": (True, False), "B": (False, True)}.items():
        for qid, ok in zip(("q1", "q2"), passes, strict=True):
            runs.append(_run("ds", qid, arm, sources=[f"{qid[1]}.pdf"]))
            judged[("ds", qid, arm)] = {"pass": ok}
    d = lift_score.score(drawn, expected, runs, judged)["datasets"]["ds"]["a_minus_b"]
    assert d["difference"] == 0.0 and d["p_exact"] == 1.0 and d["ci_low"] <= 0.0 <= d["ci_high"]
