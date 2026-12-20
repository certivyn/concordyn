"""Interval methods checked against published reference values."""

import pytest

from concordyn.engine.stats import newcombe, wilson, z_for

Z = z_for(0.95)


def test_z_value():
    assert Z == pytest.approx(1.959964, abs=1e-6)


@pytest.mark.parametrize(
    "k,n,low,high",
    [
        # Newcombe (1998), Statistics in Medicine 17:857-872, Table I (method 3, Wilson score)
        (81, 263, 0.2553, 0.3662),
        (15, 148, 0.0624, 0.1605),
        (0, 20, 0.0, 0.1611),
        (1, 29, 0.0061, 0.1718),
    ],
)
def test_wilson_matches_newcombe_1998(k, n, low, high):
    lo, hi = wilson(k, n, Z)
    assert lo == pytest.approx(low, abs=1e-4)
    assert hi == pytest.approx(high, abs=1e-4)


@pytest.mark.parametrize(
    "k1,n1,k2,n2,low,high",
    [
        # Newcombe (1998), Statistics in Medicine 17:873-890, Table II examples, method 10
        # (hybrid score). Values cross-checked against statsmodels
        # confint_proportions_2indep(method="newcomb").
        (56, 70, 48, 80, 0.0524, 0.3339),
        (9, 10, 3, 10, 0.1705, 0.8090),
        (6, 7, 2, 7, 0.0582, 0.8062),
        (5, 56, 0, 29, -0.0381, 0.1926),
        (0, 10, 0, 20, -0.1611, 0.2775),
        (10, 10, 0, 20, 0.6791, 1.0),
    ],
)
def test_newcombe_hybrid_score(k1, n1, k2, n2, low, high):
    d, lo, hi = newcombe(k1, n1, k2, n2, Z)
    assert d == pytest.approx(k1 / n1 - k2 / n2)
    assert lo == pytest.approx(low, abs=1e-4)
    assert hi == pytest.approx(high, abs=1e-4)


def test_empty_denominator_gives_none():
    assert wilson(0, 0, Z) is None
    assert newcombe(1, 2, 0, 0, Z) is None
