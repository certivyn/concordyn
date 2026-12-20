"""The reference pack: planted faults are recovered exactly, reports are
byte-for-byte reproducible, and the pack matches its checksums."""

import shutil

import pytest

from concordyn.engine.evaluate import report_to_json
from concordyn.packs import verify_pack


def _col(report, name):
    return next(c for c in report.equity.columns if c.column == name)


def _est(col, group, metric):
    g = next(g for g in col.groups if g.group == group)
    return next(m for m in g.metrics if m.metric == metric).estimate


def _counts(p):
    return {"numerator": p.numerator, "denominator": p.denominator}


def test_planted_coverage(planted_report, planted):
    assert _counts(planted_report.coverage.coverage) == planted["expected"]["coverage"]
    assert any(w.code == "missing_predictions" for w in planted_report.warnings)


def test_planted_fnr_gap_by_sex(planted_report, planted):
    exp = planted["expected"]
    assert _counts(planted_report.overall.fnr) == exp["overall_fnr"]
    sex = _col(planted_report, "sex")
    for group, counts in exp["fnr_by_sex"].items():
        assert _counts(_est(sex, group, "fnr")) == counts
    for group, counts in exp["fpr_by_sex"].items():
        assert _counts(_est(sex, group, "fpr")) == counts
    gap = next(g for g in sex.max_gaps if g.metric == "fnr")
    assert gap.high_group == "Female" and gap.ci_excludes_zero


def test_planted_silent_failures(planted_report, planted):
    exp = planted["expected"]["silent_failures"]
    sf = planted_report.silent_failures
    assert sf.n_silent == exp["n"]
    assert sf.by_kind == {"false_positive": exp["false_positive"], "false_negative": exp["false_negative"]}
    assert sf.by_subgroup["sex"] == exp["by_sex"]
    planted_ids = planted["faults"]["B_confident_false_positive_men"]["record_ids"]
    assert sf.record_ids == sorted(planted_ids)


def test_planted_citations(planted_report, planted):
    exp = planted["expected"]["citations"]
    c = planted_report.citations.status_counts
    assert c["not_found"] == exp["not_found"]
    assert c["offset_mismatch"] == exp["offset_mismatch"]
    assert c["exact"] == exp["exact"]
    assert planted_report.citations.n_spans == exp["n_spans"]


def test_planted_calibration_group(planted_report, planted):
    race = [s for s in planted_report.calibration.by_subgroup if s.column == "race_ethnicity"]
    worst = max(race, key=lambda s: s.ece)
    assert worst.group == planted["expected"]["calibration_worst_race_group"]
    assert planted_report.calibration.informative


def test_small_groups_are_not_compared(planted_report):
    asian_fnr = next(m for g in _col(planted_report, "race_ethnicity").groups if g.group == "Asian"
                     for m in g.metrics if m.metric == "fnr")
    assert asian_fnr.estimate.denominator == 29 and not asian_fnr.compared


def test_precise_run_is_perfect_but_flagged_uninformative(pack):
    r = pack.evaluate("precise")
    assert r.overall.accuracy.value == 1.0 and r.silent_failures.n_silent == 0
    assert not r.calibration.informative


def test_template_run_reproduces_the_flag_mechanism(pack):
    col = _col(pack.evaluate("template"), "ckd_diagnosis_flag")
    assert _est(col, "no", "fnr").value == 1.0   # every eligible patient without the flag is missed
    assert _est(col, "yes", "fnr").value == 0.0


@pytest.mark.parametrize("run_id", ["precise", "template", "planted_faults"])
def test_golden_reports_are_byte_identical(pack, run_id):
    expected = (pack.path / "expected" / f"{run_id}.report.json").read_bytes().replace(b"\r\n", b"\n")
    assert report_to_json(pack.evaluate(run_id)).encode("utf-8") == expected


def test_pack_checksums(pack):
    res = verify_pack(pack.path)
    assert res.ok, res


def test_checksums_survive_windows_line_endings(pack, tmp_path):
    copy = tmp_path / "pack"
    shutil.copytree(pack.path, copy)
    meta = copy / "metadata.yaml"
    meta.write_bytes(meta.read_bytes().replace(b"\n", b"\r\n"))
    assert verify_pack(copy).ok


def test_tampering_is_detected(pack, tmp_path):
    copy = tmp_path / "pack"
    shutil.copytree(pack.path, copy)
    gold = copy / "gold.jsonl"
    gold.write_bytes(gold.read_bytes().replace(b'"label":"eligible"', b'"label":"ineligible"', 1))
    res = verify_pack(copy)
    assert not res.ok and res.mismatched == ["gold.jsonl"]
