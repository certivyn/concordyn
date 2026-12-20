"""Subgroup comparisons.

Each metric has its own denominator (FNR is out of gold positives, FPR out of
gold negatives, precision out of predicted positives, accuracy out of all
records). A group is compared on a metric only when *that* denominator reaches
`min_denominator`. A group of 200 people with 5 eligible patients is too small
for an FNR comparison, however large the group looks.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Optional

from concordyn.engine.rows import Row, group_value, intersection_name
from concordyn.engine.stats import Rounder, newcombe
from concordyn.schemas.report import (
    EquityColumn,
    EquityReport,
    GroupComparison,
    GroupMetric,
    GroupRow,
    MaxGap,
)


def metric_counts(rows: list[Row], metric: str, positive: Optional[str]) -> tuple[int, int]:
    """(numerator, denominator) for one metric over some rows."""
    if metric == "accuracy":
        return sum(1 for r in rows if r.correct), len(rows)
    if metric == "verification":
        return sum(r.verif_k for r in rows), sum(r.verif_n for r in rows)
    assert positive is not None
    if metric in ("fnr", "recall"):
        pos = [r for r in rows if r.y_true == positive]
        missed = sum(1 for r in pos if r.y_pred != positive)
        return (missed if metric == "fnr" else len(pos) - missed), len(pos)
    if metric == "fpr":
        neg = [r for r in rows if r.y_true != positive]
        return sum(1 for r in neg if r.y_pred == positive), len(neg)
    if metric == "precision":
        pp = [r for r in rows if r.y_pred == positive]
        return sum(1 for r in pp if r.y_true == positive), len(pp)
    raise ValueError(f"unknown metric {metric!r}")


def _column_report(
    rows: list[Row],
    columns: list[str],
    metrics: list[str],
    positive: Optional[str],
    min_den: int,
    rnd: Rounder,
    z: float,
) -> EquityColumn:
    groups: dict[str, list[Row]] = defaultdict(list)
    missing = 0
    for r in rows:
        v = group_value(r, columns)
        if v is None:
            missing += 1
        else:
            groups[v].append(r)
    present = [r for r in rows if group_value(r, columns) is not None]

    group_rows: list[GroupRow] = []
    comparisons: list[GroupComparison] = []
    eligible: dict[str, list[tuple[str, int, int]]] = defaultdict(list)

    for g in sorted(groups):
        g_rows = groups[g]
        rest = [r for r in present if group_value(r, columns) != g]
        gm: list[GroupMetric] = []
        for m in metrics:
            k, n = metric_counts(g_rows, m, positive)
            est = rnd.proportion(k, n, z)
            if n < min_den:
                gm.append(GroupMetric(metric=m, estimate=est, compared=False,
                                      reason=f"denominator {n} < {min_den}"))
                continue
            gm.append(GroupMetric(metric=m, estimate=est, compared=True))
            eligible[m].append((g, k, n))
            k2, n2 = metric_counts(rest, m, positive)
            if n2 >= min_den:
                d, lo, hi = newcombe(k, n, k2, n2, z)  # type: ignore[misc]
                comparisons.append(
                    GroupComparison(
                        metric=m,
                        group=g,
                        group_value=rnd(k / n),
                        rest_value=rnd(k2 / n2),
                        difference=rnd(d),
                        ci=rnd.interval(lo, hi),
                        ci_excludes_zero=lo > 0 or hi < 0,
                    )
                )
        group_rows.append(GroupRow(group=g, n=len(g_rows), metrics=gm))

    max_gaps: list[MaxGap] = []
    for m in metrics:
        cands = eligible.get(m, [])
        if len(cands) < 2:
            continue
        # deterministic: highest value first, ties broken by group name; the low
        # group is chosen among the others, so equal rates show a gap of 0
        hi_g = sorted(cands, key=lambda t: (-t[1] / t[2], t[0]))[0]
        lo_g = sorted((c for c in cands if c[0] != hi_g[0]), key=lambda t: (t[1] / t[2], t[0]))[0]
        d, lo, hi = newcombe(hi_g[1], hi_g[2], lo_g[1], lo_g[2], z)  # type: ignore[misc]
        max_gaps.append(
            MaxGap(
                metric=m,
                high_group=hi_g[0],
                high_value=rnd(hi_g[1] / hi_g[2]),
                low_group=lo_g[0],
                low_value=rnd(lo_g[1] / lo_g[2]),
                difference=rnd(d),
                ci=rnd.interval(lo, hi),
                ci_excludes_zero=lo > 0 or hi < 0,
            )
        )

    return EquityColumn(
        column=intersection_name(columns) if len(columns) > 1 else columns[0],
        is_intersection=len(columns) > 1,
        n_missing=missing,
        groups=group_rows,
        comparisons=comparisons,
        max_gaps=max_gaps,
    )


def equity_report(
    rows: list[Row],
    columns: list[str],
    intersections: list[list[str]],
    metrics: list[str],
    positive: Optional[str],
    min_den: int,
    rnd: Rounder,
    z: float,
) -> EquityReport:
    specs = [[c] for c in columns] + [list(i) for i in intersections]
    reports = [_column_report(rows, s, metrics, positive, min_den, rnd, z) for s in specs]
    n_comp = sum(len(c.comparisons) + len(c.max_gaps) for c in reports)
    return EquityReport(metrics=metrics, min_denominator=min_den, n_comparisons=n_comp, columns=reports)
