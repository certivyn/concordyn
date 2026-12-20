"""Small, deterministic statistics helpers (standard library only).

Plain Python floats and math.fsum give the same results on every operating
system, which is why the core engine avoids NumPy.
"""

from __future__ import annotations

import math
from statistics import NormalDist
from typing import Optional

from concordyn.schemas.report import Interval, Proportion


def z_for(level: float) -> float:
    return NormalDist().inv_cdf(1.0 - (1.0 - level) / 2.0)


def wilson(k: int, n: int, z: float) -> Optional[tuple[float, float]]:
    """Wilson score interval for k successes out of n."""
    if n <= 0:
        return None
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    centre = (p + z2 / (2.0 * n)) / denom
    half = z * math.sqrt(p * (1.0 - p) / n + z2 / (4.0 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def newcombe(k1: int, n1: int, k2: int, n2: int, z: float) -> Optional[tuple[float, float, float]]:
    """Difference p1 - p2 with Newcombe's hybrid score interval (method 10).

    Built from two Wilson intervals, it behaves well with small counts and
    rates near 0 or 1, where the usual Wald interval fails.
    """
    w1, w2 = wilson(k1, n1, z), wilson(k2, n2, z)
    if w1 is None or w2 is None:
        return None
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = w1
    l2, u2 = w2
    d = p1 - p2
    low = d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    high = d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return d, max(-1.0, low), min(1.0, high)


class Rounder:
    """Rounds every reported float to a fixed number of decimals."""

    def __init__(self, decimals: int):
        self.decimals = decimals

    def __call__(self, x: Optional[float]) -> Optional[float]:
        if x is None:
            return None
        r = round(float(x), self.decimals)
        return 0.0 if r == 0 else r  # no "-0.0"

    def interval(self, low: float, high: float) -> Interval:
        return Interval(low=self(low), high=self(high))

    def proportion(self, k: int, n: int, z: Optional[float]) -> Proportion:
        if n <= 0:
            return Proportion(value=None, numerator=k, denominator=n, ci=None)
        ci = None
        if z is not None:
            lo, hi = wilson(k, n, z)  # type: ignore[misc]
            ci = self.interval(lo, hi)
        return Proportion(value=self(k / n), numerator=k, denominator=n, ci=ci)


def safe_div(a: float, b: float) -> Optional[float]:
    return None if b == 0 else a / b


def mean(values: list[float]) -> Optional[float]:
    return None if not values else math.fsum(values) / len(values)
