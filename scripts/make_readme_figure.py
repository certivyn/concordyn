"""Draw the README figures from committed reports.

    pip install matplotlib
    python scripts/make_readme_figure.py

  docs/figures/planted_faults.png     from the CKD pack's planted-faults report
  docs/figures/t2d_template_fnr.png   from the diabetes pack's template report, drawn with
                                      concordyn.reporting.plots (the figures users get)

Nothing is recomputed: the figures show exactly what the published reports say.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "benchmarks" / "eligibility-screening-synthetic-v1" / "expected" / "planted_faults.report.json"
OUT = ROOT / "docs" / "figures" / "planted_faults.png"
T2D_REPORT = ROOT / "benchmarks" / "eligibility-screening-t2d-synthetic-v1" / "expected" / "template.report.json"
T2D_OUT = ROOT / "docs" / "figures" / "t2d_template_fnr.png"

FOCAL = "#1F5FA8"   # the group where a fault was planted
OTHER = "#6B6B6B"   # every other group

plt.rcParams.update({
    "font.size": 9, "axes.labelsize": 9, "axes.titlesize": 9,
    "xtick.labelsize": 7, "ytick.labelsize": 8, "legend.fontsize": 8,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.titlelocation": "left", "legend.frameon": False,
    "xtick.direction": "out", "ytick.direction": "out",
    "savefig.dpi": 300, "savefig.bbox": "tight",
})


def _fnr_rows(report: dict) -> list[dict]:
    rows = []
    for column in ("sex", "race_ethnicity"):
        col = next(c for c in report["equity"]["columns"] if c["column"] == column)
        for g in col["groups"]:
            m = next(x for x in g["metrics"] if x["metric"] == "fnr")
            e = m["estimate"]
            rows.append({"column": column, "group": g["group"], "value": e["value"],
                         "num": e["numerator"], "den": e["denominator"],
                         "low": e["ci"]["low"], "high": e["ci"]["high"], "compared": m["compared"]})
    return rows


def draw(report: dict):
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 3.1), gridspec_kw={"width_ratios": [1.25, 1], "wspace": 0.75})

    # a: false-negative rate by sex and by race, with 95% intervals
    rows = _fnr_rows(report)
    ys, labels = [], []
    y = 0.0
    for i, r in enumerate(rows):
        if i > 0 and r["column"] != rows[i - 1]["column"]:
            y += 0.7  # gap between the sex block and the race block
        ys.append(y)
        labels.append(f"{r['group']}  ({r['num']}/{r['den']})")
        y += 1
    for r, yy in zip(rows, ys):
        colour = FOCAL if r["group"] == "Female" else OTHER
        a.plot([r["low"], r["high"]], [yy, yy], color=colour, lw=1.4, solid_capstyle="butt")
        a.plot(r["value"], yy, "o", ms=5.5, color=colour,
               markerfacecolor=colour if r["compared"] else "white", markeredgewidth=1.3)
    a.set_yticks(ys, labels)
    a.invert_yaxis()
    a.set_xlim(-0.02, 0.62)
    a.set_xlabel("False-negative rate (eligible patients missed)")
    a.set_title("Planted misses of eligible women\nstand out from men", pad=8)
    a.text(0.33, ys[0], "planted: 25% of\neligible women missed", color=FOCAL, fontsize=8, va="center")
    a.text(0.33, (ys[1] + ys[2]) / 2, "open circle = not compared\n(fewer than 30 eligible)",
           color=OTHER, fontsize=8, va="center")
    a.text(-0.02, 1.02, "a", transform=a.transAxes, ha="right", fontweight="bold", fontsize=10)

    # b: calibration error by race group (lollipop: one value per group)
    cal = [s for s in report["calibration"]["by_subgroup"] if s["column"] == "race_ethnicity"]
    cal = sorted(cal, key=lambda s: s["ece"])
    yb = list(range(len(cal)))
    for s, yy in zip(cal, yb):
        colour = FOCAL if s["group"] == "Hispanic" else OTHER
        b.plot([0, s["ece"]], [yy, yy], color=colour, lw=1.2)
        b.plot(s["ece"], yy, "o", ms=5.5, color=colour)
        b.text(s["ece"] + 0.015, yy, f"{s['ece']:.2f}", va="center", fontsize=8, color=colour)
    b.set_yticks(yb, [f"{s['group']}  (n={s['n']:,})" for s in cal])
    b.set_xlim(0, 0.52)
    b.set_xlabel("Calibration error (ECE, lower = better)")
    b.set_title("Planted miscalibration shows up\nfor Hispanic patients", pad=8)
    b.text(-0.02, 1.02, "b", transform=b.transAxes, ha="right", fontweight="bold", fontsize=10)
    return fig


def main() -> None:
    report = json.loads(REPORT.read_bytes().decode("utf-8"))
    fig = draw(report)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT)
    print(f"Wrote {OUT.relative_to(ROOT)}")

    import sys

    sys.path.insert(0, str(ROOT))
    from concordyn.reporting.plots import plot_subgroups

    t2d = json.loads(T2D_REPORT.read_bytes().decode("utf-8"))
    fig = plot_subgroups(t2d, "fnr", columns=["obesity_flag", "ckd_diagnosis_flag", "sex"],
                         title="Diabetes template screener: every eligible patient with obesity is missed")
    fig.savefig(T2D_OUT, dpi=200, bbox_inches="tight", metadata={"Software": None})
    print(f"Wrote {T2D_OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
