"""Small statistics for the benchmarks. Standard library only; every random choice takes an explicit seed."""

from __future__ import annotations

import math
import random


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a proportion k/n (95% by default). (0, 0) when n is 0."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


def exact_mcnemar_p(only_a: int, only_b: int) -> float:
    """Two-sided exact p-value for paired binary outcomes: only_a questions passed by A alone, only_b by B alone.
    Under "no difference" each discordant pair is a fair coin. 1.0 when there are no discordant pairs."""
    n = only_a + only_b
    if n == 0:
        return 1.0
    lo = min(only_a, only_b)
    tail = sum(math.comb(n, i) for i in range(lo + 1)) / 2**n
    return min(1.0, 2 * tail)


def paired_difference(a: list[bool], b: list[bool], seed: int, resamples: int = 10_000) -> dict:
    """Pass-rate difference A minus B over the same questions, with a 95% percentile-bootstrap interval (resampling
    questions, `seed` fixed) and the exact McNemar p-value. Always returns numbers, including an interval that
    contains zero. With no questions every field is 0."""
    if len(a) != len(b):
        raise ValueError("paired outcomes need the same questions in the same order")
    n = len(a)
    only_a = sum(1 for x, y in zip(a, b, strict=True) if x and not y)
    only_b = sum(1 for x, y in zip(a, b, strict=True) if y and not x)
    out = {
        "n": n,
        "both": sum(1 for x, y in zip(a, b, strict=True) if x and y),
        "only_a": only_a,
        "only_b": only_b,
        "neither": sum(1 for x, y in zip(a, b, strict=True) if not x and not y),
        "difference": (only_a - only_b) / n if n else 0.0,
        "ci_low": 0.0,
        "ci_high": 0.0,
        "p_exact": exact_mcnemar_p(only_a, only_b),
        "method": f"percentile bootstrap, {resamples} resamples of questions, seed {seed}; exact McNemar p-value",
    }
    if n:
        rng = random.Random(seed)
        diffs = sorted(sum(a[i] - b[i] for i in (rng.randrange(n) for _ in range(n))) / n for _ in range(resamples))
        out["ci_low"] = diffs[int(0.025 * resamples)]
        out["ci_high"] = diffs[int(0.975 * resamples) - 1]
    return out
