"""Check input records before scoring, with errors a person can act on."""

from __future__ import annotations

from collections import Counter
from typing import Any, Iterable, Optional

from pydantic import BaseModel, ConfigDict, ValidationError

from concordyn.schemas.config import EvalConfig
from concordyn.schemas.records import EvalRecord

_HINTS = {
    "missing": "Add this required field.",
    "extra_forbidden": "Remove this field or fix its spelling. Allowed fields are listed in docs/data_schema.md.",
    "greater_than_equal": "Probabilities and confidence scores must be between 0 and 1.",
    "less_than_equal": "Probabilities and confidence scores must be between 0 and 1.",
    "string_too_short": "Use a non-empty value.",
    "string_type": "Use a text value.",
    "dict_type": "Use an object (key: value pairs).",
    "list_type": "Use a list.",
    "model_type": "Use an object with the fields described in docs/data_schema.md.",
    "literal_error": "Use one of the allowed values shown in the message.",
}


class Issue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_index: Optional[int] = None
    record_id: Optional[str] = None
    field: str
    error_type: str
    message: str
    hint: str


class ValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valid: bool
    n_records: int
    n_valid: int
    errors: list[Issue]
    warnings: list[Issue]


class ConcordynInputError(ValueError):
    """Raised when records cannot be scored. `.result` holds every problem found."""

    def __init__(self, result: ValidationResult):
        self.result = result
        first = result.errors[0] if result.errors else None
        summary = f"{len(result.errors)} input error(s)"
        if first is not None:
            where = f"record {first.record_index}" if first.record_index is not None else "input"
            summary += f"; first: {where}, field '{first.field}': {first.message}. {first.hint}"
        super().__init__(summary)


def _loc(loc: tuple[Any, ...]) -> str:
    return ".".join(str(p) for p in loc) or "(record)"


def parse_records(
    raw: Iterable[EvalRecord | dict[str, Any]],
    config: EvalConfig,
    sources: Optional[dict[str, str]] = None,
) -> tuple[list[EvalRecord], ValidationResult]:
    records: list[EvalRecord] = []
    errors: list[Issue] = []
    warnings: list[Issue] = []
    n = 0
    for i, item in enumerate(raw):
        n += 1
        if isinstance(item, EvalRecord):
            records.append(item)
            continue
        rid = item.get("record_id") if isinstance(item, dict) else None
        try:
            records.append(EvalRecord.model_validate(item))
        except ValidationError as exc:
            for e in exc.errors():
                errors.append(
                    Issue(
                        record_index=i,
                        record_id=str(rid) if rid is not None else None,
                        field=_loc(e["loc"]),
                        error_type=e["type"],
                        message=e["msg"],
                        hint=_HINTS.get(e["type"], "See docs/data_schema.md."),
                    )
                )

    # Checks across records
    dupes = [rid for rid, c in Counter(r.record_id for r in records).items() if c > 1]
    for rid in sorted(dupes):
        errors.append(Issue(record_id=rid, field="record_id", error_type="duplicate",
                            message=f"record_id '{rid}' appears more than once",
                            hint="Every record needs a unique record_id."))

    labels: set[str] = set()
    for r in records:
        if r.gold is not None:
            labels.add(r.gold.label)
            labels.update(r.gold.annotations or [])
        if r.final_output is not None:
            labels.add(r.final_output.label)

    if config.task_type == "binary":
        if config.positive_label is None:
            errors.append(Issue(field="config.positive_label", error_type="missing",
                                message="binary tasks need positive_label",
                                hint="Set positive_label to the label that means 'yes' (for example 'eligible')."))
        if len(labels) > 2:
            errors.append(Issue(field="label", error_type="too_many_labels",
                                message=f"binary task but {len(labels)} different labels found: {sorted(labels)[:10]}",
                                hint="Use task_type 'multiclass', or fix the label spellings."))
        if config.positive_label is not None and labels and config.positive_label not in labels:
            warnings.append(Issue(field="config.positive_label", error_type="unused_label",
                                  message=f"positive_label '{config.positive_label}' never appears in the records",
                                  hint="Check the spelling; labels are compared as exact text."))

    if config.subgroup_columns:
        present = set().union(*(r.subgroup_fields.keys() for r in records)) if records else set()
        for col in config.subgroup_columns:
            if col not in present:
                warnings.append(Issue(field=f"subgroup_fields.{col}", error_type="absent_column",
                                      message=f"subgroup column '{col}' is not in any record",
                                      hint="Its equity results will be empty."))

    if sources is not None:
        unknown = sorted({s.source_id for r in records for s in r.citation_spans
                          if s.source_id is not None and s.source_id not in sources})
        for sid in unknown[:20]:
            warnings.append(Issue(field="citation_spans.source_id", error_type="unknown_source",
                                  message=f"citations refer to source '{sid}', which was not supplied",
                                  hint="Those citations are reported as unverifiable."))

    result = ValidationResult(valid=not errors, n_records=n, n_valid=len(records), errors=errors, warnings=warnings)
    return records, result


def validate_records(
    raw: Iterable[dict[str, Any]],
    config: Optional[EvalConfig | dict[str, Any]] = None,
    sources: Optional[dict[str, str]] = None,
) -> ValidationResult:
    cfg = config if isinstance(config, EvalConfig) else EvalConfig.model_validate(config or {})
    return parse_records(raw, cfg, sources)[1]
