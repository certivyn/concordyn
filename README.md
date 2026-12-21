# Concordyn

**Measure how closely clinical AI agents agree with your reference answers, by subgroup, with honest confidence.**

[![tests](https://github.com/certivyn/concordyn/actions/workflows/tests.yml/badge.svg)](https://github.com/certivyn/concordyn/actions/workflows/tests.yml)
[![PyPI](https://img.shields.io/pypi/v/concordyn)](https://pypi.org/project/concordyn/)
· Apache 2.0 · Python 3.11+ · Synthetic data only in this repository · Not for clinical use

**Try it in your browser, no install or API key: [concordyn.streamlit.app](https://concordyn.streamlit.app)**

> **What Concordyn measures:** agreement between an agent's answers and the gold labels you
> supply. It does **not** measure clinical truth. If the gold labels are wrong or biased, every
> number Concordyn reports, including the equity and calibration numbers, will be misleading too.

**Version 2.0.2 (December 20, 2026).** Concordyn scores an agent's final answers *and* the steps of
its runs: who it fails, whether its confidence means anything, whether its quotes are real, and
whether it did its checks before deciding. It can also check a single live run that has no gold
label yet. Every number comes with an interval, every report is reproducible to the byte on
Windows, macOS and Linux, and every metric is proven on packs with faults planted on purpose.
[What's new](https://github.com/certivyn/concordyn/blob/main/CHANGELOG.md).

Concordyn is part of the [Certivyn](https://github.com/certivyn) open tools for clinical AI agents.
It is the measurement layer for the [Certivyn platform](https://github.com/certivyn/certivyn)
(gating and improving clinical agents, in development), and it grew out of
[ProtoScreen](https://github.com/certivyn/protoscreen), which showed the approach on one
eligibility-screening task.

---

## 1. Why

When an AI agent turns clinical text into decisions (who is eligible for a trial, who has a
contraindication), "accuracy" hides most of what matters:

- **Who it fails.** An agent can be 97% accurate overall and still miss a quarter of the eligible
  women.
- **Whether its confidence means anything.** A wrong answer given at 95% confidence gets past any
  confidence-based safety check. These are *silent failures*.
- **Whether its evidence is real.** An agent that quotes a protocol line that doesn't exist looks
  just as convincing as one that quotes it correctly.
- **Whether it checked before it acted.** A right answer reached without the required check is
  luck, not reliability.
- **Whether the measurement itself can be trusted.** Small subgroups, missing demographic fields
  and disputed gold labels can all make a result look stronger, or weaker, than it is.

Concordyn reports all of these together, with confidence intervals, and says plainly when a number
is not informative.

## 2. What it finds

Accuracy of 0.957 sounds good. This screener, ProtoScreen's template baseline on a type 2 diabetes
protocol, swaps "BMI 40 or more" for a yes/no obesity flag. The subgroup view shows who pays:

![Diabetes template screener misses every eligible patient with obesity](https://raw.githubusercontent.com/certivyn/concordyn/main/docs/figures/t2d_template_fnr.png)

*False-negative rate (eligible patients missed) by subgroup, 3,500 synthetic patients, with 95%
Wilson intervals; counts are missed / eligible. Open dots: groups with fewer than 30 eligible
patients (reported, not compared). Blue: the two ends of a clear gap. Drawn with
`concordyn run ... --plots`.*

Four reference packs, all built from ProtoScreen's synthetic cohort:

| Pack | What it holds | Headline |
|---|---|---|
| `eligibility-screening-synthetic-v1` | 3,500 patients, CKD protocol: precise, template and planted-fault runs | Every planted fault found exactly (missed women 52/208, 40 silent failures, 60 bad quotes, 25 skipped). Template misses every eligible patient without a CKD flag. |
| `eligibility-screening-t2d-synthetic-v1` | 3,500 patients, type 2 diabetes protocol: the same three runs | Every planted fault found exactly, including a gap in a group exactly at the minimum size. Template misses 132 of 132 eligible patients with obesity. |
| `eligibility-trajectory-synthetic-v1` | 500 five-step agent runs, clean and with planted faults | Every planted step fault found exactly: 40 decisions without a successful screen (30 skipped it, mostly age 75+; 10 decided after it failed), 25 facts changed, 20 fabricated quotes, 10 decisions after an error. |
| `protoscreen-agent-recorded-v1` | 150 real runs of ProtoScreen's agent, driven by claude-haiku-4-5 | 150/150 correct, screened before every decision, 600/600 tool arguments right. One wrong free-text claim ("No obesity (BMI 33.5)") that no metric catches yet. |

How "found exactly" is checked: the build scripts count the expected answers directly, separately
from Concordyn's code, and the tests require Concordyn to match them. Full tables, both figures and
the recorded-run findings: **[docs/results.md](https://github.com/certivyn/concordyn/blob/main/docs/results.md)**.

## 3. What a report contains

| Section | What it tells you |
|---|---|
| Coverage | How many cases the agent actually answered. Skipped cases are excluded from the metrics, so low coverage can flatter the rest. |
| Overall agreement | Accuracy, precision, recall, F1, false-negative rate (FNR), false-positive rate (FPR), each with counts and a 95% interval. |
| Subgroup equity | Each metric by subgroup (and by combinations, such as sex × race), plus each group against everyone else and the largest gap, all with intervals. Groups too small for a metric are shown but not compared. |
| Calibration | Expected calibration error (ECE) with a bootstrap interval, Brier score, a reliability table, ECE by subgroup, and a flag saying whether the calibration numbers are informative at all. |
| Silent failures | Wrong answers given with high confidence (default ≥ 0.8), by type and by subgroup, with record IDs. |
| Citation grounding | Whether each quoted span exists in the source, and whether its position is right. |
| Gold-label agreement | When several people labelled each record: how much they agreed (Fleiss' kappa), and the agent's score on the records they all agreed on. |
| Agent runs | Whether required checks came before each decision or action, whether facts stayed right through to the decision, whether quotes on steps are real, which steps were confidently wrong, and runs that kept going after an error. |
| Provenance | Concordyn and schema versions, data origin, gold-label source, SHA-256 fingerprints of the inputs and settings, and the limitations that apply to this run. |

Every report comes as JSON (for machines and the Certivyn gate) and Markdown (for people), with
optional figures. Every metric's definition: [docs/metrics.md](https://github.com/certivyn/concordyn/blob/main/docs/metrics.md).

## 4. Quick start

**From PyPI** (the four reference packs are included, so this works offline):

```bash
pip install concordyn            # add [plots] for figures, [mcp] for the MCP server
concordyn list
concordyn run eligibility-screening-t2d-synthetic-v1 template --md report.md
```

**From source**, to run the tests or build packs. **Windows (PowerShell):**

```powershell
git clone https://github.com/certivyn/concordyn.git
cd concordyn
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m pytest
concordyn run eligibility-screening-synthetic-v1 planted_faults --md planted_report.md
```

**macOS / Linux:**

```bash
git clone https://github.com/certivyn/concordyn.git
cd concordyn
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m pytest
concordyn run eligibility-screening-synthetic-v1 planted_faults --md planted_report.md
```

Other commands:

```bash
concordyn list                                            # packs and their runs
concordyn run eligibility-trajectory-synthetic-v1 planted_faults --md runs_report.md   # agent runs
concordyn run eligibility-screening-t2d-synthetic-v1 template --plots figures/     # report figures
concordyn plot report.json --out figures/                 # figures from a saved JSON report
concordyn verify-pack eligibility-screening-synthetic-v1  # check files against published checksums
concordyn validate --records my_records.jsonl --config my_config.yaml
concordyn evaluate --records my_records.jsonl --config my_config.yaml --source protocol=protocol.txt --md report.md
concordyn serve                                           # MCP server over stdio
```

Optional extras: `concordyn[plots]` (matplotlib, for figures) and `concordyn[mcp]` (the MCP
server). `.[dev]` includes both. The core needs only Pydantic and PyYAML.

## 5. Use your own data

Each record is one case: the agent's answer, the gold answer, the subgroups, and any quotes the
agent gave as evidence. One record per line in a `.jsonl` file:

```json
{"record_id": "PT-0001",
 "final_output": {"label": "eligible", "p_positive": 0.91},
 "gold": {"label": "eligible", "annotations": ["eligible", "eligible", "ineligible"]},
 "subgroup_fields": {"sex": "Female", "race_ethnicity": "Black", "site": null},
 "citation_spans": [{"text": "eGFR between 20 and 90", "start": 214, "end": 236, "source_id": "protocol"}]}
```

Only `record_id`, `final_output.label` and `gold.label` are required. Everything else turns on
more of the report. Missing subgroup values are fine: they are counted and left out, never guessed.

Settings (`my_config.yaml`):

```yaml
positive_label: eligible      # required for yes/no tasks
subgroup_columns: [sex, race_ethnicity, site]
intersections: [[sex, race_ethnicity]]
min_denominator: 30           # smallest denominator a group needs to be compared
```

From Python:

```python
from concordyn import evaluate
from concordyn.reporting import to_markdown

report = evaluate(records, {"positive_label": "eligible"}, sources={"protocol": protocol_text},
                  provenance={"data_origin": "deidentified"})
print(report.overall.fnr.value, report.silent_failures.n_silent)
open("report.md", "w", encoding="utf-8").write(to_markdown(report))
```

For agent runs, add `trajectory` steps, and say in `gold` what must happen before a decision and
which facts must be right:

```json
{"record_id": "PT-0001",
 "final_output": {"label": "eligible", "p_positive": 0.93},
 "gold": {"label": "eligible",
          "required_before": [{"action": {"effect": "decide"}, "requires": [{"tool_name": "screen_patient"}]}],
          "facts": {"egfr": 52.3, "diabetes": true}},
 "trajectory": [
   {"step_id": "s1", "action_type": "tool_call", "tool_name": "get_patient_record", "effect": "read",
    "facts": {"egfr": 52.3, "diabetes": true}},
   {"step_id": "s2", "action_type": "tool_call", "tool_name": "screen_patient", "effect": "none"},
   {"step_id": "s3", "action_type": "decision", "effect": "decide", "label": "eligible", "confidence": 0.93}]}
```

Full field list: [docs/data_schema.md](https://github.com/certivyn/concordyn/blob/main/docs/data_schema.md). A worked example on a different task:
[examples/bring_your_own_data](https://github.com/certivyn/concordyn/tree/main/examples/bring_your_own_data). Running on private data inside an
institution: [docs/private_deployment.md](https://github.com/certivyn/concordyn/blob/main/docs/private_deployment.md). Adding a pack:
[docs/adding_benchmarks.md](https://github.com/certivyn/concordyn/blob/main/docs/adding_benchmarks.md).

## 6. Checking a live run, with no gold label

Scoring needs a gold label, which a live run doesn't have yet. `check_runs` checks what can be
checked without one: were the required checks done before the decision, were the values the
request named (patient, protocol) kept right, are the quotes really in the source, did a step fail?

```python
from concordyn import check_runs

rules = [{"action": {"effect": "decide"}, "requires": [{"tool_name": "screen_patient"}]}]
result = check_runs(runs, settings={"required_before": rules}, sources={"protocol": protocol_text})
for run in result.runs:
    print(run.record_id, run.decision, run.issues)   # e.g. SYN-00042 eligible ['missing_check']
```

Each run gets sorted issue codes such as `missing_check`, `fact_mismatch`, `quote_not_found` or
`decided_after_error`. Concordyn applies no thresholds: a gate decides what to allow. On the
planted-fault pack, `check_runs` finds exactly the runs that `evaluate` finds, without the gold
labels; on the 150 recorded runs it finds no issues.

## 7. MCP server and the gate contract

Agents, pipelines and Certivyn's Measurement Gate can call Concordyn directly:

```bash
pip install "concordyn[mcp]"     # from a source checkout: pip install -e ".[mcp]"
concordyn serve
```

Tools: `list_available_benchmarks`, `run_benchmark`, `evaluate_predictions`,
`evaluate_trajectories`, `check_runs`, `validate_records`, `verify_benchmark`,
`render_report_markdown`, `get_schemas`. Inputs and outputs are typed, and input errors come back
with the field path and a hint for every problem.

The fields a gate may rely on, and the promises about them, are in
[docs/gate_contract.md](https://github.com/certivyn/concordyn/blob/main/docs/gate_contract.md). Tests read that document and call the tools the
way a gate does, so a breaking change fails CI.

```json
{ "mcpServers": { "concordyn": { "command": "concordyn", "args": ["serve"] } } }
```

## 8. What Concordyn does not do

- It does not establish clinical ground truth. It measures agreement with *your* gold labels.
- It cannot fix biased gold labels. Annotator agreement shows disagreement, not shared bias.
- It cannot measure equity on fields you don't supply, or on groups too small to compare.
- Citation grounding checks that a quote exists in the source, not that it supports the decision.
- Step metrics follow the gold you write. A check or fact the gold doesn't name is not measured.
- `check_runs` shows whether a live run followed its rules, not whether its decision is right.
- Facts are checked in what an agent passes to its tools, not in its free text.
- It does not replace clinical validation, regulatory review, or human oversight.
- This repository contains synthetic data only. Results here say nothing about real patients.

How Concordyn narrows the limits that a measurement tool *can* do something about (small groups,
many comparisons, uninformative calibration, disputed labels, skipped cases, reproducibility):
[docs/limitations.md](https://github.com/certivyn/concordyn/blob/main/docs/limitations.md). What broke while building it, and the fixes:
[docs/development_notes.md](https://github.com/certivyn/concordyn/blob/main/docs/development_notes.md).

## 9. Relation to ProtoScreen and Certivyn

- **[ProtoScreen](https://github.com/certivyn/protoscreen)** built and evaluated one
  eligibility-screening pipeline. Its hold-out set stays frozen. Concordyn generalises its
  evaluation ideas to any labelled task and uses its synthetic cohort for the reference packs.
- **[Certivyn](https://github.com/certivyn/certivyn)** (in development) calls Concordyn through MCP,
  relying only on the [gate contract](https://github.com/certivyn/concordyn/blob/main/docs/gate_contract.md), to decide whether an agent's output
  may be finalised, sent back for refinement, or passed to a human.

Public demo: [concordyn.streamlit.app](https://concordyn.streamlit.app) ([source](https://github.com/certivyn/concordyn/tree/main/demo)). Code layout:
[docs/architecture.md](https://github.com/certivyn/concordyn/blob/main/docs/architecture.md). Design of v2: [docs/v2_design.md](https://github.com/certivyn/concordyn/blob/main/docs/v2_design.md).

## License and citation

Apache License 2.0 (see `LICENSE`). If you use Concordyn in research, please cite it using
`CITATION.cff`.
