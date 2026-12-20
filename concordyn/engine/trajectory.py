"""Trajectory metrics (Concordyn 2.0, schema 1.1). Definitions: docs/metrics.md, "Trajectories".

All step metrics run on scored records (gold label and final answer present) that include
steps. A metric with nothing to compare against is reported as not measured, never as a failure.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Optional

from concordyn.engine.citations import STATUSES, span_status
from concordyn.engine.stats import Rounder
from concordyn.schemas.records import EvalRecord, FactValue, RequiredBefore, StepSelector, TrajectoryStep
from concordyn.schemas.report import (
    CitationProblem,
    ErrorSummary,
    FactStats,
    PersistenceReport,
    StepCitationReport,
    StepSilentReport,
    TrajectorySummary,
    VerificationReport,
)

CONSEQUENTIAL = ("decide", "write")


def selector_matches(step: TrajectoryStep, sel: StepSelector) -> bool:
    return (
        (sel.tool_name is None or step.tool_name == sel.tool_name)
        and (sel.action_type is None or step.action_type == sel.action_type)
        and (sel.effect is None or step.effect == sel.effect)
    )


def fact_matches(agent: FactValue, gold: FactValue, tol: float) -> bool:
    """True/false only match true/false; numbers within `tol`; text ignoring case and outer spaces.
    Different kinds (a number against text) never match."""
    if isinstance(gold, bool) or isinstance(agent, bool):
        return isinstance(gold, bool) and isinstance(agent, bool) and agent == gold
    if isinstance(gold, (int, float)) and isinstance(agent, (int, float)):
        return abs(float(agent) - float(gold)) <= tol
    if isinstance(gold, str) and isinstance(agent, str):
        return agent.strip().casefold() == gold.strip().casefold()
    return False


# ---------------------------------------------------------------- verification


@dataclass(frozen=True)
class VerificationCounts:
    covered: int
    verified: int
    missing: tuple[str, ...]  # one entry per missing requirement, per unverified step


def covered_step_checks(steps: list[TrajectoryStep], rules: list[RequiredBefore]) -> list[tuple[str, list[str]]]:
    """For each consequential step that a rule covers, in order: (step_id, sorted missing checks).
    A check counts only if a matching step came earlier and did not fail. Shared by `evaluate`
    (3.1) and `check_runs` (8.1), so the two can never disagree."""
    out: list[tuple[str, list[str]]] = []
    for i, step in enumerate(steps):
        if step.effect not in CONSEQUENTIAL:
            continue
        applicable = [r for r in rules if selector_matches(step, r.action)]
        if not applicable:
            continue
        step_missing = set()
        for rule in applicable:
            for req in rule.requires:
                done = any(selector_matches(prev, req) and prev.error is None for prev in steps[:i])
                if not done:
                    step_missing.add(req.describe())
        out.append((step.step_id, sorted(step_missing)))
    return out


def verify_record(rec: EvalRecord) -> Optional[VerificationCounts]:
    """None when the record has no rules or no covered consequential step."""
    rules = rec.gold.required_before if rec.gold else None
    if not rules or not rec.trajectory:
        return None
    checked = covered_step_checks(rec.trajectory, rules)
    if not checked:
        return None
    missing = tuple(m for _, step_missing in checked for m in step_missing)
    verified = sum(1 for _, step_missing in checked if not step_missing)
    return VerificationCounts(covered=len(checked), verified=verified, missing=missing)


def verification_report(
    records: list[EvalRecord], counts: dict[str, Optional[VerificationCounts]], max_listed: int, rnd: Rounder, z: float
) -> VerificationReport:
    measured = {rid: c for rid, c in counts.items() if c is not None}
    if not measured:
        return VerificationReport(
            measured=False,
            reason="No scored record has both trajectory steps and gold.required_before rules covering a decide or write step.",
        )
    covered = sum(c.covered for c in measured.values())
    verified = sum(c.verified for c in measured.values())
    missing = Counter(m for c in measured.values() for m in c.missing)
    failing = sorted(rid for rid, c in measured.items() if c.verified < c.covered)
    return VerificationReport(
        measured=True,
        n_records=len(measured),
        covered_steps=covered,
        verified_steps=verified,
        rate=rnd.proportion(verified, covered, z),
        missing=dict(sorted(missing.items())),
        record_ids=failing[:max_listed],
        truncated=len(failing) > max_listed,
    )


# ---------------------------------------------------------------- persistence


def persistence_report(records: list[EvalRecord], tol: float, max_listed: int, rnd: Rounder, z: float) -> PersistenceReport:
    eligible = [r for r in records if r.trajectory and r.gold is not None and r.gold.facts]
    if not eligible:
        return PersistenceReport(measured=False, reason="No scored record has both trajectory steps and gold.facts.")
    per_fact: dict[str, dict[str, int]] = defaultdict(lambda: dict.fromkeys(
        ("gold", "acquired", "corrupted", "never_stated", "stated_at_decision", "correct_at_decision"), 0))
    corrupted_ids: list[str] = []
    for rec in sorted(eligible, key=lambda r: r.record_id):
        steps = rec.trajectory
        decide_idx = [i for i, s in enumerate(steps) if s.effect == "decide"]
        last_decide = decide_idx[-1] if decide_idx else None
        for name, gold_value in sorted(rec.gold.facts.items()):  # type: ignore[union-attr]
            stats = per_fact[name]
            stats["gold"] += 1
            stated = [(i, s.facts[name]) for i, s in enumerate(steps) if s.facts and name in s.facts]
            if not stated:
                stats["never_stated"] += 1
                continue
            first_ok = next((i for i, v in stated if fact_matches(v, gold_value, tol)), None)
            if first_ok is not None:
                stats["acquired"] += 1
                if any(i > first_ok and not fact_matches(v, gold_value, tol) for i, v in stated):
                    stats["corrupted"] += 1
                    corrupted_ids.append(f"{rec.record_id}:{name}")
            if last_decide is not None:
                before = [v for i, v in stated if i <= last_decide]
                if before:
                    stats["stated_at_decision"] += 1
                    if fact_matches(before[-1], gold_value, tol):
                        stats["correct_at_decision"] += 1
    tot = {k: sum(v[k] for v in per_fact.values()) for k in
           ("gold", "acquired", "corrupted", "never_stated", "stated_at_decision", "correct_at_decision")}
    return PersistenceReport(
        measured=True,
        n_records=len(eligible),
        n_gold_facts=tot["gold"],
        n_acquired=tot["acquired"],
        n_corrupted=tot["corrupted"],
        n_never_stated=tot["never_stated"],
        persistence=rnd.proportion(tot["acquired"] - tot["corrupted"], tot["acquired"], z),
        at_decision=rnd.proportion(tot["correct_at_decision"], tot["stated_at_decision"], z),
        by_fact={k: FactStats(**v) for k, v in sorted(per_fact.items())},
        corrupted=corrupted_ids[:max_listed],
        truncated=len(corrupted_ids) > max_listed,
    )


# ---------------------------------------------------------------- step citations


def step_citation_report(records: list[EvalRecord], sources: dict[str, str], max_listed: int,
                         rnd: Rounder, z: float) -> StepCitationReport:
    counts = dict.fromkeys(STATUSES, 0)
    by_type: dict[str, dict[str, int]] = defaultdict(lambda: dict.fromkeys(STATUSES, 0))
    problems: list[CitationProblem] = []
    with_offsets = 0
    for rec in sorted(records, key=lambda r: r.record_id):
        for step in rec.trajectory:
            for span in step.citation_spans or []:
                st = span_status(span, sources)
                counts[st] += 1
                by_type[step.action_type][st] += 1
                if span.start is not None and st != "unverifiable":
                    with_offsets += 1
                if st in ("offset_mismatch", "not_found"):
                    problems.append(CitationProblem(record_id=f"{rec.record_id}/{step.step_id}", status=st,
                                                    text=span.text[:200]))
    n = sum(counts.values())
    if n == 0:
        return StepCitationReport(measured=False, reason="No trajectory step carries citations.")
    verifiable = n - counts["unverifiable"]
    grounded = counts["exact"] + counts["offset_mismatch"] + counts["found_no_offsets"]
    return StepCitationReport(
        measured=True,
        n_spans=n,
        status_counts=counts,
        by_action_type={k: v for k, v in sorted(by_type.items())},
        grounded=rnd.proportion(grounded, verifiable, z),
        exact=rnd.proportion(counts["exact"], with_offsets, z),
        problems=problems[:max_listed],
        truncated=len(problems) > max_listed,
    )


# ---------------------------------------------------------------- step silent failures


def step_silent_report(records: list[EvalRecord], threshold: float, tol: float, subgroup_columns: list[str],
                       max_listed: int, rnd: Rounder, z: float) -> StepSilentReport:
    with_conf = confident = 0
    kinds: Counter[str] = Counter({"wrong_decision": 0, "wrong_fact": 0})
    by_sub: dict[str, Counter[str]] = {c: Counter() for c in subgroup_columns}
    ids: list[str] = []
    for rec in sorted(records, key=lambda r: r.record_id):
        gold = rec.gold
        for step in rec.trajectory:
            if step.confidence is None:
                continue
            with_conf += 1
            if step.confidence < threshold:
                continue
            confident += 1
            wrong_decision = step.effect == "decide" and step.label is not None and step.label != gold.label  # type: ignore[union-attr]
            wrong_fact = bool(step.facts and gold.facts and any(  # type: ignore[union-attr]
                name in gold.facts and not fact_matches(v, gold.facts[name], tol)  # type: ignore[union-attr]
                for name, v in step.facts.items()))
            if not (wrong_decision or wrong_fact):
                continue
            if wrong_decision:
                kinds["wrong_decision"] += 1
            if wrong_fact:
                kinds["wrong_fact"] += 1
            for col in subgroup_columns:
                by_sub[col][rec.subgroup_fields.get(col) or "(missing)"] += 1
            ids.append(f"{rec.record_id}/{step.step_id}")
    if with_conf == 0:
        return StepSilentReport(measured=False, reason="No trajectory step carries a confidence score.")
    return StepSilentReport(
        measured=True,
        threshold=rnd(threshold),
        n_with_confidence=with_conf,
        n_confident=confident,
        n_silent=len(ids),
        rate_among_confident=rnd.proportion(len(ids), confident, z),
        by_kind=dict(kinds),
        by_subgroup={c: dict(sorted(v.items())) for c, v in by_sub.items()},
        step_ids=ids[:max_listed],
        truncated=len(ids) > max_listed,
    )


# ---------------------------------------------------------------- errors


def error_summary(records: list[EvalRecord]) -> ErrorSummary:
    steps_err = runs_err = decided_after = 0
    for rec in records:
        first_err = next((i for i, s in enumerate(rec.trajectory) if s.error is not None), None)
        steps_err += sum(1 for s in rec.trajectory if s.error is not None)
        if first_err is not None:
            runs_err += 1
            if any(s.effect == "decide" for s in rec.trajectory[first_err + 1:]):
                decided_after += 1
    return ErrorSummary(n_steps_with_error=steps_err, n_runs_with_error=runs_err,
                        n_runs_decided_after_error=decided_after)


# ---------------------------------------------------------------- summary


def trajectory_summary(
    all_records: list[EvalRecord],
    scored: list[EvalRecord],
    verification_counts: dict[str, Optional[VerificationCounts]],
    sources: dict[str, str],
    threshold: float,
    tol: float,
    subgroup_columns: list[str],
    max_listed: int,
    rnd: Rounder,
    z: float,
) -> TrajectorySummary:
    n_steps = sum(len(r.trajectory) for r in all_records)
    n_with = sum(1 for r in all_records if r.trajectory)
    if n_steps == 0:
        return TrajectorySummary(n_records_with_steps=0, n_steps=0)
    with_steps = [r for r in scored if r.trajectory]
    ver = verification_report(with_steps, verification_counts, max_listed, rnd, z)
    per = persistence_report(with_steps, tol, max_listed, rnd, z)
    cit = step_citation_report(with_steps, sources, max_listed, rnd, z)
    sil = step_silent_report(with_steps, threshold, tol, subgroup_columns, max_listed, rnd, z)
    return TrajectorySummary(
        n_records_with_steps=n_with,
        n_steps=n_steps,
        scored=any(x.measured for x in (ver, per, cit, sil)),
        verification=ver,
        persistence=per,
        step_citations=cit,
        step_silent_failures=sil,
        # Errors are counted, not scored, so they cover every run with steps: a failure that
        # left the run without an answer is exactly the kind worth seeing.
        errors=error_summary([r for r in all_records if r.trajectory]),
    )
