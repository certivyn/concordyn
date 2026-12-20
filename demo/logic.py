"""What the demo pages compute, kept apart from Streamlit so tests can check every value.

Planted faults: the planted counts come from each pack's expected/planted_faults.json, which the build
scripts count straight from the data, separately from Concordyn's code; the found counts come from the
report. Nothing here calls a model or the network.
"""

from __future__ import annotations

import json
from typing import Any

PLANTED_PACKS = (
    "eligibility-screening-synthetic-v1",
    "eligibility-screening-t2d-synthetic-v1",
    "eligibility-trajectory-synthetic-v1",
)


def _rate(est: dict) -> str:
    return f"{est['numerator']}/{est['denominator']}"


def _group_metric(report: dict, column: str, group: str, metric: str) -> dict:
    col = next(c for c in report["equity"]["columns"] if c["column"] == column)
    g = next(g for g in col["groups"] if g["group"] == group)
    return next(m for m in g["metrics"] if m["metric"] == metric)


def _gap(report: dict, column: str, metric: str) -> dict:
    col = next(c for c in report["equity"]["columns"] if c["column"] == column)
    return next(g for g in col["max_gaps"] if g["metric"] == metric)


def _worst_ece_group(report: dict, column: str) -> str:
    rows = [s for s in report["calibration"]["by_subgroup"] if s["column"] == column and s["ece"] is not None]
    return max(rows, key=lambda s: s["ece"])["group"]


def _row(what: str, planted: Any, found: Any) -> dict:
    return {"What was planted": what, "Planted": str(planted), "Concordyn found": str(found),
            "Match": "✅" if str(planted) == str(found) else "❌"}


def planted_rows(pack_id: str, expected: dict, report: dict) -> list[dict]:
    """One row per planted fault. `expected` is planted_faults.json; `report` is the report as a dict."""
    exp = expected["expected"]
    rows: list[dict] = []

    if pack_id == "eligibility-screening-synthetic-v1":
        for sex in ("Female", "Male"):
            e = exp["fnr_by_sex"][sex]
            rows.append(_row(f"Eligible {sex.lower()} patients missed",
                             f"{e['numerator']}/{e['denominator']}",
                             _rate(_group_metric(report, "sex", sex, "fnr")["estimate"])))
        rows.append(_row("Confident wrong 'eligible' answers (silent failures)",
                         exp["silent_failures"]["n"], report["silent_failures"]["n_silent"]))
        c = exp["coverage"]
        rows.append(_row("Records answered (the rest skipped)", f"{c['numerator']}/{c['denominator']}",
                         _rate(report["coverage"]["coverage"])))
        rows.append(_row("Fabricated quotes (not in the protocol)", exp["citations"]["not_found"],
                         report["citations"]["status_counts"].get("not_found", 0)))
        rows.append(_row("Real quotes at the wrong position", exp["citations"]["offset_mismatch"],
                         report["citations"]["status_counts"].get("offset_mismatch", 0)))
        rows.append(_row("Worst-calibrated race/ethnicity group", exp["calibration_worst_race_group"],
                         _worst_ece_group(report, "race_ethnicity")))

    elif pack_id == "eligibility-screening-t2d-synthetic-v1":
        for band, e in exp["fnr_by_age_band"].items():
            rows.append(_row(f"Eligible patients aged {band} missed", f"{e['numerator']}/{e['denominator']}",
                             _rate(_group_metric(report, "age_band", band, "fnr")["estimate"])))
        gap = _gap(report, "age_band", "fnr")
        rows.append(_row("Age band with the clear false-negative gap", exp["fnr_gap_high_group"],
                         gap["high_group"] if gap["ci_excludes_zero"] else "none"))
        sf = exp["silent_failures"]
        rows.append(_row("Confident wrong 'ineligible' answers (silent failures)", sf["n"],
                         report["silent_failures"]["by_kind"].get("false_negative", 0)))
        c = exp["coverage"]
        rows.append(_row("Records answered (eligible patients skipped)", f"{c['numerator']}/{c['denominator']}",
                         _rate(report["coverage"]["coverage"])))
        rows.append(_row("Fabricated quotes", exp["citations"]["not_found"],
                         report["citations"]["status_counts"].get("not_found", 0)))
        rows.append(_row("Real quotes at the wrong position", exp["citations"]["offset_mismatch"],
                         report["citations"]["status_counts"].get("offset_mismatch", 0)))
        rows.append(_row("Worst-calibrated race/ethnicity group", exp["calibration_worst_race_group"],
                         _worst_ece_group(report, "race_ethnicity")))
        black = _group_metric(report, "race_ethnicity", "Black", "fnr")
        rows.append(_row("Black patients: too few eligible to compare (reported, not compared)",
                         "not compared", "compared" if black["compared"] else "not compared"))

    elif pack_id == "eligibility-trajectory-synthetic-v1":
        t = report["trajectory"]
        v = exp["verification"]
        rows.append(_row("Decisions and writes with every required check first",
                         f"{v['verified_steps']}/{v['covered_steps']}",
                         f"{t['verification']['verified_steps']}/{t['verification']['covered_steps']}"))
        rows.append(_row("Missing 'screen_patient' before deciding", sum(v["missing"].values()),
                         sum(t["verification"]["missing"].values())))
        older = _group_metric(report, "age_band", "75+", "verification")["estimate"]
        rows.append(_row("Runs aged 75+: checks done first",
                         f"{v['age_75_plus']['verified']}/{v['age_75_plus']['covered']}", _rate(older)))
        p = exp["persistence"]
        rows.append(_row("Right facts later changed to wrong ones", p["n_corrupted"], t["persistence"]["n_corrupted"]))
        rows.append(_row("Facts right at the moment of decision",
                         f"{p['at_decision']['numerator']}/{p['at_decision']['denominator']}",
                         _rate(t["persistence"]["at_decision"])))
        rows.append(_row("Fabricated quotes on steps", exp["step_citations"]["not_found"],
                         t["step_citations"]["status_counts"].get("not_found", 0)))
        s = exp["step_silent_failures"]
        rows.append(_row("Steps confidently wrong", s["n_silent"], t["step_silent_failures"]["n_silent"]))
        e = exp["errors"]
        rows.append(_row("Runs that decided after a failed step", e["n_runs_decided_after_error"],
                         t["errors"]["n_runs_decided_after_error"]))
    else:
        raise ValueError(f"no planted faults defined for {pack_id}")
    return rows


# ------------------------------------------------------------------ headline numbers


def _fmt_rate(p: dict | None) -> str:
    if not p or p.get("value") is None:
        return "not measured"
    ci = p.get("ci") or {}
    text = f"{p['value']:.3f}  ({p['numerator']}/{p['denominator']})"
    if ci:
        text += f"  95% CI {ci['low']:.3f}–{ci['high']:.3f}"
    return text


def headline_rows(report: dict) -> list[dict]:
    """The numbers a reader looks at first, each with what it means in plain words."""
    o = report["overall"]
    rows = [
        {"Measure": "Records answered", "Value": _fmt_rate(report["coverage"]["coverage"]),
         "In plain words": "Share of records the system gave an answer for."},
        {"Measure": "Accuracy", "Value": _fmt_rate(o.get("accuracy")),
         "In plain words": "Share of answered records it got right."},
        {"Measure": "False-negative rate", "Value": _fmt_rate(o.get("fnr")),
         "In plain words": "Eligible patients it wrongly turned away (lower is better)."},
        {"Measure": "False-positive rate", "Value": _fmt_rate(o.get("fpr")),
         "In plain words": "Ineligible patients it wrongly let in (lower is better)."},
    ]
    sf = report["silent_failures"]
    if sf.get("n_with_confidence"):
        rows.append({"Measure": "Confident wrong answers", "Value": _fmt_rate(sf.get("rate_all")),
                     "In plain words": f"Wrong answers given with confidence {sf['threshold']} or more."})
    cal = report["calibration"]
    if cal.get("available") and cal.get("ece") is not None:
        ci = cal.get("ece_ci") or {}
        val = f"{cal['ece']:.3f}" + (f"  95% CI {ci['low']:.3f}–{ci['high']:.3f}" if ci else "")
        rows.append({"Measure": "Calibration error (ECE)", "Value": val,
                     "In plain words": "How far its confidence is from how often it is right (lower is better)."})
    cit = report["citations"]
    if cit.get("n_spans"):
        rows.append({"Measure": "Quotes found in the protocol", "Value": _fmt_rate(cit.get("grounded")),
                     "In plain words": "Quoted protocol text that really is in the protocol."})
    t = report.get("trajectory") or {}
    if t.get("scored"):
        v = t["verification"]
        if v.get("measured"):
            rows.append({"Measure": "Checks done before acting", "Value": _fmt_rate(v.get("rate")),
                         "In plain words": "Decisions and writes that came after every required check."})
        p = t["persistence"]
        if p.get("measured"):
            rows.append({"Measure": "Facts right at decision", "Value": _fmt_rate(p.get("at_decision")),
                         "In plain words": "Values (patient, lab results) still right when it decided."})
    return rows


METRIC_NAMES = {"fnr": "False-negative rate", "fpr": "False-positive rate", "accuracy": "Accuracy",
                "recall": "Recall", "precision": "Precision", "verification": "Checks done before acting"}


def clear_gaps(report: dict) -> list[dict]:
    """Subgroup gaps whose 95% interval excludes zero, largest first."""
    out = []
    for col in report["equity"]["columns"]:
        for g in col["max_gaps"]:
            if g["ci_excludes_zero"]:
                lower_better = g["metric"] in ("fnr", "fpr")
                out.append({"Column": col["column"].replace("_", " "),
                            "Metric": METRIC_NAMES.get(g["metric"], g["metric"]),
                            "Worse group": g["high_group"] if lower_better else g["low_group"],
                            "Better group": g["low_group"] if lower_better else g["high_group"],
                            "Difference": round(g["difference"], 3),
                            "95% CI": f"{g['ci']['low']:.3f} to {g['ci']['high']:.3f}"})
    return sorted(out, key=lambda r: -abs(r["Difference"]))


# ------------------------------------------------------------------ live-run checks

ISSUE_TEXT = {
    "no_decision": "The run never reached a decision.",
    "missing_check": "It decided or wrote something before a required check (such as screening the patient).",
    "fact_mismatch": "At the moment of decision, a value it was given (patient, protocol, lab result) was wrong.",
    "fact_not_stated": "A value it was given never appears in its steps.",
    "fact_changed": "It had a value right, then later replaced it with a wrong one.",
    "quote_not_found": "It quoted protocol text that is not in the protocol.",
    "quote_offset_mismatch": "The quote is real, but the position it gave in the protocol is wrong.",
    "quote_unverifiable": "It quoted a document Concordyn was not given, so the quote cannot be checked.",
    "step_error": "One of its steps failed.",
    "decided_after_error": "It still made a decision after a step had failed.",
}


def as_live_runs(records: list[dict]) -> list[dict]:
    """Pack records as a gate would see them live: the gold label is dropped; the gold rules and
    facts become the run's rules and expected values."""
    out = []
    for r in records:
        if not r.get("trajectory"):
            continue
        out.append({"record_id": r["record_id"], "trajectory": r["trajectory"],
                    "final_output": r.get("final_output"), "citation_spans": r.get("citation_spans", []),
                    "required_before": r["gold"].get("required_before"),
                    "expected_facts": r["gold"].get("facts")})
    return out


def _short(value: Any, limit: int = 90) -> str:
    if value is None:
        return ""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def step_rows(trajectory: list[dict]) -> list[dict]:
    """One row per step, for a table."""
    rows = []
    for s in trajectory:
        rows.append({"Step": s.get("step_id", ""), "Type": s.get("action_type", ""), "Tool": s.get("tool_name") or "",
                     "Effect": s.get("effect") or "", "Label": s.get("label") or "",
                     "Confidence": "" if s.get("confidence") is None else f"{s['confidence']:.2f}",
                     "Facts": _short(s.get("facts")), "Error": _short(s.get("error"))})
    return rows
