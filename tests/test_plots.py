"""Figures: the numbers behind each figure are exact (no plotting library needed for those), and
the drawing writes the expected files (skipped without matplotlib)."""

import pytest

from concordyn.packs import FilesystemLoader
from concordyn.reporting.plots import calibration_points, overall_rate, plottable_metrics, subgroup_rows
from tests.conftest import ROOT

T2D = "eligibility-screening-t2d-synthetic-v1"
TRAJ = "eligibility-trajectory-synthetic-v1"


@pytest.fixture(scope="module")
def loader():
    return FilesystemLoader([ROOT / "benchmarks"])


@pytest.fixture(scope="module")
def template(loader):
    return loader.load(T2D).evaluate("template")


def test_subgroup_rows_are_the_report_numbers(template):
    rows = {r["group"]: r for r in subgroup_rows(template, "obesity_flag", "fnr")}
    assert (rows["yes"]["numerator"], rows["yes"]["denominator"], rows["yes"]["value"]) == (132, 132, 1.0)
    assert rows["yes"]["focal"] and rows["no"]["focal"] and rows["yes"]["compared"]
    est = next(m.estimate for g in next(c for c in template.equity.columns if c.column == "obesity_flag").groups
               if g.group == "no" for m in g.metrics if m.metric == "fnr")
    assert (rows["no"]["low"], rows["no"]["high"]) == (est.ci.low, est.ci.high)


def test_not_compared_groups_are_marked(template):
    rows = {r["group"]: r for r in subgroup_rows(template, "ckd_diagnosis_flag", "fnr")}
    assert rows["yes"]["denominator"] == 24 and not rows["yes"]["compared"] and not rows["yes"]["focal"]


def test_overall_and_calibration_points(template, loader):
    assert overall_rate(template, "fnr") == template.overall.fnr.value
    pts = calibration_points(template)
    assert sum(p["n"] for p in pts) == template.calibration.n
    traj = loader.load(TRAJ).evaluate("planted_faults")
    assert overall_rate(traj, "verification") == traj.trajectory.verification.rate.value
    assert "verification" in plottable_metrics(traj)
    with pytest.raises(ValueError):
        subgroup_rows(template, "no_such_column", "fnr")


def test_plot_report_writes_files(loader, tmp_path):
    pytest.importorskip("matplotlib")
    from concordyn.reporting.plots import plot_report

    paths = plot_report(loader.load(TRAJ).evaluate("planted_faults"), tmp_path)
    assert [p.name for p in paths] == ["calibration.png", "subgroups_accuracy.png", "subgroups_fnr.png",
                                       "subgroups_fpr.png", "subgroups_verification.png"]
    assert all(p.stat().st_size > 10_000 for p in paths)


def test_no_calibration_figure_without_probabilities(loader, tmp_path):
    pytest.importorskip("matplotlib")
    from concordyn.reporting.plots import plot_report

    names = [p.name for p in plot_report(loader.load("protoscreen-agent-recorded-v1").evaluate("claude-haiku-4-5"),
                                         tmp_path)]
    assert "calibration.png" not in names and "subgroups_verification.png" in names


def test_cli_plots(tmp_path):
    pytest.importorskip("matplotlib")
    from concordyn.cli import main

    report = tmp_path / "r.json"
    assert main(["--benchmarks", str(ROOT / "benchmarks"), "run", T2D, "template", "--json", str(report),
                 "--plots", str(tmp_path / "a")]) == 0
    assert (tmp_path / "a" / "subgroups_fnr.png").exists()
    assert main(["plot", str(report), "--out", str(tmp_path / "b")]) == 0
    assert sorted(p.name for p in (tmp_path / "a").iterdir()) == sorted(p.name for p in (tmp_path / "b").iterdir())
