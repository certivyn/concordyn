"""Human-readable Markdown version of an EvaluationReport."""

from __future__ import annotations

from typing import Optional

from concordyn.schemas.report import EvaluationReport, Proportion


def _f(x: Optional[float], d: int = 3) -> str:
    return "—" if x is None else f"{x:.{d}f}"


def _p(p: Optional[Proportion], d: int = 3) -> str:
    if p is None:
        return "—"
    if p.value is None:
        return f"— (0/{p.denominator})"
    ci = f"; CI {_f(p.ci.low, d)}–{_f(p.ci.high, d)}" if p.ci else ""
    return f"{_f(p.value, d)} ({p.numerator}/{p.denominator}{ci})"


def to_markdown(r: EvaluationReport) -> str:
    pv = r.provenance
    level = int(round(r.config.get("ci_level", 0.95) * 100))
    title = " / ".join(x for x in (pv.pack_id, pv.run_id) if x) or "custom records"
    out: list[str] = [f"# Concordyn report: {title}", ""]
    out += [
        "> **What this measures:** agreement between the agent's answers and the supplied gold labels. "
        "It is not a measure of clinical truth. See *Limitations* at the end.",
        "",
        f"- Concordyn {pv.concordyn_version}, schema {pv.schema_version}",
        f"- Data origin: **{pv.data_origin}**" + (f"; gold labels: {pv.gold_label_source}" if pv.gold_label_source else ""),
        f"- Input fingerprint (SHA-256): `{pv.input_sha256[:16]}…`",
        f"- Intervals are {level}% (Wilson for rates, Newcombe for differences, bootstrap for ECE).",
        "",
    ]

    c = r.coverage
    out += ["## Coverage", "",
            f"{c.n_scored} of {c.n_with_gold} records with gold labels were answered and scored "
            f"(coverage {_p(c.coverage)}). {c.n_records} records in total.", ""]

    o = r.overall
    out += ["## Overall agreement", "", "| Metric | Value |", "|---|---|", f"| Accuracy | {_p(o.accuracy)} |"]
    if o.positive_label is not None:
        out += [
            f"| Precision | {_p(o.precision)} |",
            f"| Recall | {_p(o.recall)} |",
            f"| F1 | {_f(o.f1)} |",
            f"| False-negative rate | {_p(o.fnr)} |",
            f"| False-positive rate | {_p(o.fpr)} |",
            f"| Counts | TP {o.tp} · FP {o.fp} · TN {o.tn} · FN {o.fn} (positive = `{o.positive_label}`) |",
        ]
    else:
        out += [f"| Macro precision | {_f(o.macro_precision)} |", f"| Macro recall | {_f(o.macro_recall)} |",
                f"| Macro F1 | {_f(o.macro_f1)} |"]
    out.append("")

    e = r.equity
    out += ["## Subgroup equity", "",
            f"Metrics: {', '.join(e.metrics)}. A group is compared on a metric only when that metric's own "
            f"denominator is at least {e.min_denominator}; smaller groups are shown but marked *too few to compare*: nothing is known about their gap.", ""]
    for col in e.columns:
        out += [f"### {col.column}", ""]
        if col.n_missing:
            out += [f"{col.n_missing} records have no value for this column and are left out (no imputation).", ""]
        header = "| Group | n | " + " | ".join(e.metrics) + " |"
        out += [header, "|" + "---|" * (2 + len(e.metrics))]
        for g in col.groups:
            cells = []
            for m in g.metrics:
                s = _p(m.estimate)
                cells.append(s if m.compared else f"{s} *too few to compare: {m.estimate.denominator}, needs {e.min_denominator}*")
            out.append(f"| {g.group} | {g.n} | " + " | ".join(cells) + " |")
        out.append("")
        for gap in col.max_gaps:
            verdict = "**clear gap**" if gap.ci_excludes_zero else "no clear gap"
            out.append(
                f"- Largest {gap.metric} gap: {gap.high_group} {_f(gap.high_value)} vs {gap.low_group} "
                f"{_f(gap.low_value)}, difference {_f(gap.difference)} (CI {_f(gap.ci.low)} to {_f(gap.ci.high)}): {verdict}"
            )
        if col.max_gaps:
            out.append("")

    cal = r.calibration
    out += ["## Calibration", ""]
    if not cal.available:
        out += [n for n in cal.notes] + [""]
    else:
        ci = f" (CI {_f(cal.ece_ci.low)}–{_f(cal.ece_ci.high)})" if cal.ece_ci else ""
        out += [
            f"- Expected calibration error: **{_f(cal.ece)}**{ci}; Brier score {_f(cal.brier)}; "
            f"based on `{cal.basis}` for {cal.n} records, {cal.n_distinct_probabilities} distinct values.",
            f"- Informative: **{'yes' if cal.informative else 'no'}**",
        ]
        out += [f"- {n}" for n in cal.notes]
        out += ["", "| Bin | Range | n | Mean predicted | Observed |", "|---|---|---|---|---|"]
        for b in cal.bins:
            if b.n:
                out.append(f"| {b.bin} | {_f(b.low, 1)}–{_f(b.high, 1)} | {b.n} | {_f(b.mean_predicted)} | {_f(b.observed_rate)} |")
        if cal.by_subgroup:
            out += ["", "ECE by subgroup (groups with at least the minimum count):", "",
                    "| Column | Group | n | ECE |", "|---|---|---|---|"]
            out += [f"| {s.column} | {s.group} | {s.n} | {_f(s.ece)} |" for s in cal.by_subgroup]
        out.append("")

    sf = r.silent_failures
    out += ["## Silent failures", "",
            f"Wrong answers given with confidence ≥ {_f(sf.threshold, 2)}: **{sf.n_silent}** "
            f"({_p(sf.rate_among_confident)} of confident answers; {_p(sf.rate_all)} of all scored).", ""]
    if sf.n_silent:
        out.append("By kind: " + ", ".join(f"{k} {v}" for k, v in sf.by_kind.items()))
        for col, counts in sf.by_subgroup.items():
            if counts:
                out.append(f"By {col}: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
        listed = ", ".join(sf.record_ids)
        out += ["", f"Records: {listed}" + (" (list truncated)" if sf.truncated else ""), ""]
    if sf.n_with_confidence == 0:
        out += ["No confidence scores were supplied, so silent failures could not be detected.", ""]

    ct = r.citations
    out += ["## Citation grounding", ""]
    if ct.n_spans == 0:
        out += ["No citations were supplied (not scored as a failure).", ""]
    else:
        out += [
            f"{ct.n_spans} cited spans from {ct.n_records_with_citations} records. "
            f"Quote found in source: {_p(ct.grounded)}. Exact position correct: {_p(ct.exact)}.",
            "",
            "| Status | Count |", "|---|---|",
        ]
        out += [f"| {k} | {v} |" for k, v in ct.status_counts.items()]
        out += ["", "This checks that quotes exist in the source. It does not check that they support the decision.", ""]

    ga = r.gold_agreement
    out += ["## Gold-label agreement", ""]
    if not ga.available:
        out += ["Not measured: records carry a single gold label. With two or more annotator labels per record, "
                "Concordyn reports how much annotators agree and how the score changes on undisputed records.", ""]
    else:
        out += [
            f"- Records with ≥2 annotations: {ga.n_records_with_annotations}",
            f"- Mean pairwise agreement: {_f(ga.mean_pairwise_agreement)}; Fleiss' kappa: {_f(ga.fleiss_kappa)}",
            f"- Records where annotators disagreed: {ga.n_non_unanimous}; gold differs from annotator majority: {ga.n_gold_differs_from_majority}",
        ]
        if ga.unanimous_only is not None:
            out.append(f"- Accuracy on unanimous records only: {_p(ga.unanimous_only.accuracy)}")
        out += [f"- {n}" for n in ga.notes] + [""]

    t = r.trajectory
    if t.n_steps:
        out += ["## Agent runs (trajectories)", "", f"{t.n_steps} steps in {t.n_records_with_steps} records. {t.note}", ""]
        v = t.verification
        if v is not None:
            out += ["### Checks before acting", ""]
            if v.measured:
                out.append(f"Consequential steps (decide or write) with every required check done first: **{_p(v.rate)}**.")
                if v.missing:
                    out.append("Missing checks: " + "; ".join(f"{k}: {n}" for k, n in v.missing.items()) + ".")
                if v.record_ids:
                    out.append(f"Runs: {', '.join(v.record_ids)}" + (" (list truncated)" if v.truncated else ""))
            else:
                out.append(f"Not measured: {v.reason}")
            out.append("")
        p = t.persistence
        if p is not None:
            out += ["### Facts kept right", ""]
            if p.measured:
                out += [
                    f"- Acquired facts never changed to a wrong value later: **{_p(p.persistence)}**",
                    f"- Facts right at the moment of decision: **{_p(p.at_decision)}**",
                    f"- Gold facts never stated by the agent: {p.n_never_stated} (not scored as wrong)",
                    "",
                    "| Fact | Gold | Acquired | Corrupted | Never stated | Right at decision |",
                    "|---|---|---|---|---|---|",
                ]
                out += [f"| {k} | {s.gold} | {s.acquired} | {s.corrupted} | {s.never_stated} | "
                        f"{s.correct_at_decision}/{s.stated_at_decision} |" for k, s in p.by_fact.items()]
            else:
                out.append(f"Not measured: {p.reason}")
            out.append("")
        c = t.step_citations
        if c is not None:
            out += ["### Step citations", ""]
            if c.measured:
                out.append(f"{c.n_spans} quotes on steps. Found in source: {_p(c.grounded)}. Exact position: {_p(c.exact)}. "
                           + ", ".join(f"{k} {n}" for k, n in c.status_counts.items() if n) + ".")
            else:
                out.append(f"Not measured: {c.reason}")
            out.append("")
        s = t.step_silent_failures
        if s is not None:
            out += ["### Confident wrong steps", ""]
            if s.measured:
                out.append(f"Steps wrong at confidence ≥ {_f(s.threshold, 2)}: **{s.n_silent}** "
                           f"({_p(s.rate_among_confident)} of confident steps). "
                           + ", ".join(f"{k} {n}" for k, n in s.by_kind.items()) + ".")
            else:
                out.append(f"Not measured: {s.reason}")
            out.append("")
        e = t.errors
        if e is not None and e.n_steps_with_error:
            out += ["### Errors", "", f"{e.n_steps_with_error} failed steps in {e.n_runs_with_error} runs; "
                    f"{e.n_runs_decided_after_error} runs still reached a decision afterwards.", ""]

    if r.warnings:
        out += ["## Warnings", ""] + [f"- **{w.code}**: {w.message}" for w in r.warnings] + [""]

    out += ["## Limitations", ""] + [f"- {lim}" for lim in r.limitations] + [""]
    return "\n".join(out)
