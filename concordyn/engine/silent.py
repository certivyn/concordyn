"""Silent failures: wrong answers given with high confidence.

These are the errors a confidence-based gate would let through, which is why
they are reported separately from ordinary errors.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Optional

from concordyn.engine.rows import Row
from concordyn.engine.stats import Rounder
from concordyn.schemas.report import SilentFailureReport


def silent_failure_report(
    rows: list[Row],
    task_type: str,
    positive: Optional[str],
    threshold: float,
    subgroup_columns: list[str],
    max_listed: int,
    rnd: Rounder,
    z: float,
) -> SilentFailureReport:
    with_conf = [r for r in rows if r.confidence is not None]
    confident = [r for r in with_conf if r.confidence >= threshold]  # type: ignore[operator]
    silent = [r for r in confident if not r.correct]

    by_kind: dict[str, int] = {}
    if task_type == "binary":
        by_kind["false_positive"] = sum(1 for r in silent if r.y_pred == positive)
        by_kind["false_negative"] = sum(1 for r in silent if r.y_pred != positive)
    else:
        by_kind["wrong_label"] = len(silent)

    by_sub: dict[str, dict[str, int]] = {}
    for col in subgroup_columns:
        counts: dict[str, int] = defaultdict(int)
        for r in silent:
            counts[r.subgroups.get(col) or "(missing)"] += 1
        by_sub[col] = dict(sorted(counts.items()))

    ids = sorted(r.record_id for r in silent)
    return SilentFailureReport(
        threshold=rnd(threshold),
        n_with_confidence=len(with_conf),
        n_confident=len(confident),
        n_silent=len(silent),
        rate_all=rnd.proportion(len(silent), len(rows), z),
        rate_among_confident=rnd.proportion(len(silent), len(confident), z),
        by_kind=by_kind,
        by_subgroup=by_sub,
        record_ids=ids[:max_listed],
        truncated=len(ids) > max_listed,
    )
