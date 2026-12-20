"""Score a set of records and build the report."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable, Optional

from concordyn.engine.agreement import agreement_report
from concordyn.engine.calibration import calibration_report
from concordyn.engine.citations import citation_report
from concordyn.engine.classification import binary_metrics, multiclass_metrics
from concordyn.engine.equity import equity_report
from concordyn.engine.rows import resolve_row
from concordyn.engine.silent import silent_failure_report
from concordyn.engine.stats import Rounder, z_for
from concordyn.engine.trajectory import trajectory_summary, verify_record
from concordyn.engine.validation import ConcordynInputError, Issue, ValidationResult, parse_records
from concordyn.schemas.config import EvalConfig
from concordyn.schemas.records import EvalRecord
from concordyn.schemas.report import (
    CORE_LIMITATIONS,
    Coverage,
    EvaluationReport,
    Provenance,
    ReportWarning,
)


def _sha256(obj: Any) -> str:
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


# Fields added in schema 1.1. When empty they are left out of the fingerprint, so data
# written for schema 1.0 keeps exactly the fingerprint Concordyn 1.0 gave it.
NEW_IN_1_1 = frozenset({"effect", "label", "facts", "required_before"})


def _drop_empty_new(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _drop_empty_new(v) for k, v in obj.items() if not (k in NEW_IN_1_1 and v is None)}
    if isinstance(obj, list):
        return [_drop_empty_new(v) for v in obj]
    return obj


def input_fingerprint(records: list[EvalRecord], sources: dict[str, str]) -> str:
    recs = sorted((_drop_empty_new(r.model_dump(mode="json")) for r in records), key=lambda d: d["record_id"])
    return _sha256({"records": recs, "sources": dict(sorted(sources.items()))})


def evaluate(
    records: Iterable[EvalRecord | dict[str, Any]],
    config: Optional[EvalConfig | dict[str, Any]] = None,
    sources: Optional[dict[str, str]] = None,
    provenance: Optional[dict[str, Any]] = None,
) -> EvaluationReport:
    """Score records against their gold labels.

    records:    EvalRecord objects or plain dicts in the same shape
    config:     EvalConfig or dict (binary tasks need positive_label)
    sources:    source_id -> full source text, for citation checks
    provenance: data_origin, pack_id, run_id, gold_label_source, known_limitations, ...

    Raises ConcordynInputError (with every problem listed) if the input cannot be scored.
    """
    from concordyn import SCHEMA_VERSION, __version__

    cfg = config if isinstance(config, EvalConfig) else EvalConfig.model_validate(config or {})
    sources = dict(sources or {})
    recs, vres = parse_records(records, cfg, sources)
    if not vres.valid:
        raise ConcordynInputError(vres)

    rnd = Rounder(cfg.decimals)
    z = z_for(cfg.ci_level)
    positive = cfg.positive_label if cfg.task_type == "binary" else None
    warnings = [ReportWarning(code=w.error_type, message=f"{w.message}. {w.hint}") for w in vres.warnings]

    with_gold = [r for r in recs if r.gold is not None]
    with_pred = [r for r in recs if r.final_output is not None]
    scored = [r for r in recs if r.gold is not None and r.final_output is not None]
    if not scored:
        raise ConcordynInputError(
            ValidationResult(
                valid=False, n_records=len(recs), n_valid=len(recs), warnings=[],
                errors=[Issue(field="(records)", error_type="nothing_to_score",
                              message="no record has both a gold label and a prediction",
                              hint="Each scored record needs 'gold' and 'final_output'.")],
            )
        )
    no_gold = len(recs) - len(with_gold)
    if no_gold:
        warnings.append(ReportWarning(code="no_gold",
                                      message=f"{no_gold} records have no gold label and were not scored."))
    missing_pred = len(with_gold) - len(scored)
    if missing_pred:
        warnings.append(ReportWarning(
            code="missing_predictions",
            message=(f"{missing_pred} records with gold labels have no prediction. They are excluded from "
                     "the metrics, so an agent that skips hard cases can look better than it is; check coverage."),
        ))

    vcounts = {r.record_id: verify_record(r) for r in scored}
    rows = [
        resolve_row(r, cfg.task_type, positive,
                    (vcounts[r.record_id].verified, vcounts[r.record_id].covered) if vcounts[r.record_id] else None)
        for r in scored
    ]
    yt = [x.y_true for x in rows]
    yp = [x.y_pred for x in rows]
    overall = (binary_metrics(yt, yp, positive, rnd, z) if cfg.task_type == "binary"  # type: ignore[arg-type]
               else multiclass_metrics(yt, yp, rnd, z))

    columns = list(cfg.subgroup_columns) if cfg.subgroup_columns is not None else sorted(
        set().union(*(r.subgroup_fields.keys() for r in scored))
    )
    metrics = cfg.resolved_equity_metrics(has_verification=any(v is not None for v in vcounts.values()))
    equity = equity_report(rows, columns, cfg.intersections, metrics, positive, cfg.min_denominator, rnd, z)
    if equity.n_comparisons:
        warnings.append(ReportWarning(
            code="multiple_comparisons",
            message=(f"{equity.n_comparisons} subgroup comparisons were made. At a "
                     f"{int(cfg.ci_level * 100)}% interval, about 1 in "
                     f"{round(1 / (1 - cfg.ci_level))} can exclude zero by chance alone."),
        ))
    skipped = sum(1 for c in equity.columns for g in c.groups for m in g.metrics if not m.compared)
    if skipped:
        warnings.append(ReportWarning(
            code="small_subgroups",
            message=(f"{skipped} group-metric pairs were below the minimum denominator "
                     f"({cfg.min_denominator}) and were reported but not compared."),
        ))

    calibration = calibration_report(rows, cfg.task_type, positive, cfg.calibration_bins,
                                     cfg.calibration_bootstrap, cfg.bootstrap_seed, cfg.ci_level,
                                     columns, cfg.min_denominator, rnd)
    if calibration.available and not calibration.informative:
        warnings.append(ReportWarning(code="calibration_not_informative",
                                      message="Calibration figures are not informative for this run; see calibration.notes."))

    silent = silent_failure_report(rows, cfg.task_type, positive, cfg.silent_failure_threshold,
                                   columns, cfg.max_listed_records, rnd, z)
    if silent.n_with_confidence == 0:
        warnings.append(ReportWarning(code="no_confidence",
                                      message="No confidence or probability was supplied, so silent failures cannot be detected."))

    citations = citation_report(scored, sources, cfg.max_listed_records, rnd, z)
    if citations.n_spans == 0:
        if any(s.citation_spans for r in scored for s in r.trajectory):
            warnings.append(ReportWarning(code="no_record_citations",
                                          message="No record-level citations; step-level citations are reported under trajectory."))
        else:
            warnings.append(ReportWarning(code="no_citations",
                                          message="No citations were supplied; citation grounding was not measured (this is not scored as a failure)."))
    elif citations.status_counts["unverifiable"]:
        warnings.append(ReportWarning(code="unverifiable_citations",
                                      message=f"{citations.status_counts['unverifiable']} citations had no source text to check against."))

    agreement = agreement_report(scored, rows, cfg.task_type, positive, rnd, z)

    trajectory = trajectory_summary(recs, scored, vcounts, sources, cfg.silent_failure_threshold,
                                    cfg.fact_abs_tolerance, columns, cfg.max_listed_records, rnd, z)
    if trajectory.n_steps and not trajectory.scored:
        warnings.append(ReportWarning(
            code="trajectory_not_scored",
            message=(f"{trajectory.n_steps} trajectory steps were supplied, but none could be scored: add "
                     "gold.required_before, gold.facts, step citations or step confidence (schema 1.1)."),
        ))
    unscored_steps = sum(len(r.trajectory) for r in recs) - sum(len(r.trajectory) for r in scored)
    if trajectory.scored and unscored_steps:
        warnings.append(ReportWarning(
            code="trajectory_unscored_records",
            message=f"{unscored_steps} steps belong to records without a gold label or final answer and were not scored.",
        ))
    if trajectory.errors and trajectory.errors.n_runs_decided_after_error:
        warnings.append(ReportWarning(
            code="decided_after_error",
            message=f"{trajectory.errors.n_runs_decided_after_error} runs reached a decision after a step failed.",
        ))

    prov_in = dict(provenance or {})
    extra_lims = list(prov_in.pop("known_limitations", []) or [])
    prov = Provenance(
        concordyn_version=__version__,
        schema_version=SCHEMA_VERSION,
        known_limitations=extra_lims,
        input_sha256=input_fingerprint(recs, sources),
        config_sha256=_sha256(cfg.model_dump(mode="json")),
        **{k: v for k, v in prov_in.items() if v is not None},
    )
    limitations = list(dict.fromkeys(CORE_LIMITATIONS + extra_lims))

    return EvaluationReport(
        provenance=prov,
        config=cfg.model_dump(mode="json"),
        coverage=Coverage(
            n_records=len(recs),
            n_with_gold=len(with_gold),
            n_with_prediction=len(with_pred),
            n_scored=len(scored),
            coverage=rnd.proportion(len(scored), len(with_gold), z),
        ),
        overall=overall,
        equity=equity,
        calibration=calibration,
        silent_failures=silent,
        citations=citations,
        gold_agreement=agreement,
        trajectory=trajectory,
        warnings=warnings,
        limitations=limitations,
    )


def report_to_json(report: EvaluationReport) -> str:
    """Canonical JSON text: same report, same bytes, on any machine."""
    return json.dumps(report.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"
