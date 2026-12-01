"""bench/stats.py: Wilson interval, exact McNemar p-value, paired bootstrap difference."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parents[1] / "bench"
sys.path.insert(0, str(BENCH))

import stats  # noqa: E402


def test_wilson_known_values():
    assert stats.wilson(0, 0) == (0.0, 0.0)
    lo, hi = stats.wilson(5, 10)
    assert (round(lo, 4), round(hi, 4)) == (0.2366, 0.7634)
    lo, hi = stats.wilson(0, 10)
    assert lo == 0.0 and round(hi, 4) == 0.2775
    lo, hi = stats.wilson(10, 10)
    assert hi == 1.0 and round(lo, 4) == 0.7225


def test_exact_mcnemar():
    assert stats.exact_mcnemar_p(0, 0) == 1.0
    assert stats.exact_mcnemar_p(5, 5) == 1.0
    assert stats.exact_mcnemar_p(10, 0) == pytest.approx(2 / 1024)
    assert stats.exact_mcnemar_p(0, 10) == stats.exact_mcnemar_p(10, 0)


def test_paired_difference_edge_cases():
    same = stats.paired_difference([True, False, True], [True, False, True], seed=1)
    assert (same["difference"], same["ci_low"], same["ci_high"], same["p_exact"]) == (0.0, 0.0, 0.0, 1.0)
    empty = stats.paired_difference([], [], seed=1)
    assert empty["n"] == 0 and empty["difference"] == 0.0
    with pytest.raises(ValueError):
        stats.paired_difference([True], [True, False], seed=1)
    one = stats.paired_difference([True, True, False, False, True], [True, False, True, False, False], seed=7)
    assert one["difference"] == pytest.approx(0.2) and (one["only_a"], one["only_b"]) == (2, 1)
    assert stats.paired_difference([True, False] * 5, [False, True] * 5, seed=7) == stats.paired_difference(
        [True, False] * 5, [False, True] * 5, seed=7
    )  # the seed fixes the interval
