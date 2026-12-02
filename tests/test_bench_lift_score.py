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
    runs = [_run("ds", f"q{i}", arm) for i in range(4) for arm in ("locus", "files", "bare")]
    texts = {("ds", f"q{i}"): (f"text {i}", f"fact {i}") for i in range(4)}
    items, mapping = lift_score.build_items(runs, texts)
    again, _ = lift_score.build_items(list(reversed(runs)), texts)
    assert [i["id"] for i in items] == [f"j{n:03d}" for n in range(1, 13)]
    assert [i["question"] for i in items] == [i["question"] for i in again]
    for item in items:
        assert not {"arm", "dataset", "sources"} & set(item)
        assert ("note" in item) == (mapping[item["id"]]["arm"] == "bare")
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
    """Six questions. `bare` passes q1 only. `locus` passes q1 to q4 (q5 cites the wrong file, q6 fails): 4 of 6.
    `files` passes q1 and q2: 2 of 6. Locus lift on all six: only locus q2, q3, q4, so +3/6 = +0.5, exact p = 0.25.
    Where bare failed (q2 to q6): locus 3 of 5, bare 0: +0.6, p = 0.25. Locus minus files there: only locus q3, q4,
    only files none: +0.4, p = 2 * 1/4 = 0.5."""
    ids = [f"q{i}" for i in range(1, 7)]
    expected = {("ds", i): f"{i}.pdf" for i in ids}
    runs, judged = [], {}

    def add(arm, qid, passed, cites=None, cause=None):
        runs.append(_run("ds", qid, arm, sources=[cites or f"{qid}.pdf"]))
        judged[("ds", qid, arm)] = {"pass": passed, **({"cause": cause} if cause else {})}

    for i in ids:
        add("bare", i, i == "q1")
    for i, ok in {"q1": True, "q2": True, "q3": True, "q4": True, "q5": True, "q6": False}.items():
        add("locus", i, ok, cites="wrong.pdf" if i == "q5" else None, cause="b" if i == "q6" else None)
    for i, ok in {"q1": True, "q2": True, "q3": False, "q4": False, "q5": False, "q6": False}.items():
        add("files", i, ok, cause={"q3": "c", "q4": "a", "q6": "b"}.get(i))
    return {"ds": ids}, expected, runs, judged


def test_score_on_canned_data_matches_the_hand_computation():
    drawn, expected, runs, judged = _canned()
    res = lift_score.score(drawn, expected, runs, judged)
    d = res["datasets"]["ds"]
    assert {arm: (d["arms"][arm]["k"], d["arms"][arm]["n"]) for arm in ("bare", "files", "locus")} == {
        "bare": (1, 6),
        "files": (2, 6),
        "locus": (4, 6),
    }
    assert d["bare_passes"]["ids"] == ["q1"] and d["bare_failures"] == 5
    assert d["failure_causes_where_bare_failed"] == {
        "locus": {"unclassified": 1, "b": 1},
        "files": {"c": 1, "a": 1, "unclassified": 1, "b": 1},
    }
    lift_all = d["locus_minus_bare_all_questions"]
    assert (lift_all["only_a"], lift_all["only_b"], lift_all["both"], lift_all["neither"]) == (3, 0, 1, 2)
    assert lift_all["difference"] == pytest.approx(0.5) and lift_all["p_exact"] == pytest.approx(0.25)
    lift_hard = d["locus_minus_bare_where_bare_failed"]
    assert lift_hard["n"] == 5 and lift_hard["difference"] == pytest.approx(0.6)
    versus = d["locus_minus_files_where_bare_failed"]
    assert (versus["only_a"], versus["only_b"], versus["both"], versus["neither"]) == (2, 0, 1, 2)
    assert versus["difference"] == pytest.approx(0.4) and versus["p_exact"] == pytest.approx(0.5)
    assert versus["ci_low"] <= 0.4 <= versus["ci_high"]
    assert res["pooled"]["locus_minus_bare_all_questions"]["n"] == 6
    text = lift_score.markdown(res)
    assert "+0.500" in text and "+0.600" in text and "+0.400" in text  # all three rows are shown


def test_an_incomplete_set_is_refused_unless_asked_for_and_then_counts_as_failures():
    drawn, expected, runs, judged = _canned()
    judged = {k: v for k, v in judged.items() if k != ("ds", "q2", "locus")}
    with pytest.raises(ValueError, match="no run or no judgment"):
        lift_score.score(drawn, expected, runs, judged)
    res = lift_score.score(drawn, expected, runs, judged, allow_incomplete=True)
    assert res["missing_counted_as_failures"] == 1
    assert res["datasets"]["ds"]["arms"]["locus"]["k"] == 3
    assert "WARNING" in lift_score.markdown(res)


def test_a_result_that_contains_zero_is_still_reported():
    drawn = {"ds": ["q1", "q2"]}
    expected = {("ds", "q1"): "1.pdf", ("ds", "q2"): "2.pdf"}
    runs, judged = [], {}
    for arm, passes in {"bare": (False, False), "locus": (True, False), "files": (False, True)}.items():
        for qid, ok in zip(("q1", "q2"), passes, strict=True):
            runs.append(_run("ds", qid, arm, sources=[f"{qid[1]}.pdf"]))
            judged[("ds", qid, arm)] = {"pass": ok}
    res = lift_score.score(drawn, expected, runs, judged)["datasets"]["ds"]
    d = res["locus_minus_files_where_bare_failed"]  # locus passes q1, files passes q2: no difference, interval spans 0
    assert d["difference"] == 0.0 and d["p_exact"] == 1.0 and d["ci_low"] <= 0.0 <= d["ci_high"]
    assert "+0.000" in lift_score.markdown(lift_score.score(drawn, expected, runs, judged))
