"""Input records (schema 1.0).

One EvalRecord is one case: what the agent answered (final_output), the
reference answer (gold), the subgroups the case belongs to, and any
evidence the agent cited.

The shape is deliberately the same as a v2 trajectory with no steps yet:
`trajectory` is already part of schema 1.0 (stored and counted, but not
scored), so adding trajectory metrics later is an addition, not a breaking
change.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _as_label(value: Any) -> Any:
    """Labels are compared as strings. Accept ints/bools from CSV or JSON."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if float(value).is_integer():
            return str(int(value))
        return str(value)
    return value


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CitationSpan(_Strict):
    """A piece of source text the agent cited as evidence.

    `start`/`end` are character offsets into the source text (end is
    exclusive, like Python slicing). Give both or neither.
    """

    text: str = Field(min_length=1)
    start: Optional[int] = Field(default=None, ge=0)
    end: Optional[int] = Field(default=None, ge=0)
    source_id: Optional[str] = None

    @model_validator(mode="after")
    def _offsets_together(self) -> "CitationSpan":
        if (self.start is None) != (self.end is None):
            raise ValueError("give both start and end, or neither")
        if self.start is not None and self.end is not None and self.end <= self.start:
            raise ValueError("end must be greater than start")
        return self


class Prediction(_Strict):
    """What the agent decided for one record."""

    label: str = Field(min_length=1)
    p_positive: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Binary tasks: the agent's probability that the positive label is correct.",
    )
    confidence: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="The agent's confidence in the label it chose.",
    )

    _coerce_label = field_validator("label", mode="before")(_as_label)


class GoldLabel(_Strict):
    """The reference answer. Optional `annotations` hold individual raters' labels."""

    label: str = Field(min_length=1)
    annotations: Optional[list[str]] = Field(
        default=None,
        description="Labels from individual annotators, if more than one person labelled this record.",
    )

    _coerce_label = field_validator("label", mode="before")(_as_label)

    @field_validator("annotations", mode="before")
    @classmethod
    def _coerce_annotations(cls, value: Any) -> Any:
        if value is None:
            return None
        if not isinstance(value, list):
            raise ValueError("annotations must be a list of labels")
        return [_as_label(v) for v in value]


class TrajectoryStep(_Strict):
    """One step of an agent run. Stored in schema 1.0; scored from v2."""

    step_id: str
    timestamp: Optional[datetime] = None
    agent_or_node: Optional[str] = None
    action_type: Literal[
        "tool_call",
        "llm_call",
        "memory_read",
        "memory_write",
        "decision",
        "interrupt",
        "human_feedback",
    ]
    tool_name: Optional[str] = None
    node_name: Optional[str] = None
    arguments: Optional[dict[str, Any]] = None
    observation: Optional[Any] = None
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    citation_spans: Optional[list[CitationSpan]] = None
    state_snapshot: Optional[dict[str, Any]] = None
    error: Optional[str] = None


class EvalRecord(_Strict):
    """One case to evaluate."""

    record_id: str = Field(min_length=1)
    input: Optional[dict[str, Any] | str] = None
    final_output: Optional[Prediction] = Field(
        default=None,
        description="The agent's answer. Missing means the agent gave no answer (counts against coverage).",
    )
    gold: Optional[GoldLabel] = Field(
        default=None,
        description="The reference answer. Records without gold are excluded from scoring, with a warning.",
    )
    subgroup_fields: dict[str, Optional[str]] = Field(default_factory=dict)
    citation_spans: list[CitationSpan] = Field(default_factory=list)
    trajectory: list[TrajectoryStep] = Field(default_factory=list)

    @field_validator("subgroup_fields", mode="before")
    @classmethod
    def _coerce_subgroups(cls, value: Any) -> Any:
        if value is None:
            return {}
        if not isinstance(value, dict):
            raise ValueError("subgroup_fields must be an object of column -> value")
        out: dict[str, Optional[str]] = {}
        for key, raw in value.items():
            if raw is None or (isinstance(raw, str) and raw.strip() == ""):
                out[str(key)] = None
            else:
                out[str(key)] = str(_as_label(raw))
        return out
