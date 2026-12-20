"""Subgroup rules: denominators, missing values, intersections."""

from concordyn import evaluate
from tests.conftest import rec

CFG = {"positive_label": "yes", "calibration_bootstrap": 0}


def _col(report, name):
    return next(c for c in report.equity.columns if c.column == name)


def _metric(col, group, metric):
    g = next(g for g in col.groups if g.group == group)
    return next(m for m in g.metrics if m.metric == metric)


def test_min_denominator_uses_the_metrics_own_denominator():
    # Group A: 200 records but only 5 gold positives -> too few for FNR, plenty for FPR.
    records = [rec(f"a{i}", "yes", "no", site="A") for i in range(5)]
    records += [rec(f"an{i}", "no", "no", site="A") for i in range(195)]
    records += [rec(f"b{i}", "yes", "yes", site="B") for i in range(40)]
    records += [rec(f"bn{i}", "no", "no", site="B") for i in range(160)]
    col = _col(evaluate(records, CFG), "site")
    fnr_a = _metric(col, "A", "fnr")
    assert fnr_a.estimate.denominator == 5 and not fnr_a.compared
    assert "5 < 30" in fnr_a.reason
    assert _metric(col, "A", "fpr").compared
    assert not any(m.metric == "fnr" for m in col.max_gaps)


def test_missing_subgroup_values_are_counted_not_imputed():
    records = [rec(f"r{i}", "yes", "yes", sex="F" if i % 2 else None) for i in range(60)]
    col = _col(evaluate(records, CFG), "sex")
    assert col.n_missing == 30
    assert [g.group for g in col.groups] == ["F"]


def test_planted_gap_is_found_with_interval():
    records = [rec(f"f{i}", "yes", "no" if i < 20 else "yes", sex="F") for i in range(80)]
    records += [rec(f"m{i}", "yes", "yes", sex="M") for i in range(80)]
    gap = next(g for g in _col(evaluate(records, CFG), "sex").max_gaps if g.metric == "fnr")
    assert gap.high_group == "F" and gap.difference == 0.25 and gap.ci_excludes_zero


def test_intersections_combine_columns():
    records = [rec(f"r{i}", "yes", "yes", sex="F" if i % 2 else "M", site="A" if i < 100 else "B")
               for i in range(200)]
    rep = evaluate(records, {**CFG, "intersections": [["sex", "site"]]})
    col = _col(rep, "sex × site")
    assert col.is_intersection
    assert sorted(g.group for g in col.groups) == ["F | A", "F | B", "M | A", "M | B"]


def test_unknown_subgroup_column_is_a_warning():
    rep = evaluate([rec("a", "yes", "yes", sex="F")], {**CFG, "subgroup_columns": ["sex", "site"]})
    assert any(w.code == "absent_column" for w in rep.warnings)
