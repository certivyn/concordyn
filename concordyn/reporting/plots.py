"""Figures from a Concordyn report. Optional: pip install "concordyn[plots]".

    from concordyn.reporting.plots import plot_report
    plot_report(report, "figures/")          # writes subgroups_<metric>.png and calibration.png

Figures show exactly what the report says: nothing is recomputed. The numbers behind each figure
come from `subgroup_rows` and `calibration_points`, which need no plotting library and are tested
exactly; only the drawing uses matplotlib.

Reading the subgroup figures: a dot is a group's rate, the line its 95% interval (or the report's
interval level). An open dot means the group was not compared (its denominator is below the
minimum). When the largest gap for a metric is clear (its interval excludes zero), the two groups
at its ends are drawn in blue and the rest in grey. The dashed line is the rate over all answered
records.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

METRIC_LABELS = {
    "fnr": "False-negative rate",
    "fpr": "False-positive rate",
    "accuracy": "Accuracy",
    "recall": "Recall",
    "precision": "Precision",
    "verification": "Checks done before acting",
}
BETTER = {"fnr": "lower", "fpr": "lower", "accuracy": "higher", "recall": "higher",
          "precision": "higher", "verification": "higher"}

FOCAL = "#1F5FA8"   # groups at the ends of a clear gap
OTHER = "#6B6B6B"   # everything else
TEXT = "#191919"

Report = Union[dict, Any]


def _as_dict(report: Report) -> dict:
    return report if isinstance(report, dict) else report.model_dump(mode="json")


# ---------------------------------------------------------------- data (no plotting library)


def overall_rate(report: Report, metric: str) -> Optional[float]:
    r = _as_dict(report)
    if metric == "verification":
        v = (r.get("trajectory") or {}).get("verification") or {}
        return (v.get("rate") or {}).get("value")
    est = (r.get("overall") or {}).get(metric)
    return est.get("value") if isinstance(est, dict) else None


def subgroup_rows(report: Report, column: str, metric: str) -> list[dict]:
    """One row per group of `column` that has a rate for `metric`, in report order:
    group, value, numerator, denominator, low, high, compared, focal."""
    r = _as_dict(report)
    col = next((c for c in r["equity"]["columns"] if c["column"] == column), None)
    if col is None:
        raise ValueError(f"column '{column}' is not in the report")
    gap = next((g for g in col.get("max_gaps", []) if g["metric"] == metric), None)
    focal = {gap["high_group"], gap["low_group"]} if gap and gap["ci_excludes_zero"] else set()
    rows = []
    for g in col["groups"]:
        m = next((x for x in g["metrics"] if x["metric"] == metric), None)
        if m is None or m["estimate"]["value"] is None:
            continue
        e = m["estimate"]
        ci = e.get("ci") or {"low": e["value"], "high": e["value"]}
        rows.append({"group": g["group"], "value": e["value"], "numerator": e["numerator"],
                     "denominator": e["denominator"], "low": ci["low"], "high": ci["high"],
                     "compared": m["compared"], "focal": g["group"] in focal})
    return rows


def calibration_points(report: Report) -> list[dict]:
    """Non-empty calibration bins: mean_predicted, observed, n."""
    cal = _as_dict(report).get("calibration") or {}
    if not cal.get("available"):
        return []
    return [{"mean_predicted": b["mean_predicted"], "observed": b["observed_rate"], "n": b["n"]}
            for b in cal.get("bins", []) if b.get("n")]


def plottable_metrics(report: Report, include_intersections: bool = False) -> list[str]:
    r = _as_dict(report)
    out = []
    for metric in r["equity"]["metrics"]:
        if any(subgroup_rows(r, c["column"], metric) for c in r["equity"]["columns"]
               if include_intersections or not c.get("is_intersection")):
            out.append(metric)
    return out


# ---------------------------------------------------------------- drawing


def _plt():
    try:
        import matplotlib
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise ImportError('Plots need an extra package: pip install "concordyn[plots]"') from exc
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({
        "font.size": 9, "axes.labelsize": 9, "axes.titlesize": 9, "xtick.labelsize": 8,
        "ytick.labelsize": 8, "axes.spines.top": False, "axes.spines.right": False,
        "axes.titlelocation": "left", "axes.edgecolor": OTHER, "xtick.color": TEXT, "ytick.color": TEXT,
        "xtick.direction": "out", "ytick.direction": "out", "svg.hashsalt": "concordyn",
    })
    return plt


def plot_subgroups(report: Report, metric: str, columns: Optional[list[str]] = None,
                   include_intersections: bool = False, title: Optional[str] = None):
    """One panel per subgroup column (stacked), sharing the x axis. Returns a matplotlib Figure."""
    plt = _plt()
    r = _as_dict(report)
    if columns is None:
        columns = [c["column"] for c in r["equity"]["columns"]
                   if include_intersections or not c.get("is_intersection")]
    panels = [(c, subgroup_rows(r, c, metric)) for c in columns]
    panels = [(c, rows) for c, rows in panels if rows]
    if not panels:
        raise ValueError(f"no subgroup has a value for '{metric}'")

    heights = [max(len(rows), 2) for _, rows in panels]
    top_in, bottom_in = 0.55, 0.95  # fixed margins in inches, so short and tall figures both fit
    height = top_in + bottom_in + 0.3 * sum(heights) + 0.45 * (len(panels) - 1)
    fig, axes = plt.subplots(len(panels), 1, sharex=True, squeeze=False, figsize=(7.2, height),
                             gridspec_kw={"height_ratios": heights})
    fig.subplots_adjust(top=1 - top_in / height, bottom=bottom_in / height,
                        hspace=0.45 * len(panels) / max(1.0, 0.3 * sum(heights)))
    lows = [row["low"] for _, rows in panels for row in rows]
    highs = [row["high"] for _, rows in panels for row in rows]
    # Error rates start at 0. Rates where higher is better start near the data, so small
    # differences near 1 stay visible; dots are drawn, never bars, so a non-zero start is honest.
    xmin = 0.0 if BETTER.get(metric) == "lower" else max(0.0, int((min(lows) - 0.02) * 20) / 20)
    xmax = min(1.0, max(highs) + 0.05 * (1 - xmin) + 0.01)
    pad = 0.025 * (xmax - xmin)  # room for a full dot at either end
    overall = overall_rate(r, metric)
    for ax, (column, rows) in zip(axes[:, 0], panels):
        ys = list(range(len(rows)))
        for row, y in zip(rows, ys):
            colour = FOCAL if row["focal"] else OTHER
            ax.plot([row["low"], row["high"]], [y, y], color=colour, lw=1.4, solid_capstyle="butt")
            ax.plot(row["value"], y, "o", ms=6, color=colour, markeredgewidth=1.3,
                    markerfacecolor=colour if row["compared"] else "white")
        ax.set_yticks(ys, [f"{row['group']}  ({row['numerator']}/{row['denominator']})" for row in rows])
        ax.set_ylim(len(rows) - 0.4, -0.6)
        if overall is not None:
            ax.axvline(overall, color=OTHER, lw=0.8, ls=(0, (3, 3)), zorder=0)
        ax.set_title(column.replace("_", " "), pad=4)
        ax.set_xlim(xmin - pad, xmax + pad)
    last = axes[-1, 0]
    last.set_xlabel(f"{METRIC_LABELS.get(metric, metric)} ({BETTER.get(metric, '')} is better)")
    note = "Line: 95% interval. Open dot: not compared (too few). Blue: ends of a clear gap."
    if overall is not None:
        note += f" Dashed: all answered ({overall:.3f})."
    fig.text(0.01, 0.08 / height, note, fontsize=7.5, color=OTHER, ha="left", va="bottom")
    fig.suptitle(title or f"{METRIC_LABELS.get(metric, metric)} by subgroup", x=0.01, y=1 - 0.08 / height,
                 ha="left", va="top", fontsize=10, color=TEXT)
    return fig


def plot_calibration(report: Report, title: Optional[str] = None):
    """Reliability diagram: observed rate against mean predicted probability, per bin."""
    plt = _plt()
    r = _as_dict(report)
    pts = calibration_points(r)
    if not pts:
        raise ValueError("the report has no calibration bins (no probabilities or confidences were supplied)")
    fig, ax = plt.subplots(figsize=(3.6, 3.4))
    ax.plot([0, 1], [0, 1], color=OTHER, lw=0.8, ls=(0, (3, 3)), zorder=0)
    ax.text(0.64, 0.52, "perfectly\ncalibrated", color=OTHER, fontsize=7.5, ha="left", va="top")
    biggest = max(p["n"] for p in pts)
    for p in pts:
        size = 20 + 180 * (p["n"] / biggest) ** 0.5
        ax.scatter(p["mean_predicted"], p["observed"], s=size, color=FOCAL, edgecolor="white", linewidth=1.5,
                   zorder=3)
    ax.set_xlim(-0.03, 1.03)
    ax.set_ylim(-0.03, 1.03)
    ax.set_xlabel("Mean predicted probability (bin)")
    ax.set_ylabel("Observed rate")
    cal = r["calibration"]
    ci = cal.get("ece_ci") or {}
    sub = f"ECE {cal['ece']:.3f}" + (f" (CI {ci['low']:.3f}–{ci['high']:.3f})" if ci else "")
    ax.set_title(title or f"Calibration: {sub}", pad=6)
    fig.text(0.01, -0.02, "Dot area: records in the bin. Above the line: under-confident; below: over-confident.",
             fontsize=7, color=OTHER, ha="left", va="top")
    return fig


def plot_report(report: Report, out_dir: Union[str, Path], fmt: str = "png",
                include_intersections: bool = False) -> list[Path]:
    """Write every figure the report supports to `out_dir`; return their paths, sorted."""
    plt = _plt()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    r = _as_dict(report)
    meta = {"Software": None} if fmt == "png" else ({"Date": None} if fmt == "svg" else None)
    written = []
    for metric in plottable_metrics(r, include_intersections):
        fig = plot_subgroups(r, metric, include_intersections=include_intersections)
        path = out / f"subgroups_{metric}.{fmt}"
        fig.savefig(path, dpi=200, bbox_inches="tight", metadata=meta)
        plt.close(fig)
        written.append(path)
    if calibration_points(r):
        fig = plot_calibration(r)
        path = out / f"calibration.{fmt}"
        fig.savefig(path, dpi=200, bbox_inches="tight", metadata=meta)
        plt.close(fig)
        written.append(path)
    return sorted(written)
