"""Evaluation settings."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

EquityMetric = Literal["fnr", "fpr", "recall", "precision", "accuracy", "verification"]


class EvalConfig(BaseModel):
    """How to score a set of records. Every field has a safe default."""

    model_config = ConfigDict(extra="forbid")

    task_type: Literal["binary", "multiclass"] = "binary"
    positive_label: Optional[str] = Field(
        default=None,
        description="Required for binary tasks: the label that counts as 'positive' (e.g. 'eligible').",
    )

    subgroup_columns: Optional[list[str]] = Field(
        default=None,
        description="Subgroup columns to analyse. None = every column found in the records.",
    )
    intersections: list[list[str]] = Field(
        default_factory=list,
        description="Pairs (or larger sets) of columns to combine, e.g. [['sex', 'race_ethnicity']].",
    )
    equity_metrics: Optional[list[EquityMetric]] = Field(
        default=None,
        description="Metrics compared across subgroups. Default: fnr, fpr, accuracy (binary); accuracy (multiclass).",
    )
    min_denominator: int = Field(
        default=30,
        ge=1,
        description=(
            "A subgroup is only compared on a metric when that metric's own denominator "
            "reaches this count (e.g. FNR needs this many gold-positive records in the group)."
        ),
    )

    ci_level: float = Field(default=0.95, gt=0.5, lt=1.0)
    calibration_bins: int = Field(default=10, ge=2, le=100)
    calibration_bootstrap: int = Field(
        default=1000, ge=0, le=20000, description="Bootstrap resamples for the ECE interval (0 = off)."
    )
    bootstrap_seed: int = 20261219

    silent_failure_threshold: float = Field(
        default=0.8,
        ge=0.5,
        le=1.0,
        description="A wrong answer given with at least this confidence counts as a silent failure.",
    )
    fact_abs_tolerance: float = Field(
        default=0.0,
        ge=0.0,
        description="Schema 1.1: numbers stated by the agent match a gold fact when within this distance (0 = exact).",
    )
    max_listed_records: int = Field(default=50, ge=0, le=10000)
    decimals: int = Field(default=6, ge=2, le=12)

    @model_validator(mode="after")
    def _check(self) -> "EvalConfig":
        for combo in self.intersections:
            if len(combo) < 2:
                raise ValueError("each intersection needs at least two columns")
            if len(set(combo)) != len(combo):
                raise ValueError("an intersection lists the same column twice")
        return self

    def resolved_equity_metrics(self, has_verification: bool = False) -> list[str]:
        """Metrics to compare across subgroups. `verification` is added by default when
        trajectories carry verification rules."""
        if self.equity_metrics:
            if self.task_type == "multiclass":
                bad = [m for m in self.equity_metrics if m not in ("accuracy", "verification")]
                if bad:
                    raise ValueError(
                        f"equity metrics {bad} need a binary task; multiclass supports 'accuracy' and 'verification'"
                    )
            return list(self.equity_metrics)
        base = ["fnr", "fpr", "accuracy"] if self.task_type == "binary" else ["accuracy"]
        return base + (["verification"] if has_verification else [])
