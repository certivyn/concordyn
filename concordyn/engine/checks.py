"""Live-run checks with no gold label (docs/v2_design.md, section 8). See concordyn/schemas/checks.py."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from typing import Any, Iterable, Optional

from pydantic import ValidationError

from concordyn.engine.citations import span_status
from concordyn.engine.trajectory import CONSEQUENTIAL, covered_step_checks, fact_matches
from concordyn.engine.validation import _HINTS, ConcordynInputError, Issue, ValidationResult, _loc
from concordyn.schemas.checks import (
    ISSUE_CODES,
    ChecksBeforeActing,
    CheckSettings,
    FactCheck,
    QuoteCheck,
    RunCheck,
    RunCheckInput,
    RunCheckReport,
    StepCheck,
)


def _sha256(obj: Any) -> str:
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def parse_runs(raw: Iterable[RunCheckInput | dict[str, Any]],
               sources: Optional[dict[str, str]] = None) -> tuple[list[RunCheckInput], ValidationResult]:
    runs: list[RunCheckInput] = []
    errors: list[Issue] = []
    warnings: list[Issue] = []
    n = 0
    for i, item in enumerate(raw):
        n += 1
        if isinstance(item, RunCheckInput):
            runs.append(item)
            continue
        rid = item.get("record_id") if isinstance(item, dict) else None
        try:
            runs.append(RunCheckInput.model_validate(item))
        except ValidationError as exc:
            for e in exc.errors():
                errors.append(Issue(record_index=i, record_id=str(rid) if rid is not None else None,
                                    field=_loc(e["loc"]), error_type=e["type"], message=e["msg"],
                                    hint=_HINTS.get(e["type"], "See docs/v2_design.md, section 8.")))
    for rid, c in sorted(Counter(r.record_id for r in runs).items()):
        if c > 1:
            errors.append(Issue(record_id=rid, field="record_id", error_type="duplicate",
                                message=f"record_id '{rid}' appears more than once",
                                hint="Every run needs a unique record_id."))
    if sources is not None:
        used = {s.source_id for r in runs for s in list(r.citation_spans)
                + [s for st in r.trajectory for s in (st.citation_spans or [])] if s.source_id is not None}
        for sid in sorted(used - set(sources))[:20]:
            warnings.append(Issue(field="citation_spans.source_id", error_type="unknown_source",
                                  message=f"quotes refer to source '{sid}', which was not supplied",
                                  hint="Those quotes are reported as unverifiable."))
    return runs, ValidationResult(valid=not errors, n_records=n, n_valid=len(runs), errors=errors, warnings=warnings)


def _check_one(run: RunCheckInput, settings: CheckSettings, sources: dict[str, str]) -> RunCheck:
    steps = run.trajectory
    issues: set[str] = set()

    # Decision
    decide_idx = [i for i, s in enumerate(steps) if s.effect == "decide"]
    last_decide = steps[decide_idx[-1]] if decide_idx else None
    if last_decide is not None and last_decide.label is not None:
        decision, confidence = last_decide.label, last_decide.confidence
    elif run.final_output is not None:
        decision, confidence = run.final_output.label, run.final_output.confidence
    else:
        decision, confidence = None, None
    if decision is None:
        issues.add("no_decision")

    # Checks before acting (design 3.1, same code path as evaluate)
    rules = run.required_before if run.required_before is not None else list(settings.required_before)
    checked = covered_step_checks(steps, rules) if rules else []
    if checked:
        cba = ChecksBeforeActing(measured=True, steps=[StepCheck(step_id=sid, missing=m) for sid, m in checked])
        if any(m for _, m in checked):
            issues.add("missing_check")
    else:
        cba = ChecksBeforeActing(measured=False, reason=(
            "No rules were given." if not rules else "No decide or write step is covered by a rule."))

    # Expected facts (design 3.2 and 8.1)
    tol = settings.fact_abs_tolerance
    cutoff = decide_idx[-1] if decide_idx else len(steps) - 1
    facts: list[FactCheck] = []
    for name, expected in sorted((run.expected_facts or {}).items()):
        stated = [(i, s.facts[name]) for i, s in enumerate(steps) if s.facts and name in s.facts]
        before = [v for i, v in stated if i <= cutoff]
        at_decision = before[-1] if before else None
        if at_decision is None:
            status = "not_stated"
            issues.add("fact_not_stated")
        elif fact_matches(at_decision, expected, tol):
            status = "match"
        else:
            status = "mismatch"
            issues.add("fact_mismatch")
        first_ok = next((i for i, v in stated if fact_matches(v, expected, tol)), None)
        changed = first_ok is not None and any(i > first_ok and not fact_matches(v, expected, tol) for i, v in stated)
        if changed:
            issues.add("fact_changed")
        facts.append(FactCheck(fact=name, expected=expected, at_decision=at_decision, status=status,
                               changed_after_match=changed))

    # Quotes
    quotes: list[QuoteCheck] = []
    for where, spans in [("final", run.citation_spans)] + [(s.step_id, s.citation_spans or []) for s in steps]:
        for span in spans:
            st = span_status(span, sources)
            quotes.append(QuoteCheck(where=where, status=st, text=span.text[:200]))
            if st in ("not_found", "offset_mismatch", "unverifiable"):
                issues.add(f"quote_{st}")

    # Errors
    failed = [s.step_id for s in steps if s.error is not None]
    first_err = next((i for i, s in enumerate(steps) if s.error is not None), None)
    after_err = first_err is not None and any(s.effect in CONSEQUENTIAL for s in steps[first_err + 1:])
    if failed:
        issues.add("step_error")
    if after_err:
        issues.add("decided_after_error")

    return RunCheck(record_id=run.record_id, decision=decision, decision_confidence=confidence,
                    checks_before_acting=cba, facts=facts, quotes=quotes, failed_steps=failed,
                    decided_after_error=after_err, issues=sorted(issues))


def check_runs(
    runs: Iterable[RunCheckInput | dict[str, Any]],
    settings: Optional[CheckSettings | dict[str, Any]] = None,
    sources: Optional[dict[str, str]] = None,
) -> RunCheckReport:
    """Check live agent runs without gold labels. Raises ConcordynInputError listing every problem."""
    from concordyn import SCHEMA_VERSION, __version__

    cfg = settings if isinstance(settings, CheckSettings) else CheckSettings.model_validate(settings or {})
    sources = dict(sources or {})
    parsed, vres = parse_runs(runs, sources)
    if not vres.valid:
        raise ConcordynInputError(vres)
    results = [_check_one(r, cfg, sources) for r in sorted(parsed, key=lambda r: r.record_id)]
    counts = Counter(code for r in results for code in r.issues)
    return RunCheckReport(
        concordyn_version=__version__,
        schema_version=SCHEMA_VERSION,
        input_sha256=_sha256({"runs": sorted((r.model_dump(mode="json") for r in parsed), key=lambda d: d["record_id"]),
                              "sources": dict(sorted(sources.items()))}),
        settings_sha256=_sha256(cfg.model_dump(mode="json")),
        n_runs=len(results),
        n_runs_without_issues=sum(1 for r in results if not r.issues),
        runs_with_issue={code: counts.get(code, 0) for code in ISSUE_CODES},
        runs=results,
    )


def check_report_to_json(report: RunCheckReport) -> str:
    return json.dumps(report.model_dump(mode="json"), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
