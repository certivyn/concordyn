"""Gold-label agreement: how much do the annotators agree with each other?

Concordyn cannot check gold labels against the truth, but when several people
labelled the same records it can show how solid the gold is, and how much the
agent's score depends on records the annotators disputed.
"""

from __future__ import annotations

import math
from collections import Counter
from typing import Optional

from concordyn.engine.classification import binary_metrics, multiclass_metrics
from concordyn.engine.rows import Row
from concordyn.engine.stats import Rounder
from concordyn.schemas.records import EvalRecord
from concordyn.schemas.report import GoldAgreementReport


def fleiss_kappa(items: list[list[str]]) -> Optional[float]:
    """Fleiss' kappa, generalised to a varying number of raters per item."""
    usable = [a for a in items if len(a) >= 2]
    if not usable:
        return None
    p_items = []
    totals: Counter[str] = Counter()
    n_ratings = 0
    for a in usable:
        m = len(a)
        c = Counter(a)
        p_items.append(math.fsum(v * (v - 1) for v in c.values()) / (m * (m - 1)))
        totals.update(c)
        n_ratings += m
    p_bar = math.fsum(p_items) / len(p_items)
    p_e = math.fsum((v / n_ratings) ** 2 for v in totals.values())
    if p_e >= 1.0:
        return None
    return (p_bar - p_e) / (1.0 - p_e)


def mean_pairwise_agreement(items: list[list[str]]) -> Optional[float]:
    vals = []
    for a in items:
        m = len(a)
        if m < 2:
            continue
        c = Counter(a)
        vals.append(math.fsum(v * (v - 1) for v in c.values()) / (m * (m - 1)))
    return None if not vals else math.fsum(vals) / len(vals)


def agreement_report(
    records: list[EvalRecord],
    rows: list[Row],
    task_type: str,
    positive: Optional[str],
    rnd: Rounder,
    z: float,
) -> GoldAgreementReport:
    annotated = [r for r in records if r.gold is not None and r.gold.annotations and len(r.gold.annotations) >= 2]
    if not annotated:
        return GoldAgreementReport(
            available=False,
            notes=["No records carry two or more annotator labels, so gold-label agreement was not measured."],
        )
    items = [list(r.gold.annotations) for r in annotated]  # type: ignore[union-attr,arg-type]
    unanimous_ids: set[str] = set()
    non_unanimous = 0
    differs = 0
    for r in annotated:
        anns = r.gold.annotations  # type: ignore[union-attr]
        c = Counter(anns)
        if len(c) == 1:
            unanimous_ids.add(r.record_id)
        else:
            non_unanimous += 1
        top = c.most_common()
        strict_majority = top[0][1] > len(anns) / 2
        if strict_majority and top[0][0] != r.gold.label:  # type: ignore[union-attr]
            differs += 1

    notes: list[str] = []
    unanimous_metrics = None
    if non_unanimous > 0:
        sub = [row for row in rows if row.record_id in unanimous_ids]
        if sub:
            yt = [x.y_true for x in sub]
            yp = [x.y_pred for x in sub]
            unanimous_metrics = (
                binary_metrics(yt, yp, positive, rnd, z)  # type: ignore[arg-type]
                if task_type == "binary"
                else multiclass_metrics(yt, yp, rnd, z)
            )
            notes.append(
                "unanimous_only repeats the overall metrics on records where every annotator agreed. "
                "A large difference from the overall numbers means the score depends on disputed labels."
            )
    if len(annotated) < len(records):
        notes.append(f"{len(records) - len(annotated)} records have fewer than two annotations and are not in the agreement figures.")
    return GoldAgreementReport(
        available=True,
        n_records_with_annotations=len(annotated),
        mean_pairwise_agreement=rnd(mean_pairwise_agreement(items)),
        fleiss_kappa=rnd(fleiss_kappa(items)),
        n_non_unanimous=non_unanimous,
        n_gold_differs_from_majority=differs,
        unanimous_only=unanimous_metrics,
        notes=notes,
    )
