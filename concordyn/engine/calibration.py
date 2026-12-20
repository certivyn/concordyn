"""Calibration: does stated confidence match how often the agent is right?

Binary tasks use the probability of the positive label against the gold rate
(the usual reliability diagram). Multiclass tasks use confidence in the chosen
label against accuracy.

The report says when the number is not informative: with no wrong answers,
a calibration score of 0 is automatic and proves nothing.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from typing import Optional

from concordyn.engine.rows import Row
from concordyn.engine.stats import Rounder
from concordyn.schemas.report import CalibrationReport, ReliabilityBin, SubgroupCalibration

MAX_BOOTSTRAP_WORK = 50_000_000  # resamples x records


def _pairs(rows: list[Row], task_type: str, positive: Optional[str]) -> list[tuple[float, int]]:
    out: list[tuple[float, int]] = []
    for r in rows:
        if task_type == "binary":
            if r.p_positive is None:
                continue
            out.append((r.p_positive, 1 if r.y_true == positive else 0))
        else:
            if r.confidence is None:
                continue
            out.append((r.confidence, 1 if r.correct else 0))
    return out


def _bin_index(p: float, n_bins: int) -> int:
    return min(int(p * n_bins), n_bins - 1)


def ece(pairs: list[tuple[float, int]], n_bins: int) -> float:
    sums_p: dict[int, list[float]] = defaultdict(list)
    sums_y: dict[int, int] = defaultdict(int)
    for p, y in pairs:
        b = _bin_index(p, n_bins)
        sums_p[b].append(p)
        sums_y[b] += y
    n = len(pairs)
    terms = []
    for b, ps in sums_p.items():
        nb = len(ps)
        terms.append(nb / n * abs(math.fsum(ps) / nb - sums_y[b] / nb))
    return math.fsum(terms)


def calibration_report(
    rows: list[Row],
    task_type: str,
    positive: Optional[str],
    n_bins: int,
    bootstrap: int,
    seed: int,
    ci_level: float,
    subgroup_columns: list[str],
    min_den: int,
    rnd: Rounder,
) -> CalibrationReport:
    pairs = _pairs(rows, task_type, positive)
    basis = "p_positive" if task_type == "binary" else "confidence"
    if not pairs:
        return CalibrationReport(
            available=False,
            notes=["No probabilities or confidence scores were supplied, so calibration was not computed."],
        )

    n = len(pairs)
    notes: list[str] = []
    if n < len(rows):
        notes.append(f"{len(rows) - n} scored records had no probability and were left out of calibration.")

    bins: list[ReliabilityBin] = []
    for b in range(n_bins):
        lo, hi = b / n_bins, (b + 1) / n_bins
        members = [(p, y) for p, y in pairs if _bin_index(p, n_bins) == b]
        if members:
            mp = math.fsum(p for p, _ in members) / len(members)
            obs = sum(y for _, y in members) / len(members)
        else:
            mp = obs = None
        bins.append(ReliabilityBin(bin=b, low=rnd(lo), high=rnd(hi), n=len(members),
                                   mean_predicted=rnd(mp), observed_rate=rnd(obs)))

    value = ece(pairs, n_bins)
    brier = math.fsum((p - y) ** 2 for p, y in pairs) / n

    ci = None
    if bootstrap > 0:
        b_eff = min(bootstrap, max(100, MAX_BOOTSTRAP_WORK // n))
        if b_eff < bootstrap:
            notes.append(f"Bootstrap reduced to {b_eff} resamples to keep run time reasonable.")
        rng = random.Random(seed)
        stats = []
        for _ in range(b_eff):
            sample = [pairs[rng.randrange(n)] for _ in range(n)]
            stats.append(ece(sample, n_bins))
        stats.sort()
        alpha = (1.0 - ci_level) / 2.0
        lo_i = int(math.floor(alpha * (b_eff - 1)))
        hi_i = int(math.ceil((1.0 - alpha) * (b_eff - 1)))
        ci = rnd.interval(stats[lo_i], stats[hi_i])

    distinct = len({p for p, _ in pairs})
    n_wrong = sum(1 for r in rows if not r.correct)
    informative = n >= 100 and n_wrong > 0
    if n_wrong == 0:
        notes.append(
            "No wrong answers: any recalibration would map every prediction to 0 or 1, "
            "so a low calibration error here says little about the agent's confidence."
        )
    if distinct <= 5:
        notes.append(
            f"Only {distinct} distinct probability values: this reflects a fixed confidence "
            "schedule rather than a fitted probability model."
        )
    if n < 100:
        notes.append(f"Only {n} records with probabilities: calibration estimates are unstable.")

    by_sub: list[SubgroupCalibration] = []
    for col in subgroup_columns:
        groups: dict[str, list[Row]] = defaultdict(list)
        for r in rows:
            v = r.subgroups.get(col)
            if v is not None:
                groups[v].append(r)
        for g in sorted(groups):
            gp = _pairs(groups[g], task_type, positive)
            if len(gp) >= min_den:
                by_sub.append(SubgroupCalibration(column=col, group=g, n=len(gp), ece=rnd(ece(gp, n_bins))))

    return CalibrationReport(
        available=True,
        basis=basis,
        n=n,
        ece=rnd(value),
        ece_ci=ci,
        brier=rnd(brier),
        n_distinct_probabilities=distinct,
        informative=informative,
        bins=bins,
        by_subgroup=by_sub,
        notes=notes,
    )
