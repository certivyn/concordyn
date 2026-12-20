"""Overall agreement metrics: accuracy, precision, recall, F1, FNR, FPR."""

from __future__ import annotations

import math
from typing import Optional

from concordyn.engine.stats import Rounder, safe_div
from concordyn.schemas.report import ClassificationMetrics, ClassMetrics


def binary_counts(y_true: list[str], y_pred: list[str], positive: str) -> tuple[int, int, int, int]:
    tp = fp = tn = fn = 0
    for t, p in zip(y_true, y_pred):
        if p == positive:
            if t == positive:
                tp += 1
            else:
                fp += 1
        else:
            if t == positive:
                fn += 1
            else:
                tn += 1
    return tp, fp, tn, fn


def binary_metrics(
    y_true: list[str], y_pred: list[str], positive: str, rnd: Rounder, z: Optional[float]
) -> ClassificationMetrics:
    tp, fp, tn, fn = binary_counts(y_true, y_pred, positive)
    n = tp + fp + tn + fn
    f1 = safe_div(2 * tp, 2 * tp + fp + fn)
    return ClassificationMetrics(
        n=n,
        accuracy=rnd.proportion(tp + tn, n, z),
        positive_label=positive,
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        precision=rnd.proportion(tp, tp + fp, z),
        recall=rnd.proportion(tp, tp + fn, z),
        f1=rnd(f1),
        fnr=rnd.proportion(fn, tp + fn, z),
        fpr=rnd.proportion(fp, fp + tn, z),
    )


def multiclass_metrics(
    y_true: list[str], y_pred: list[str], rnd: Rounder, z: Optional[float]
) -> ClassificationMetrics:
    """Macro averages treat an undefined per-class value as 0 (same as scikit-learn's zero_division=0)."""
    n = len(y_true)
    correct = sum(1 for t, p in zip(y_true, y_pred) if t == p)
    labels = sorted(set(y_true) | set(y_pred))
    per_class: list[ClassMetrics] = []
    ps: list[float] = []
    rs: list[float] = []
    f1s: list[float] = []
    for label in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == label and p == label)
        pred_n = sum(1 for p in y_pred if p == label)
        true_n = sum(1 for t in y_true if t == label)
        prec = safe_div(tp, pred_n)
        rec = safe_div(tp, true_n)
        f1 = safe_div(2 * tp, pred_n + true_n)
        per_class.append(
            ClassMetrics(label=label, support=true_n, precision=rnd(prec), recall=rnd(rec), f1=rnd(f1))
        )
        ps.append(prec or 0.0)
        rs.append(rec or 0.0)
        f1s.append(f1 or 0.0)
    k = len(labels)
    return ClassificationMetrics(
        n=n,
        accuracy=rnd.proportion(correct, n, z),
        macro_precision=rnd(math.fsum(ps) / k) if k else None,
        macro_recall=rnd(math.fsum(rs) / k) if k else None,
        macro_f1=rnd(math.fsum(f1s) / k) if k else None,
        per_class=per_class,
    )
