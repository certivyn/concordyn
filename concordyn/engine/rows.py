"""The scored view of a record: gold and prediction resolved to plain values."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from concordyn.schemas.records import EvalRecord

INTERSECTION_SEP = " × "
VALUE_SEP = " | "


@dataclass(frozen=True)
class Row:
    record_id: str
    y_true: str
    y_pred: str
    p_positive: Optional[float]  # binary only; explicit or derived from confidence
    confidence: Optional[float]  # confidence in the predicted label; explicit or derived
    subgroups: dict[str, Optional[str]] = field(default_factory=dict)
    verif_k: int = 0  # verified consequential steps (schema 1.1 trajectories)
    verif_n: int = 0  # consequential steps covered by a verification rule

    @property
    def correct(self) -> bool:
        return self.y_true == self.y_pred


def resolve_row(rec: EvalRecord, task_type: str, positive: Optional[str],
                verification: Optional[tuple[int, int]] = None) -> Row:
    assert rec.final_output is not None and rec.gold is not None
    pred = rec.final_output
    p_pos = pred.p_positive
    conf = pred.confidence
    if task_type == "binary" and positive is not None:
        predicted_positive = pred.label == positive
        if p_pos is None and conf is not None:
            p_pos = conf if predicted_positive else 1.0 - conf
        if conf is None and p_pos is not None:
            conf = p_pos if predicted_positive else 1.0 - p_pos
    return Row(
        record_id=rec.record_id,
        y_true=rec.gold.label,
        y_pred=pred.label,
        p_positive=p_pos if task_type == "binary" else None,
        confidence=conf,
        subgroups=dict(rec.subgroup_fields),
        verif_k=verification[0] if verification else 0,
        verif_n=verification[1] if verification else 0,
    )


def intersection_name(columns: list[str]) -> str:
    return INTERSECTION_SEP.join(columns)


def group_value(row: Row, columns: list[str]) -> Optional[str]:
    """Value of a single column or an intersection; None if any part is missing."""
    parts = []
    for c in columns:
        v = row.subgroups.get(c)
        if v is None:
            return None
        parts.append(v)
    return VALUE_SEP.join(parts)
