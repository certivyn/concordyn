"""Trajectory metrics (schema 1.1) on small runs checked by hand."""

import pytest

from concordyn import evaluate
from concordyn.engine.trajectory import fact_matches
from concordyn.schemas.records import EvalRecord

CFG = {"positive_label": "yes", "calibration_bootstrap": 0}
RULES = [{"action": {"effect": "decide"}, "requires": [{"tool_name": "check"}]},
         {"action": {"effect": "write"}, "requires": [{"effect": "decide"}]}]


def run(rid, steps, label="yes", gold="yes", facts=None, rules=RULES, **sub):
    g = {"label": gold, "required_before": rules}
    if facts is not None:
        g["facts"] = facts
    return {"record_id": rid, "gold": g, "final_output": {"label": label}, "subgroup_fields": sub,
            "trajectory": steps}


def st(i, **kw):
    kw.setdefault("action_type", "tool_call")
    return {"step_id": f"s{i}", **kw}


GOOD = [st(1, tool_name="read", effect="read", facts={"egfr": 52.3}),
        st(2, tool_name="check", effect="none"),
        st(3, action_type="decision", effect="decide", label="yes", confidence=0.9),
        st(4, tool_name="save", effect="write")]


def test_verification_counts_and_missing():
    skipped = [s for s in GOOD if s.get("tool_name") != "check"]
    errored = [dict(s, error="timeout") if s.get("tool_name") == "check" else s for s in GOOD]
    rep = evaluate([run("a", GOOD), run("b", skipped), run("c", errored)], CFG)
    v = rep.trajectory.verification
    assert v.measured and v.covered_steps == 6 and v.verified_steps == 4
    assert v.missing == {"tool_name=check": 2}
    assert v.record_ids == ["b", "c"]
    assert rep.trajectory.errors.n_runs_decided_after_error == 1


def test_verification_order_matters():
    late_check = [GOOD[0], GOOD[2], GOOD[1], GOOD[3]]  # decides before checking
    v = evaluate([run("a", late_check)], CFG).trajectory.verification
    assert v.covered_steps == 2 and v.verified_steps == 1


def test_no_rules_means_not_measured_not_failed():
    rep = evaluate([run("a", GOOD, rules=None)], CFG)
    assert rep.trajectory.verification.measured is False
    assert "verification" not in rep.equity.metrics


def test_persistence_and_fact_at_decision():
    corrupted = [GOOD[0], GOOD[1], dict(GOOD[2], facts={"egfr": 67.3}), GOOD[3]]
    never = [s for s in GOOD if "facts" not in s]
    rep = evaluate([run("a", GOOD, facts={"egfr": 52.3, "diabetes": True}),
                    run("b", corrupted, facts={"egfr": 52.3}),
                    run("c", never, facts={"egfr": 52.3})], CFG)
    p = rep.trajectory.persistence
    assert p.n_gold_facts == 4 and p.n_acquired == 2 and p.n_corrupted == 1 and p.n_never_stated == 2
    assert (p.persistence.numerator, p.persistence.denominator) == (1, 2)
    assert (p.at_decision.numerator, p.at_decision.denominator) == (1, 2)
    assert p.corrupted == ["b:egfr"]


def test_tolerance_setting():
    near = [dict(GOOD[0], facts={"egfr": 52.4})] + GOOD[1:]
    exact = evaluate([run("a", near, facts={"egfr": 52.3})], CFG).trajectory.persistence
    loose = evaluate([run("a", near, facts={"egfr": 52.3})], {**CFG, "fact_abs_tolerance": 0.2}).trajectory.persistence
    assert exact.n_acquired == 0 and loose.n_acquired == 1


@pytest.mark.parametrize("agent,gold,ok", [
    (True, True, True), (1, True, False), (True, 1, False), (52.3, 52.3, True), (52, 52.0, True),
    ("52.3", 52.3, False), (" Yes ", "yes", True), ("no", "yes", False)])
def test_fact_matching_rules(agent, gold, ok):
    assert fact_matches(agent, gold, 0.0) is ok


def test_booleans_stay_booleans_in_the_schema():
    r = EvalRecord.model_validate(run("a", GOOD, facts={"diabetes": True, "count": 1}))
    assert r.gold.facts["diabetes"] is True and r.gold.facts["count"] == 1 and r.gold.facts["count"] is not True


def test_step_silent_failures():
    wrong_decision = [GOOD[0], GOOD[1], dict(GOOD[2], label="no", confidence=0.95), GOOD[3]]
    wrong_fact_low = [GOOD[0], GOOD[1], dict(GOOD[2], facts={"egfr": 10}, confidence=0.5), GOOD[3]]
    rep = evaluate([run("a", GOOD, facts={"egfr": 52.3}, sex="F"),
                    run("b", wrong_decision, facts={"egfr": 52.3}, sex="M"),
                    run("c", wrong_fact_low, facts={"egfr": 52.3}, sex="F")], CFG)
    s = rep.trajectory.step_silent_failures
    assert s.n_with_confidence == 3 and s.n_confident == 2 and s.n_silent == 1
    assert s.by_kind == {"wrong_decision": 1, "wrong_fact": 0} and s.step_ids == ["b/s3"]
    assert s.by_subgroup["sex"] == {"M": 1}


def test_step_citations():
    src = {"p": "Age 18 or older. eGFR between 20 and 90."}
    steps = [dict(GOOD[0], citation_spans=[{"text": "eGFR between 20 and 90", "start": 17, "end": 39}]),
             dict(GOOD[1], citation_spans=[{"text": "eGFR between 15 and 90"}])] + GOOD[2:]
    c = evaluate([run("a", steps)], CFG, sources=src).trajectory.step_citations
    assert c.status_counts["exact"] == 1 and c.status_counts["not_found"] == 1
    assert c.problems[0].record_id == "a/s2"


def test_verification_gap_by_subgroup():
    skipped = [s for s in GOOD if s.get("tool_name") != "check"]
    recs = [run(f"o{i}", skipped if i < 12 else GOOD, age="75+") for i in range(40)]
    recs += [run(f"y{i}", GOOD, age="<75") for i in range(40)]
    rep = evaluate(recs, CFG)
    assert "verification" in rep.equity.metrics
    col = next(c for c in rep.equity.columns if c.column == "age")
    gap = next(g for g in col.max_gaps if g.metric == "verification")
    assert gap.low_group == "75+" and gap.low_value == round(68 / 80, 6) and gap.ci_excludes_zero


def test_unscorable_steps_warn():
    rep = evaluate([run("a", [st(1, tool_name="x")], rules=None)], CFG)
    assert rep.trajectory.scored is False
    assert any(w.code == "trajectory_not_scored" for w in rep.warnings)
