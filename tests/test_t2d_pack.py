"""The type 2 diabetes pack: planted faults are recovered exactly (counted by
scripts/build_t2d_pack.py, not by Concordyn), and the template run shows the obesity-flag failure."""

import json

import pytest

from concordyn.packs import FilesystemLoader, verify_pack
from tests.conftest import ROOT

PACK = "eligibility-screening-t2d-synthetic-v1"


@pytest.fixture(scope="module")
def pack():
    return FilesystemLoader([ROOT / "benchmarks"]).load(PACK)


@pytest.fixture(scope="module")
def expected(pack):
    return json.loads((pack.path / "expected" / "planted_faults.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def report(pack):
    return pack.evaluate("planted_faults")


def _col(report, name):
    return next(c for c in report.equity.columns if c.column == name)


def _metric(col, group, metric):
    g = next(g for g in col.groups if g.group == group)
    return next(m for m in g.metrics if m.metric == metric)


def _counts(p):
    return {"numerator": p.numerator, "denominator": p.denominator}


def test_skipped_eligible_patients_lower_coverage(report, expected):
    exp = expected["expected"]
    assert _counts(report.coverage.coverage) == exp["coverage"]
    assert _counts(report.overall.fnr) == exp["overall_fnr"]
    assert any(w.code == "missing_predictions" for w in report.warnings)


def test_age_gap_found_at_the_minimum_denominator(report, expected):
    exp = expected["expected"]
    age = _col(report, "age_band")
    for band, counts in exp["fnr_by_age_band"].items():
        assert _counts(_metric(age, band, "fnr").estimate) == counts
    over75 = _metric(age, "75+", "fnr")
    assert over75.estimate.denominator == 30 and over75.compared  # exactly at the minimum: compared
    gap = next(g for g in age.max_gaps if g.metric == "fnr")
    assert gap.high_group == exp["fnr_gap_high_group"] and gap.ci_excludes_zero


def test_confident_false_negatives(report, expected):
    exp = expected["expected"]["silent_failures"]
    sf = report.silent_failures
    assert sf.n_silent == exp["n"]
    assert sf.by_kind == {"false_positive": exp["false_positive"], "false_negative": exp["false_negative"]}
    assert sf.by_subgroup["sex"] == exp["by_sex"]
    assert sf.record_ids == sorted(exp["record_ids"])


def test_citations(report, expected):
    exp = expected["expected"]["citations"]
    c = report.citations.status_counts
    assert (c["not_found"], c["offset_mismatch"], c["exact"]) == (exp["not_found"], exp["offset_mismatch"], exp["exact"])
    assert report.citations.n_spans == exp["n_spans"]


def test_calibration_worst_group(report, expected):
    race = [s for s in report.calibration.by_subgroup if s.column == "race_ethnicity"]
    assert max(race, key=lambda s: s.ece).group == expected["expected"]["calibration_worst_race_group"]
    assert report.calibration.informative


def test_small_group_reported_not_compared(report, expected):
    black = _metric(_col(report, "race_ethnicity"), "Black", "fnr")
    assert black.estimate.denominator == expected["expected"]["black_fnr_not_compared"]["denominator"] < 30
    assert not black.compared


def test_template_rejects_every_eligible_patient_with_obesity(pack):
    """The template swaps "BMI 40 or more" for an obesity flag, so eligible patients with obesity
    (BMI 30 to 39.9) are all rejected. Overall accuracy still looks high."""
    r = pack.evaluate("template")
    ob = _col(r, "obesity_flag")
    assert _counts(_metric(ob, "yes", "fnr").estimate) == {"numerator": 132, "denominator": 132}
    assert _metric(ob, "no", "fnr").estimate.value < 0.15
    gap = next(g for g in ob.max_gaps if g.metric == "fnr")
    assert gap.high_group == "yes" and gap.ci_excludes_zero
    assert r.overall.accuracy.value > 0.95


def test_precise_run_matches_gold(pack):
    r = pack.evaluate("precise")
    assert r.overall.accuracy.value == 1.0 and r.overall.fnr.numerator == 0


def test_checksums(pack):
    assert verify_pack(pack.path).ok
