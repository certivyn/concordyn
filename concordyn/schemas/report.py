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


class VerificationReport(_Out):
    """Did the agent do the required checks before each consequential step?"""

    measured: bool
    reason: Optional[str] = None
    n_records: int = 0
    covered_steps: int = 0
    verified_steps: int = 0
    rate: Optional[Proportion] = None
    missing: dict[str, int] = Field(default_factory=dict)
    record_ids: list[str] = Field(default_factory=list)
    truncated: bool = False


class FactStats(_Out):
    gold: int
    acquired: int
    corrupted: int
    never_stated: int
    stated_at_decision: int
    correct_at_decision: int


class PersistenceReport(_Out):
    """Once the agent got a fact right, did it keep it right?"""

    measured: bool
    reason: Optional[str] = None
    n_records: int = 0
    n_gold_facts: int = 0
    n_acquired: int = 0
    n_corrupted: int = 0
    n_never_stated: int = 0
    persistence: Optional[Proportion] = None
    at_decision: Optional[Proportion] = None
    by_fact: dict[str, FactStats] = Field(default_factory=dict)
    corrupted: list[str] = Field(default_factory=list)
    truncated: bool = False


class StepCitationReport(_Out):
    measured: bool
    reason: Optional[str] = None
    n_spans: int = 0
    status_counts: dict[str, int] = Field(default_factory=dict)
    by_action_type: dict[str, dict[str, int]] = Field(default_factory=dict)
    grounded: Optional[Proportion] = None
    exact: Optional[Proportion] = None
    problems: list[CitationProblem] = Field(default_factory=list)
    truncated: bool = False


class StepSilentReport(_Out):
    measured: bool
    reason: Optional[str] = None
    threshold: Optional[float] = None
    n_with_confidence: int = 0
    n_confident: int = 0
    n_silent: int = 0
    rate_among_confident: Optional[Proportion] = None
    by_kind: dict[str, int] = Field(default_factory=dict)
    by_subgroup: dict[str, dict[str, int]] = Field(default_factory=dict)
    step_ids: list[str] = Field(default_factory=list)
    truncated: bool = False


class ErrorSummary(_Out):
    n_steps_with_error: int = 0
    n_runs_with_error: int = 0
    n_runs_decided_after_error: int = 0


class TrajectorySummary(_Out):
    n_records_with_steps: int
    n_steps: int
    scored: bool = False
    note: str = "Trajectory metrics are computed on scored records that include steps (schema 1.1)."
    verification: Optional[VerificationReport] = None
    persistence: Optional[PersistenceReport] = None
    step_citations: Optional[StepCitationReport] = None
    step_silent_failures: Optional[StepSilentReport] = None
    errors: Optional[ErrorSummary] = None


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
