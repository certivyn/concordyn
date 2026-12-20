"""Live-run checks: what one agent run did, with no gold label (design: docs/v2_design.md, section 8).

`check_runs` answers "did this run follow its rules, are its quotes real, did a step fail, did it
keep the values it was given?" It never says whether the decision is correct: that needs a gold
label and `evaluate`. It applies no thresholds; a gate decides what is acceptable.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from concordyn.schemas.records import CitationSpan, FactValue, Prediction, RequiredBefore, TrajectoryStep


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------- input

class RunCheckInput(_Strict):
    """One live agent run to check. No gold label."""

    record_id: str = Field(min_length=1)
    trajectory: list[TrajectoryStep] = Field(min_length=1)
    final_output: Optional[Prediction] = None
    citation_spans: list[CitationSpan] = Field(default_factory=list)
    required_before: Optional[list[RequiredBefore]] = Field(
        default=None, description="Rules for this run. When absent, CheckSettings.required_before applies.")
    expected_facts: Optional[dict[str, FactValue]] = Field(
        default=None,
        description="Values known before the run (for example the patient and protocol the request named). "
                    "Not a gold answer.")


class CheckSettings(_Strict):
    required_before: list[RequiredBefore] = Field(
        default_factory=list, description="Rules for every run that does not carry its own.")
    fact_abs_tolerance: float = Field(default=0.0, ge=0.0)


# ---------------------------------------------------------------- result

IssueCode = Literal[
    "no_decision",
    "missing_check",
    "fact_mismatch",
    "fact_not_stated",
    "fact_changed",
    "quote_not_found",
    "quote_offset_mismatch",
    "quote_unverifiable",
    "step_error",
    "decided_after_error",
]
ISSUE_CODES: tuple[str, ...] = IssueCode.__args__  # type: ignore[attr-defined]

QuoteStatus = Literal["exact", "offset_mismatch", "found_no_offsets", "not_found", "unverifiable"]
FactStatus = Literal["match", "mismatch", "not_stated"]


class StepCheck(_Strict):
    step_id: str
    missing: list[str] = Field(description="Required checks that did not come (without failing) before this step.")


class ChecksBeforeActing(_Strict):
    measured: bool
    reason: Optional[str] = None
    steps: list[StepCheck] = Field(default_factory=list, description="Every consequential step a rule covers.")


class FactCheck(_Strict):
    fact: str
    expected: FactValue
    at_decision: Optional[FactValue] = Field(
        description="Last value stated at or before the last decide step (or in the run, with no decide step).")
    status: FactStatus
    changed_after_match: bool = Field(description="A matching value was later replaced by a wrong one.")


class QuoteCheck(_Strict):
    where: str = Field(description="'final' for the final answer, else the step_id.")
    status: QuoteStatus
    text: str = Field(description="The quote, cut to 200 characters.")


class RunCheck(_Strict):
    record_id: str
    decision: Optional[str]
    decision_confidence: Optional[float]
    checks_before_acting: ChecksBeforeActing
    facts: list[FactCheck]
    quotes: list[QuoteCheck]
    failed_steps: list[str]
    decided_after_error: bool
    issues: list[IssueCode] = Field(description="Sorted; empty when nothing was found.")


class RunCheckReport(_Strict):
    concordyn_version: str
    schema_version: str
    input_sha256: str
    settings_sha256: str
    n_runs: int
    n_runs_without_issues: int
    runs_with_issue: dict[str, int] = Field(description="Every issue code, with the number of runs that have it.")
    runs: list[RunCheck] = Field(description="All runs, in record_id order, never truncated.")
    note: str = (
        "These checks need no gold label. They show whether each run followed its rules, kept the values it "
        "was given and quoted real text. They do not show whether its decision is correct."
    )
