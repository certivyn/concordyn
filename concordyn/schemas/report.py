"""The evaluation report. Every number in it is a plain, rounded value so the
same inputs give byte-identical JSON on any machine."""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

DataOrigin = Literal["synthetic", "deidentified", "institution_synthetic", "hybrid", "unspecified"]

CORE_LIMITATIONS = [
    "Concordyn measures agreement with the supplied gold labels. It does not establish clinical ground truth.",
    "Low-quality or biased gold labels produce misleading results on every metric, including equity and calibration.",
    "Equity results depend on the subgroup fields supplied; groups below the minimum count are reported but not compared, and missing values are never imputed.",
    "Concordyn does not replace clinical validation, regulatory review or human oversight.",
]


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Interval(_Out):
    low: float
    high: float


class Proportion(_Out):
    """A rate with its counts. `value` is None when the denominator is 0."""

    value: Optional[float]
    numerator: int
    denominator: int
    ci: Optional[Interval] = None


class ClassMetrics(_Out):
    label: str
    support: int
    precision: Optional[float]
    recall: Optional[float]
    f1: Optional[float]


class ClassificationMetrics(_Out):
    n: int
    accuracy: Proportion
    # binary
    positive_label: Optional[str] = None
    tp: Optional[int] = None
    fp: Optional[int] = None
    tn: Optional[int] = None
    fn: Optional[int] = None
    precision: Optional[Proportion] = None
    recall: Optional[Proportion] = None
    f1: Optional[float] = None
    fnr: Optional[Proportion] = None
    fpr: Optional[Proportion] = None
    # multiclass
    macro_precision: Optional[float] = None
    macro_recall: Optional[float] = None
    macro_f1: Optional[float] = None
    per_class: Optional[list[ClassMetrics]] = None


class GroupMetric(_Out):
    metric: str
    estimate: Proportion
    compared: bool
    reason: Optional[str] = None


class GroupRow(_Out):
    group: str
    n: int
    metrics: list[GroupMetric]


class GroupComparison(_Out):
    """One group against everyone else in the same column."""

    metric: str
    group: str
    group_value: float
    rest_value: float
    difference: float
    ci: Interval
    ci_excludes_zero: bool


class MaxGap(_Out):
    metric: str
    high_group: str
    high_value: float
    low_group: str
    low_value: float
    difference: float
    ci: Interval
    ci_excludes_zero: bool


class EquityColumn(_Out):
    column: str
    is_intersection: bool
    n_missing: int
    groups: list[GroupRow]
    comparisons: list[GroupComparison]
    max_gaps: list[MaxGap]


class EquityReport(_Out):
    metrics: list[str]
    min_denominator: int
    n_comparisons: int
    columns: list[EquityColumn]


class ReliabilityBin(_Out):
    bin: int
    low: float
    high: float
    n: int
    mean_predicted: Optional[float]
    observed_rate: Optional[float]


class SubgroupCalibration(_Out):
    column: str
    group: str
    n: int
    ece: float


class CalibrationReport(_Out):
    available: bool
    basis: Optional[Literal["p_positive", "confidence"]] = None
    n: int = 0
    ece: Optional[float] = None
    ece_ci: Optional[Interval] = None
    brier: Optional[float] = None
    n_distinct_probabilities: int = 0
    informative: bool = False
    bins: list[ReliabilityBin] = Field(default_factory=list)
    by_subgroup: list[SubgroupCalibration] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class SilentFailureReport(_Out):
    threshold: float
    n_with_confidence: int
    n_confident: int
    n_silent: int
    rate_all: Proportion
    rate_among_confident: Proportion
    by_kind: dict[str, int]
    by_subgroup: dict[str, dict[str, int]]
    record_ids: list[str]
    truncated: bool


class CitationProblem(_Out):
    record_id: str
    status: str
    text: str


class CitationReport(_Out):
    n_records: int
    n_records_with_citations: int
    n_spans: int
    status_counts: dict[str, int]
    grounded: Proportion
    exact: Proportion
    problems: list[CitationProblem]
    truncated: bool


class GoldAgreementReport(_Out):
    available: bool
    n_records_with_annotations: int = 0
    mean_pairwise_agreement: Optional[float] = None
    fleiss_kappa: Optional[float] = None
    n_non_unanimous: int = 0
    n_gold_differs_from_majority: int = 0
    unanimous_only: Optional[ClassificationMetrics] = None
    notes: list[str] = Field(default_factory=list)


class Coverage(_Out):
    n_records: int
    n_with_gold: int
    n_with_prediction: int
    n_scored: int
    coverage: Proportion


class TrajectorySummary(_Out):
    n_records_with_steps: int
    n_steps: int
    scored: bool = False
    note: str = "Trajectory steps are stored in schema 1.0 and scored from Concordyn v2."


class ReportWarning(_Out):
    code: str
    message: str


class Provenance(_Out):
    concordyn_version: str
    schema_version: str
    data_origin: DataOrigin = "unspecified"
    pack_id: Optional[str] = None
    pack_version: Optional[str] = None
    run_id: Optional[str] = None
    gold_label_source: Optional[str] = None
    gold_label_note: Optional[str] = None
    generation_seed: Optional[int] = None
    known_limitations: list[str] = Field(default_factory=list)
    input_sha256: str
    config_sha256: str


class EvaluationReport(_Out):
    provenance: Provenance
    config: dict[str, Any]
    coverage: Coverage
    overall: ClassificationMetrics
    equity: EquityReport
    calibration: CalibrationReport
    silent_failures: SilentFailureReport
    citations: CitationReport
    gold_agreement: GoldAgreementReport
    trajectory: TrajectorySummary
    warnings: list[ReportWarning]
    limitations: list[str]
