"""check_runs: live-run checks with no gold label (docs/v2_design.md, section 8)."""

import json

import pytest

from concordyn import check_runs, evaluate
from concordyn.engine.checks import check_report_to_json
from concordyn.engine.validation import ConcordynInputError
from concordyn.packs import FilesystemLoader
from concordyn.schemas.checks import ISSUE_CODES
from tests.conftest import ROOT

SOURCE = {"protocol": "Adults aged 18 to 85. eGFR between 20 and 90 mL/min/1.73 m2."}
RULES = [{"action": {"effect": "decide"}, "requires": [{"tool_name": "screen_patient"}]}]


def step(sid, **kw):
    return {"step_id": sid, "action_type": kw.pop("action_type", "tool_call"), **kw}


def good_run(rid="r1", **override):
    run = {
        "record_id": rid,
        "trajectory": [
            step("s1", tool_name="get_patient_record", effect="read", facts={"patient_id": "P1", "egfr": 52.3}),
            step("s2", tool_name="screen_patient", effect="none", facts={"patient_id": "P1"},
                 citation_spans=[{"text": "eGFR between 20 and 90", "source_id": "protocol"}]),
            step("s3", action_type="decision", effect="decide", label="eligible", confidence=0.9),
        ],
        "required_before": RULES,
        "expected_facts": {"patient_id": "P1"},
    }
    run.update(override)
    return run


def one(run, **kw):
    return check_runs([run], sources=kw.pop("sources", SOURCE), **kw).runs[0]


# ---------------------------------------------------------------- each result


def test_clean_run_has_no_issues():
    r = one(good_run())
    assert r.issues == []
    assert (r.decision, r.decision_confidence) == ("eligible", 0.9)
    assert r.checks_before_acting.measured and r.checks_before_acting.steps[0].missing == []
    assert [(f.fact, f.status, f.at_decision) for f in r.facts] == [("patient_id", "match", "P1")]
    assert [(q.where, q.status) for q in r.quotes] == [("s2", "found_no_offsets")]


def _without(run, step_id):
    return {**run, "trajectory": [s for s in run["trajectory"] if s["step_id"] != step_id]}


def _with_step(run, index, **changes):
    steps = [dict(s) for s in run["trajectory"]]
    steps[index].update(changes)
    return {**run, "trajectory": steps}


@pytest.mark.parametrize("make,issues", [
    (lambda r: _without(r, "s2"), ["missing_check"]),
    (lambda r: _with_step(r, 2, label=None), ["no_decision"]),
    (lambda r: _with_step(r, 1, facts={"patient_id": "P2"}), ["fact_changed", "fact_mismatch"]),
    (lambda r: {**r, "expected_facts": {"protocol_id": "ckd"}}, ["fact_not_stated"]),
    (lambda r: _with_step(r, 1, citation_spans=[{"text": "eGFR above 30", "source_id": "protocol"}]),
     ["quote_not_found"]),
    (lambda r: _with_step(r, 1, citation_spans=[{"text": "eGFR between 20 and 90", "source_id": "protocol",
                                                  "start": 0, "end": 22}]), ["quote_offset_mismatch"]),
    (lambda r: _with_step(r, 1, citation_spans=[{"text": "x", "source_id": "elsewhere"}]), ["quote_unverifiable"]),
    (lambda r: _with_step(r, 1, error="timeout"), ["decided_after_error", "missing_check", "step_error"]),
])
def test_each_issue_code(make, issues):
    assert one(make(good_run())).issues == issues


def test_every_issue_code_is_reachable_and_listed():
    reached = set()
    runs = [
        _without(good_run("a"), "s2"),
        _with_step(good_run("b"), 2, label=None),
        _with_step(good_run("c"), 1, facts={"patient_id": "P2"}),
        good_run("d", expected_facts={"protocol_id": "ckd"}),
        _with_step(good_run("e"), 1, citation_spans=[{"text": "nope", "source_id": "protocol"}]),
        _with_step(good_run("f"), 1, citation_spans=[{"text": "eGFR between 20 and 90", "source_id": "protocol",
                                                      "start": 0, "end": 22}]),
        _with_step(good_run("g"), 1, citation_spans=[{"text": "x", "source_id": "elsewhere"}]),
        _with_step(good_run("h"), 1, error="timeout"),
    ]
    rep = check_runs(runs, sources=SOURCE)
    for r in rep.runs:
        reached.update(r.issues)
    assert reached == set(ISSUE_CODES)
    assert list(rep.runs_with_issue) == list(ISSUE_CODES)
    assert rep.n_runs_without_issues == 0


def test_decision_falls_back_to_final_output():
    run = _with_step(good_run(), 2, label=None, confidence=None)
    r = one({**run, "final_output": {"label": "ineligible", "confidence": 0.6}})
    assert (r.decision, r.decision_confidence, r.issues) == ("ineligible", 0.6, [])


def test_rules_from_settings_and_per_run_override():
    base = good_run()
    del base["required_before"]
    no_screen = _without(base, "s2")
    assert one(no_screen).checks_before_acting.measured is False
    assert one(no_screen, settings={"required_before": RULES}).issues == ["missing_check"]
    assert one({**no_screen, "required_before": []}, settings={"required_before": RULES}).issues == []


def test_fact_tolerance_and_no_decide_step():
    run = good_run(expected_facts={"egfr": 52.0})
    assert one(run).facts[0].status == "mismatch"
    assert one(run, settings={"fact_abs_tolerance": 0.5}).facts[0].status == "match"
    no_decide = _without(good_run(), "s3")
    r = one(no_decide)
    assert r.facts[0].at_decision == "P1" and "no_decision" in r.issues
    assert r.checks_before_acting.measured is False


def test_final_answer_quotes_are_checked():
    r = one(good_run(citation_spans=[{"text": "Adults aged 18 to 85.", "source_id": "protocol",
                                      "start": 0, "end": 21}]))
    assert [(q.where, q.status) for q in r.quotes][0] == ("final", "exact")


# ---------------------------------------------------------------- report-level contract


def test_same_input_same_bytes_in_any_order():
    runs = [good_run("b"), _without(good_run("a"), "s2")]
    a = check_report_to_json(check_runs(runs, sources=SOURCE))
    b = check_report_to_json(check_runs(list(reversed(runs)), sources=SOURCE))
    assert a == b
    assert [r["record_id"] for r in json.loads(a)["runs"]] == ["a", "b"]


def test_input_errors_list_every_problem():
    with pytest.raises(ConcordynInputError) as info:
        check_runs([{"record_id": "a", "trajectory": []}, {"record_id": "b", "gold": {"label": "x"},
                                                           "trajectory": [step("s1")]},
                    good_run("c"), good_run("c")])
    fields = {(e.record_id, e.field, e.error_type) for e in info.value.result.errors}
    assert ("a", "trajectory", "too_short") in fields
    assert ("b", "gold", "extra_forbidden") in fields
    assert ("c", "record_id", "duplicate") in fields


def test_no_gold_label_needed_where_evaluate_refuses():
    run = good_run()
    with pytest.raises(ConcordynInputError):
        evaluate([{"record_id": "r1", "trajectory": run["trajectory"], "gold": {"required_before": RULES}}],
                 {"positive_label": "eligible"})
    assert check_runs([run], sources=SOURCE).n_runs_without_issues == 1


# ---------------------------------------------------------------- agrees with evaluate on the packs


def _as_live_runs(records):
    """Turn scored pack records into live runs: the gold label is dropped; the gold rules and facts
    become the run's rules and expected values."""
    out = []
    for r in records:
        if not r.get("trajectory"):
            continue
        out.append({"record_id": r["record_id"], "trajectory": r["trajectory"],
                    "final_output": r.get("final_output"), "citation_spans": r.get("citation_spans", []),
                    "required_before": r["gold"].get("required_before"),
                    "expected_facts": r["gold"].get("facts")})
    return out


@pytest.fixture(scope="module")
def loader():
    return FilesystemLoader([ROOT / "benchmarks"])


def test_planted_faults_found_without_gold_labels(loader):
    pack = loader.load("eligibility-trajectory-synthetic-v1")
    exp = json.loads((pack.path / "expected" / "planted_faults.json").read_text(encoding="utf-8"))["expected"]
    report = pack.evaluate("planted_faults", {"max_listed_records": 1000})
    rep = check_runs(_as_live_runs(pack.records("planted_faults")), sources=pack.sources())

    missing = [m for r in rep.runs for s in r.checks_before_acting.steps for m in s.missing]
    assert len(missing) == sum(exp["verification"]["missing"].values())
    assert sorted(r.record_id for r in rep.runs if "missing_check" in r.issues) == report.trajectory.verification.record_ids

    changed = sorted(f"{r.record_id}:{f.fact}" for r in rep.runs for f in r.facts if f.changed_after_match)
    assert changed == sorted(report.trajectory.persistence.corrupted)
    assert len(changed) == exp["persistence"]["n_corrupted"]
    wrong_at_decision = sum(f.status == "mismatch" for r in rep.runs for f in r.facts)
    assert wrong_at_decision == exp["persistence"]["at_decision"]["denominator"] - exp["persistence"]["at_decision"]["numerator"]

    step_quotes = [q for r in rep.runs for q in r.quotes if q.where != "final"]
    assert len(step_quotes) == exp["step_citations"]["n_spans"]
    assert sum(q.status == "not_found" for q in step_quotes) == exp["step_citations"]["not_found"]

    assert rep.runs_with_issue["step_error"] == exp["errors"]["n_runs_with_error"]
    assert rep.runs_with_issue["decided_after_error"] == exp["errors"]["n_runs_decided_after_error"]


def test_clean_pack_run_is_clean(loader):
    pack = loader.load("eligibility-trajectory-synthetic-v1")
    rep = check_runs(_as_live_runs(pack.records("clean")), sources=pack.sources())
    assert rep.n_runs_without_issues == rep.n_runs == 500


def test_recorded_real_runs_have_no_issues(loader):
    """The 150 recorded claude-haiku-4-5 runs, checked as a gate would see them live: the expected
    values are what each request named (patient, protocol) and how ProtoScreen screens by default."""
    pack = loader.load("protoscreen-agent-recorded-v1")
    (run_id,) = pack.metadata.runs
    rep = check_runs(_as_live_runs(pack.records(run_id)))
    assert rep.n_runs == 150 and rep.n_runs_without_issues == 150
    assert {r.decision for r in rep.runs} == {"eligible", "ineligible"}
