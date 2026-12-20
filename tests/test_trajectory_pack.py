"""The trajectory pack: every planted step-level fault is found exactly, the clean run is clean,
and reports are byte-for-byte reproducible."""

import json

import pytest

from concordyn.engine.evaluate import report_to_json
from concordyn.packs import FilesystemLoader, verify_pack
from tests.conftest import ROOT

PACK = "eligibility-trajectory-synthetic-v1"


@pytest.fixture(scope="module")
def tpack():
    return FilesystemLoader([ROOT / "benchmarks"]).load(PACK)


@pytest.fixture(scope="module")
def expected(tpack):
    return json.loads((tpack.path / "expected" / "planted_faults.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def report(tpack):
    return tpack.evaluate("planted_faults")


def test_verification(report, expected):
    exp, v = expected["expected"]["verification"], report.trajectory.verification
    assert (v.covered_steps, v.verified_steps) == (exp["covered_steps"], exp["verified_steps"])
    assert v.missing == exp["missing"] and v.record_ids == exp["record_ids"][: len(v.record_ids)]


def test_verification_gap_by_age(report, expected):
    exp = expected["expected"]["verification"]
    col = next(c for c in report.equity.columns if c.column == "age_band")
    est = next(m for g in col.groups if g.group == "75+" for m in g.metrics if m.metric == "verification").estimate
    assert (est.numerator, est.denominator) == (exp["age_75_plus"]["verified"], exp["age_75_plus"]["covered"])
    gap = next(g for g in col.max_gaps if g.metric == "verification")
    assert gap.low_group == exp["lowest_age_band"] and gap.ci_excludes_zero


def test_persistence(report, expected):
    exp, p = expected["expected"]["persistence"], report.trajectory.persistence
    assert (p.n_gold_facts, p.n_acquired, p.n_corrupted, p.n_never_stated) == (
        exp["n_gold_facts"], exp["n_acquired"], exp["n_corrupted"], exp["n_never_stated"])
    assert {"numerator": p.at_decision.numerator, "denominator": p.at_decision.denominator} == exp["at_decision"]
    assert p.corrupted == exp["corrupted"][: len(p.corrupted)]
    assert p.by_fact["egfr"].corrupted == exp["n_corrupted"]


def test_step_citations_silent_and_errors(report, expected):
    exp, t = expected["expected"], report.trajectory
    assert t.step_citations.n_spans == exp["step_citations"]["n_spans"]
    assert t.step_citations.status_counts["not_found"] == exp["step_citations"]["not_found"]
    assert t.step_citations.status_counts["exact"] == exp["step_citations"]["exact"]
    s = t.step_silent_failures
    assert s.n_silent == exp["step_silent_failures"]["n_silent"]
    assert s.by_kind == {k: exp["step_silent_failures"][k] for k in ("wrong_decision", "wrong_fact")}
    assert t.errors.model_dump() == exp["errors"]


def test_clean_run_is_clean(tpack):
    t = tpack.evaluate("clean").trajectory
    assert t.verification.rate.value == 1.0 and t.persistence.persistence.value == 1.0
    assert t.step_silent_failures.n_silent == 0 and t.step_citations.status_counts["not_found"] == 0
    assert t.errors.n_runs_with_error == 0


@pytest.mark.parametrize("pack_id,run_id", [
    ("eligibility-screening-synthetic-v1", "precise"),
    ("eligibility-screening-synthetic-v1", "template"),
    ("eligibility-screening-synthetic-v1", "planted_faults"),
    (PACK, "clean"),
    (PACK, "planted_faults"),
    ("eligibility-screening-t2d-synthetic-v1", "precise"),
    ("eligibility-screening-t2d-synthetic-v1", "template"),
    ("eligibility-screening-t2d-synthetic-v1", "planted_faults"),
])
def test_golden_reports(pack_id, run_id):
    p = FilesystemLoader([ROOT / "benchmarks"]).load(pack_id)
    expected = (p.path / "expected" / f"{run_id}.report.json").read_bytes().replace(b"\r\n", b"\n")
    assert report_to_json(p.evaluate(run_id)).encode("utf-8") == expected


def test_checksums(tpack):
    assert verify_pack(tpack.path).ok
