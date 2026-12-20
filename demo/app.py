"""Concordyn public demo (Streamlit).

Everything shown is computed from the reference packs that ship inside the concordyn package, or
replayed from agent runs recorded once. The app calls no model and no outside service, needs no API
key, takes no uploads and saves nothing.

Run locally:  pip install "concordyn[plots]" streamlit  then  streamlit run demo/app.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))

from logic import (  # noqa: E402
    ISSUE_TEXT,
    PLANTED_PACKS,
    as_live_runs,
    clear_gaps,
    headline_rows,
    planted_rows,
    step_rows,
)

import concordyn  # noqa: E402
from concordyn import check_runs  # noqa: E402
from concordyn.engine.evaluate import report_to_json  # noqa: E402
from concordyn.packs import FilesystemLoader  # noqa: E402
from concordyn.reporting.markdown import to_markdown  # noqa: E402
from concordyn.reporting.plots import METRIC_LABELS, plot_calibration, plot_subgroups, plottable_metrics  # noqa: E402

REPO = "https://github.com/certivyn/concordyn"
NOTICE = ("All data here is synthetic or was recorded on synthetic patients. Not for clinical use. "
          "This demo calls no model, needs no API key and saves nothing.")
RECORDED = "protoscreen-agent-recorded-v1"
TRAJECTORY = "eligibility-trajectory-synthetic-v1"

PAGES = ("Start here", "Score a run", "Were the planted faults found?", "Check one agent run",
         "Real agent runs")

st.set_page_config(page_title="Concordyn demo", page_icon=None, layout="wide")


# ------------------------------------------------------------------ cached data (pure, no network)


@st.cache_resource
def loader() -> FilesystemLoader:
    return FilesystemLoader()


@st.cache_data
def pack_list() -> list[dict]:
    return [m.model_dump(mode="json") for m in loader().list_packs()]


@st.cache_data(max_entries=16)
def scored(pack_id: str, run_id: str) -> tuple[dict, str, str]:
    """The report as a dict, as JSON and as Markdown."""
    report = loader().load(pack_id).evaluate(run_id)
    return report.model_dump(mode="json"), report_to_json(report), to_markdown(report)


@st.cache_data
def planted_expected(pack_id: str) -> dict:
    path = loader().load(pack_id).path / "expected" / "planted_faults.json"
    return json.loads(path.read_text(encoding="utf-8"))


@st.cache_data(max_entries=8)
def live_check(pack_id: str, run_id: str) -> tuple[list[dict], dict]:
    """check_runs over a pack's runs, with no gold labels; also the runs themselves, by record_id."""
    pack = loader().load(pack_id)
    runs = as_live_runs(pack.records(run_id))
    report = check_runs(runs, sources=pack.sources())
    return runs, report.model_dump(mode="json")


def meta(pack_id: str) -> dict:
    return next(m for m in pack_list() if m["pack_id"] == pack_id)


def show_figure(fig) -> None:
    st.pyplot(fig, width="content")
    plt.close(fig)


def pack_picker(key: str, pack_ids: list[str] | None = None, default: str | None = None) -> str:
    packs = [m for m in pack_list() if pack_ids is None or m["pack_id"] in pack_ids]
    names = {m["pack_id"]: m["name"] for m in packs}
    ids = list(names)
    return st.selectbox("Reference pack", ids, index=ids.index(default) if default in ids else 0,
                        format_func=lambda k: names.get(k, k), key=key)


# ------------------------------------------------------------------ pages


def page_start() -> None:
    st.title("Concordyn")
    st.markdown(
        "Concordyn measures how a clinical AI system behaves, **beyond its accuracy**: who it fails, "
        "whether its confidence can be trusted, whether its quotes are real, and, for agents, whether "
        "it checked before acting and kept the facts it was given. Every result is reproducible: the "
        "same input gives the same report, byte for byte."
    )
    st.markdown(
        "**Try it here.** Use the pages on the left:\n"
        "- **Score a run**: pick a reference pack and a run, and see the numbers and who it fails.\n"
        "- **Were the planted faults found?**: errors were planted on purpose and counted separately. "
        "See each one next to what Concordyn found.\n"
        "- **Check one agent run**: open a single agent run step by step and see what a gate would flag, "
        "with no right answer needed.\n"
        "- **Real agent runs**: 150 runs recorded from a real model, replayed here."
    )
    st.markdown(
        "**Use it on your own system.** `pip install concordyn`, then score your own records from Python, "
        "the command line or an MCP client. Your data stays on your machine. "
        f"Code, docs and the reference packs: [{REPO.removeprefix('https://')}]({REPO})."
    )
    st.markdown(
        "**What's open.** Concordyn is free and open source under Apache 2.0. It is the measurement "
        "layer of [Certivyn](https://github.com/certivyn), open tools for measuring and gating clinical AI agents."
    )
    st.caption(f"Concordyn {concordyn.__version__} · schema {concordyn.SCHEMA_VERSION}")


def page_score() -> None:
    st.title("Score a run")
    st.markdown("Opens on the diabetes template screener: 96% accurate, yet it turns away every eligible "
                "patient with obesity. Pick any other pack or run below.")
    pack_id = pack_picker("score_pack", default="eligibility-screening-t2d-synthetic-v1")
    m = meta(pack_id)
    st.caption(m["description"])
    runs = list(m["runs"])
    run_id = st.selectbox("Run", runs, key="score_run", index=runs.index("template") if "template" in runs else 0,
                          format_func=lambda r: f"{r}: {m['runs'][r]['description']}")
    report, as_json, as_md = scored(pack_id, run_id)

    st.subheader("Headline numbers")
    st.dataframe(pd.DataFrame(headline_rows(report)), hide_index=True, width="stretch")

    st.subheader("Who it fails")
    gaps = clear_gaps(report)
    if gaps:
        st.markdown("Gaps between subgroups whose 95% interval excludes zero:")
        st.dataframe(pd.DataFrame(gaps), hide_index=True, width="stretch")
    else:
        st.markdown("No subgroup gap has a 95% interval that excludes zero.")
    metrics = plottable_metrics(report)
    default = metrics.index("fnr") if "fnr" in metrics else 0
    metric = st.selectbox("Chart", metrics, index=default, format_func=lambda k: METRIC_LABELS.get(k, k),
                          key="score_metric")
    show_figure(plot_subgroups(report, metric))

    if report["calibration"].get("bins"):
        with st.expander("Calibration: is its confidence right?"):
            show_figure(plot_calibration(report))
            for note in report["calibration"].get("notes", []):
                st.caption(note)

    if report.get("warnings"):
        with st.expander("Warnings in this report"):
            for w in report["warnings"]:
                st.markdown(f"- {w['message']}")
    with st.expander("Where this data comes from"):
        prov = report["provenance"]
        st.markdown(f"- Data: **{prov['data_origin']}**\n- Right answers (gold labels): {prov['gold_label_source']}")
        for lim in prov.get("known_limitations", []):
            st.markdown(f"- {lim}")
        st.caption(f"Input fingerprint {prov['input_sha256'][:16]}…")

    c1, c2 = st.columns(2)
    c1.download_button("Download report (JSON)", as_json, file_name=f"{pack_id}.{run_id}.report.json",
                       mime="application/json", key="dl_json")
    c2.download_button("Download report (Markdown)", as_md, file_name=f"{pack_id}.{run_id}.report.md",
                       mime="text/markdown", key="dl_md")


def page_planted() -> None:
    st.title("Were the planted faults found?")
    st.markdown(
        "Each pack below has a run with errors planted on purpose: missed patients in one group, "
        "confident wrong answers, made-up quotes, skipped checks. The build script counts them "
        "straight from the data, separately from Concordyn's code. Concordyn then scores the run "
        "without being told what was planted."
    )
    pack_id = pack_picker("planted_pack", list(PLANTED_PACKS))
    expected = planted_expected(pack_id)
    report, _, _ = scored(pack_id, "planted_faults")
    rows = planted_rows(pack_id, expected, report)
    found = sum(r["Match"] == "✅" for r in rows)
    st.metric("Planted faults found exactly", f"{found} of {len(rows)}")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("The planted counts come from expected/planted_faults.json in the pack. A test in the "
               "repository checks every one of them on every change.")


def page_check() -> None:
    st.title("Check one agent run")
    st.markdown(
        "A gate sees an agent run **before anyone knows the right answer**. This page checks one run "
        "the way a gate would: did it check before acting, keep the values it was given, quote real "
        "text, and stop after a failure? It does not say whether the decision was right."
    )
    choices = {f"{TRAJECTORY}|planted_faults": "Synthetic agent runs, with planted faults (500)",
               f"{TRAJECTORY}|clean": "Synthetic agent runs, clean (500)",
               f"{RECORDED}|claude-haiku-4-5": "Real model runs, recorded (150)"}
    choice = st.selectbox("Runs", list(choices), format_func=lambda k: choices.get(k, k), key="check_set")
    pack_id, run_id = choice.split("|")
    runs, report = live_check(pack_id, run_id)

    st.markdown(f"**{report['n_runs_without_issues']} of {report['n_runs']}** runs have no issues.")
    counts = {code: n for code, n in report["runs_with_issue"].items() if n}
    if counts:
        st.dataframe(pd.DataFrame([{"Issue": code, "Runs": n, "Meaning": ISSUE_TEXT[code]}
                                   for code, n in counts.items()]),
                     hide_index=True, width="stretch")

    # Open on a flagged run when there is one, so the first thing a visitor sees is a finding.
    show = st.selectbox("Show runs with", ["any result", "no issues", *counts], index=2 if counts else 0,
                        key="check_filter")
    results = report["runs"]
    if show == "no issues":
        results = [r for r in results if not r["issues"]]
    elif show != "any result":
        results = [r for r in results if show in r["issues"]]
    if not results:
        st.info("No runs match.")
        return
    rid = st.selectbox(f"Run ({len(results)})", [r["record_id"] for r in results], key="check_run")
    result = next(r for r in results if r["record_id"] == rid)
    run = next(r for r in runs if r["record_id"] == rid)

    st.subheader("What the agent did")
    st.dataframe(pd.DataFrame(step_rows(run["trajectory"])), hide_index=True, width="stretch")

    st.subheader("What a gate would flag")
    st.markdown(f"Decision: **{result['decision'] or 'none'}**"
                + (f", confidence {result['decision_confidence']:.2f}" if result["decision_confidence"] is not None
                   else ""))
    if result["issues"]:
        for code in result["issues"]:
            st.markdown(f"- **{code}**: {ISSUE_TEXT[code]}")
    else:
        st.success("No issues found in this run.")
    cba = result["checks_before_acting"]
    if cba["measured"]:
        for s in cba["steps"]:
            missing = ", ".join(s["missing"]) or "none"
            st.markdown(f"- Step **{s['step_id']}**: required checks missing before it: {missing}")
    if result["facts"]:
        st.dataframe(pd.DataFrame([{"Value": f["fact"], "Given": str(f["expected"]),
                                    "At decision": "" if f["at_decision"] is None else str(f["at_decision"]),
                                    "Status": f["status"],
                                    "Changed after being right": "yes" if f["changed_after_match"] else ""}
                                   for f in result["facts"]]),
                     hide_index=True, width="stretch")
    if result["quotes"]:
        st.dataframe(pd.DataFrame([{"Where": q["where"], "Status": q["status"], "Quote": q["text"]}
                                   for q in result["quotes"]]),
                     hide_index=True, width="stretch")
    with st.expander("The run as JSON (what a gate receives)"):
        st.json(run, expanded=False)


def page_recorded() -> None:
    st.title("Real agent runs")
    m = meta(RECORDED)
    st.markdown(
        "ProtoScreen's agent, driven by **claude-haiku-4-5**, was asked to screen 150 synthetic "
        "patients across three trial protocols, with different prompt styles. The runs were recorded "
        "once. This page replays the recording: no model is called."
    )
    (run_id,) = m["runs"]
    report, as_json, _ = scored(RECORDED, run_id)
    _, checks = live_check(RECORDED, run_id)
    o = report["overall"]
    c1, c2, c3 = st.columns(3)
    c1.metric("Right decisions", f"{o['tp'] + o['tn']} of {o['n']}")
    c2.metric("Screened before deciding", f"{report['trajectory']['verification']['verified_steps']} of "
                                          f"{report['trajectory']['verification']['covered_steps']}")
    c3.metric("Runs a gate would flag", f"{checks['n_runs'] - checks['n_runs_without_issues']} of {checks['n_runs']}")

    st.subheader("What the numbers miss")
    st.markdown(
        "One run (heart failure protocol, patient SYN-00032) decided correctly but wrote "
        "**\"No obesity (BMI 33.5 kg/m²)\"**. The patient record marks this patient as obese. The trial "
        "only excludes a BMI of 40 or more, so the decision was still right, but the sentence is false. "
        "Concordyn checks decisions, steps, values and quotes. It does not judge free-text reasoning, so "
        "**no metric catches this**. It is listed in the "
        f"[limitations]({REPO}/blob/main/docs/limitations.md)."
    )
    show_figure(plot_subgroups(report, "accuracy", columns=["protocol", "prompt_style"]))
    st.caption("With 150 runs and none wrong, every interval is wide: this shows the runs were right, "
               "not that the model is right in general.")
    st.download_button("Download report (JSON)", as_json, file_name=f"{RECORDED}.{run_id}.report.json",
                       mime="application/json", key="dl_recorded")


# ------------------------------------------------------------------ layout

with st.sidebar:
    st.markdown("### Concordyn demo")
    page = st.radio("Page", PAGES, key="page", label_visibility="collapsed")
    st.divider()
    st.caption(NOTICE)
    st.caption(f"[Code and docs]({REPO}) · [PyPI](https://pypi.org/project/concordyn/) · "
               "[Certivyn](https://github.com/certivyn)")

st.info(NOTICE)
{
    "Start here": page_start,
    "Score a run": page_score,
    "Were the planted faults found?": page_planted,
    "Check one agent run": page_check,
    "Real agent runs": page_recorded,
}[page]()
