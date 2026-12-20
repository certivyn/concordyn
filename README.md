# Concordyn

**Measure how closely clinical AI agents agree with your reference answers, by subgroup, with honest confidence.**

[![tests](https://github.com/efchea1/concordyn/actions/workflows/tests.yml/badge.svg)](https://github.com/efchea1/concordyn/actions/workflows/tests.yml)
· Apache 2.0 · Python 3.11+ · Synthetic data only in this repository · Not for clinical use

> **What Concordyn measures:** agreement between an agent's answers and the gold labels you
> supply. It does **not** measure clinical truth. If the gold labels are wrong or biased, every
> number Concordyn reports, including the equity and calibration numbers, will be misleading too.

**Status (December 20, 2026), v2.0.0a4:** Concordyn now scores agent runs step by step as well as
final answers. It checks whether required checks came before each decision, whether facts stayed
right, whether step quotes are real, and which steps were confidently wrong. Record schema 1.1 only
adds optional fields; every v1.0 record gets exactly the same numbers. Four reference packs are
built from [ProtoScreen](https://github.com/efchea1/protoscreen)'s synthetic cohort: final answers
on a CKD protocol and on a type 2 diabetes protocol, generated agent runs with planted faults, and
**150 agent runs recorded from a real model** (claude-haiku-4-5). `check_runs` checks a single
live run with no gold label, a [gate contract](docs/gate_contract.md) lists what a gate may rely
on, and `--plots` draws the subgroup and calibration figures. There are 163 tests, including
checks that every planted fault is found exactly, and byte-for-byte checks of the reference
reports that CI runs on Windows, macOS and Linux (Python 3.11–3.13). Next: the 2.0.0 release
([design](docs/v2_design.md)).

Concordyn is the measurement layer for [Certivyn](https://github.com/efchea1/certivyn) (a platform for gating and improving clinical
agents, not yet released). It grew out of [ProtoScreen](https://github.com/efchea1/protoscreen),
which showed the approach on one eligibility-screening task.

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
- **Whether the measurement itself can be trusted.** Small subgroups, missing demographic fields
  and disputed gold labels can all make a result look stronger, or weaker, than it is.

Concordyn reports all of these together, with confidence intervals, and says plainly when a number
is not informative.

## 2. What a report contains

| Section | What it tells you |
|---|---|
| Coverage | How many cases the agent actually answered. Skipped cases are excluded from the metrics, so low coverage can flatter the rest. |
| Overall agreement | Accuracy, precision, recall, F1, false-negative rate (FNR), false-positive rate (FPR), each with counts and a 95% interval. |
| Subgroup equity | Each metric by subgroup (and by combinations, such as sex × race), plus each group against everyone else and the largest gap, all with intervals. Groups too small for a metric are shown but not compared. |
| Calibration | Expected calibration error (ECE) with a bootstrap interval, Brier score, a reliability table, ECE by subgroup, and a flag saying whether the calibration numbers are informative at all. |
| Silent failures | Wrong answers given with high confidence (default ≥ 0.8), by type and by subgroup, with record IDs. |
| Citation grounding | Whether each quoted span exists in the source, and whether its position is right. |
| Gold-label agreement | When several people labelled each record: how much they agreed (Fleiss' kappa), and the agent's score on the records they all agreed on. |
| Agent runs | For step-by-step runs: whether required checks came before each decision or action, whether facts stayed right through to the decision, whether quotes on steps are real, which steps were confidently wrong, and runs that kept going after an error. |
| Provenance | Concordyn and schema versions, data origin, gold-label source, SHA-256 fingerprints of the inputs and settings, and the limitations that apply to this run. |

Every report comes as JSON (for machines and the Certivyn gate) and Markdown (for people).

## 3. Proof that the measurements work: planted faults

A tool that measures errors has to be shown to find errors. The reference pack includes a run
where known mistakes were planted on purpose into otherwise perfect predictions. The expected
answers were worked out by simple counting in the build script, separately from Concordyn's own
code. The tests then check that Concordyn finds exactly those numbers.

| Planted on purpose | Expected | Concordyn found |
|---|---|---|
| Missed 25% of eligible women (low confidence) | FNR women 52/208, men 0/215 | 52/208 vs 0/215; gap 0.250 (95% CI 0.193 to 0.313), flagged as a clear gap |
| 40 ineligible men called eligible at 0.97 confidence | 40 silent failures, all false positives, all men | 40, all false positives, all men, same record IDs |
| 40 fabricated quotes, 20 real quotes with wrong positions | 40 not found, 20 position mismatches | 40 and 20 |
| No answer for 25 records | coverage 3,475 / 3,500 | 3,475 / 3,500, with a warning |
| Probabilities pushed toward 0.5 for Hispanic ineligible patients | Hispanic has the worst calibration | Hispanic ECE 0.41 vs 0.07–0.09 for the other groups |

![Planted faults found by Concordyn](docs/figures/planted_faults.png)

*Planted-faults run, 3,475 scored synthetic patients. **a**, False-negative rate by sex and by
race/ethnicity, with 95% Wilson intervals; the counts are eligible patients missed / eligible
patients in the group. Open circles are groups with fewer than 30 eligible patients, which
Concordyn reports but does not compare. **b**, Expected calibration error by race/ethnicity (all
groups have at least 30 records). Blue marks the groups where faults were planted. Drawn from the
committed report by `scripts/make_readme_figure.py`.*

The same run shows two things a reader should expect from real data:

- **The minimum-size rule works.** Asian patients have only 29 eligible cases, under the minimum
  of 30, so their FNR is reported but not compared.
- **Knock-on gaps are real.** Errors planted on women also created "clear" gaps in other columns,
  such as diabetes, because those columns overlap with sex in the data. This is why each report
  warns how many comparisons were made.

A second pack, `eligibility-screening-t2d-synthetic-v1` (type 2 diabetes protocol, 258 eligible),
plants faults on paths the CKD pack does not use. Concordyn again finds exactly what was planted:

| Planted on purpose | Concordyn found |
|---|---|
| 12 of the 30 eligible patients aged 75+ missed (30 is exactly the minimum size) | 75+ FNR 12/30, compared, flagged as a clear gap (0.400 vs 0.000; CI 0.209 to 0.577) |
| 20 eligible patients called ineligible at 0.98 confidence | 20 silent failures, all false negatives, same record IDs |
| No answer for 30 eligible patients (an agent skipping hard cases) | coverage 3,470 / 3,500, with a warning |
| Probabilities pushed toward 0.5 for Black ineligible patients | Black ECE 0.39 vs 0.08–0.09 for the other groups |
| 30 fabricated quotes, 15 at shifted positions | 30 not found, 15 position mismatches |
| (Only 23 eligible Black patients remain after the skips) | Black FNR reported but not compared |

## 4. The reference runs

Pack: `eligibility-screening-synthetic-v1`, 3,500 synthetic patients (ProtoScreen generator, seed
42) screened against an original CKD-style eligibility protocol. 423 are eligible under the gold
rules.

| Run | Accuracy | FNR | Silent failures | ECE (informative?) | What it shows |
|---|---:|---:|---:|---|---|
| `precise` | 1.000 | 0.000 (0/423) | 0 | 0.085 (no) | A screener that matches gold. Concordyn says its calibration numbers mean little: there are no errors, and only 4 confidence values. |
| `template` | 0.881 | 0.775 (328/423) | 418 | 0.039 (yes) | ProtoScreen's template baseline, which swaps "eGFR between 20 and 90" for "has a CKD diagnosis". It misses every eligible patient without the diagnosis flag (FNR 1.000 vs 0.000). |
| `planted_faults` | 0.974 | 0.123 (52/423) | 40 | 0.150 (yes) | Section 3. |

The template row shows why calibration error alone is not enough. Its ECE is the lowest of the
three, yet 418 of its wrong answers were given at 0.88 confidence. Concordyn reports both.

Full reports: `benchmarks/eligibility-screening-synthetic-v1/expected/*.report.json`.

The type 2 diabetes pack (`eligibility-screening-t2d-synthetic-v1`) runs the same three ways:

| Run | Accuracy | FNR | Silent failures | ECE (informative?) | What it shows |
|---|---:|---:|---:|---|---|
| `precise` | 1.000 | 0.000 (0/258) | 0 | 0.096 (no) | Matches gold. |
| `template` | 0.957 | 0.562 (145/258) | 151 | 0.077 (yes) | Swaps "BMI 40 or more" for the obesity flag and "eGFR 45 or more" for "no CKD flag". It misses every eligible patient with obesity (BMI 30 to 39.9): 132 of 132, against 13 of 126 without. |
| `planted_faults` | 0.991 | 0.140 (32/228) | 20 | 0.129 (yes) | Section 3. |

Accuracy of 0.957 sounds good. The subgroup view shows who pays for it:

![Diabetes template screener misses every eligible patient with obesity](docs/figures/t2d_template_fnr.png)

*Template run, diabetes pack, 3,500 synthetic patients. False-negative rate (eligible patients
missed) by subgroup, with 95% Wilson intervals; counts are missed / eligible in the group. Open
dots are groups with fewer than 30 eligible patients (reported, not compared). Blue marks the two
ends of a clear gap. Drawn with `concordyn.reporting.plots`, the same code that `--plots` uses.*

## 5. Agent runs: checks before acting, facts kept right

Final answers can be right for the wrong reasons. From v2, Concordyn also scores the *steps* of an
agent run, against what the gold says the run should have done:

- **Checks before acting:** did every required check happen, without failing, before each decision
  or action? This is compared across subgroups too, to catch an agent that skips checks more often
  for some patients.
- **Facts kept right:** once the agent got a fact right (an eGFR value, say), did it stay right? And
  which facts were right *at the moment it decided*?
- **Step quotes, confident wrong steps, errors:** the v1 checks applied to each step, plus runs that
  carried on after a failed step.

The pack `eligibility-trajectory-synthetic-v1` has 500 five-step runs: read the record, extract
the criteria, screen, decide, record. It has a clean run and a run with planted faults, and the
expected answers were counted by the build script:

| Planted on purpose | Expected | Concordyn found |
|---|---|---|
| 30 runs decided without screening (24 of them age 75+), 10 decided after screening failed | 960 of 1,000 consequential steps verified; "screen_patient" missing 40 times | 960 / 1,000; 40 |
| Skipping concentrated in age 75+ | 75+ lowest: 68 of 92 steps verified | 68 / 92 (0.74 vs 0.99 for ages 50–64), flagged as a clear gap |
| A wrong eGFR stated at the decision step in 25 runs | 25 facts corrupted; 1,975 of 2,000 facts right at decision | 25; 1,975 / 2,000; all 25 in eGFR |
| 20 fabricated quotes on the extraction step | 20 not found | 20 |
| 15 wrong decisions at 0.95 confidence, plus the wrong-eGFR steps given at ≥ 0.8 | 38 confident wrong steps (15 wrong decisions, 23 wrong facts) | 38 (15, 23) |
| 10 runs that decided after a failed step | 10 | 10, with a warning |

The clean run scores 1.000 on every check, with no confident wrong steps.

### Recorded runs from a real model

The pack `protoscreen-agent-recorded-v1` holds 150 runs of ProtoScreen's unchanged `--agent` loop,
driven by claude-haiku-4-5 and recorded once on December 20, 2026. Each run asks the model to screen
one synthetic development patient: 50 runs per protocol (heart failure, CKD, type 2 diabetes), half
of them eligible, phrased one of three ways (protocol ID, plain words such as "the heart failure
trial", or the patient number only). Every turn, tool call, result and final answer is committed in
`recordings/`, so the report can be rebuilt without an API key.

| Check | Result (95% CI) |
|---|---|
| Final answers correct | 150 / 150 (0.975–1.000) |
| Screened before deciding | 150 / 150 (0.975–1.000) |
| Tool arguments right at decision (protocol, patient, mode, extractor) | 600 / 600 (0.994–1.000) |
| Failed steps, runs with no answer | 0, 0 |
| Gaps by protocol, wording, sex, race and ethnicity, age band | none; groups under 30 are shown but not compared |

So on this task the model did its part every time: it picked the right tool and protocol, even when
the request named the trial in plain words or not at all, and it reported the tool's decision
faithfully. The screening itself is done by ProtoScreen's rule-based tool, so this measures the
agent's handling of the tool, not its own clinical judgement. A clean result is still a result, and
150 runs cannot rule out an error rate of up to about 2.5%.

What Concordyn did **not** catch: in one run the model wrote "No obesity (BMI 33.5 kg/m²)". A BMI
of 33.5 is in the obese range; the protocol only excludes BMI ≥ 40, so the decision was right but
the sentence was wrong. Concordyn checks the facts an agent passes to its tools, not claims in its
free text, so this error does not appear in the report (see section 10).

### Checking a live run, with no gold label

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

## 6. Quick start

**Windows (PowerShell):**

```powershell
git clone https://github.com/efchea1/concordyn.git
cd concordyn
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m pytest
concordyn run eligibility-screening-synthetic-v1 planted_faults --md planted_report.md
```

**macOS / Linux:**

```bash
git clone https://github.com/efchea1/concordyn.git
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
concordyn verify-pack eligibility-screening-synthetic-v1  # check files against published checksums
concordyn validate --records my_records.jsonl --config my_config.yaml
concordyn evaluate --records my_records.jsonl --config my_config.yaml --source protocol=protocol.txt --md report.md
concordyn run eligibility-screening-t2d-synthetic-v1 template --plots figures/     # report figures
concordyn plot report.json --out figures/                 # figures from a saved JSON report
concordyn serve                                           # MCP server over stdio
```

Figures need matplotlib, which `.[dev]` includes; on its own: `pip install "concordyn[plots]"`.
They show exactly what the report says (nothing is recomputed): each subgroup's rate with its
interval, open dots for groups too small to compare, the two ends of a clear gap in blue, and a
calibration diagram when probabilities were supplied.

## 7. Use your own data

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
min_denominator: 30           # see section 8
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

Full field list: [docs/data_schema.md](docs/data_schema.md). Every metric's definition:
[docs/metrics.md](docs/metrics.md). A worked example on a different task:
[examples/bring_your_own_data](examples/bring_your_own_data). Running on private data inside an
institution: [docs/private_deployment.md](docs/private_deployment.md).

## 8. How Concordyn narrows the usual limits of evaluation

Some limits are permanent (section 10). These are the ones a measurement tool *can* do something
about:

| Common problem | What Concordyn does |
|---|---|
| A metric tool could have a bug nobody notices | Planted-fault pack with expected answers worked out independently. Interval methods are checked against published reference values, and overall metrics against scikit-learn. |
| Small subgroups give unstable gaps | The minimum count applies to **each metric's own denominator**. For FNR that's the number of truly positive cases in the group, not the group's size. A group of 200 with 5 positives is not compared on FNR. |
| Gaps reported without uncertainty | Every rate has a Wilson interval, and every gap a Newcombe interval. These methods hold up with small counts and rates near 0 or 1. |
| Many comparisons produce chance findings | Each report states how many comparisons were made, and how many could cross zero by chance alone. |
| Missing demographic fields | Counted per column and left out; never imputed. |
| Averages hide intersections | Optional combined groups (for example sex × race), under the same minimum-count rule. |
| Calibration numbers that look good but mean nothing | Reports flag runs with no errors or few distinct probabilities as **not informative**, and give a bootstrap interval for ECE. |
| Questionable gold labels | With several annotators per record, Concordyn reports their agreement and recomputes the agent's score on undisputed records only. |
| Agents that skip hard cases | Coverage is reported, with a warning whenever any case went unanswered. |
| "Works on my machine" | The core needs only Pydantic and PyYAML, and uses plain-Python statistics. CI checks byte-identical reports on Windows, macOS and Linux with Python 3.11–3.13. Packs carry SHA-256 checksums that also hold across Windows line endings. |
| Schemas changing under users | Each published schema ([v1.0](docs/schemas/v1.0), [v1.1](docs/schemas/v1.1)) is frozen by a test. Schema 1.1 only adds optional fields, and a test checks that every v1.0 record gets exactly the numbers and input fingerprint Concordyn 1.0 gave it. |
| Right answers reached the wrong way | Agent runs are scored step by step: required checks before each decision, facts kept right, quotes on steps, confident wrong steps. |
| An agent that cuts corners for some patients | "Checks before acting" is compared across subgroups under the same minimum-count rule. |
| Scoring an agent's own claims | Checks are judged by the steps the run shows, not by what the agent says it checked. |

## 9. What broke while building it, and the fix

| Problem | How it showed up | Fix |
|---|---|---|
| ProtoScreen's hold-out was too small for subgroup checks | The 500-patient hold-out has 61 eligible patients, so no subgroup could reach 30 eligible on both sides of a comparison. Every FNR gap would have been skipped. | The reference pack uses all 3,500 synthetic patients (423 eligible). ProtoScreen's frozen hold-out is untouched. |
| A reference value in a test was wrong | One interval test failed: it expected a lower bound of 0.0026 for 6/7 vs 2/7. | Checked against statsmodels, which agreed with Concordyn (0.0582). The remembered value was wrong, not the code. Every reference value in the tests is now checked against statsmodels. |
| Equal rates hid the comparison | On the precise run, every group's FNR was 0, and the "largest gap" line disappeared, which read as "not checked". | The comparison now picks two different groups, so equal rates show a gap of 0. |
| Windows line endings would break things | A Windows checkout can turn `\n` into `\r\n`, which changes file checksums and shifts every citation position by one character per line. | `.gitattributes` keeps `\n`, and the reader and checksum code also turn `\r\n` into `\n`. A test copies the pack with Windows line endings and checks that it still verifies. |
| The schema check would fail for no reason | Comparing the exact JSON Schema text would fail on a newer Pydantic that formats schemas slightly differently. | The test compares the contract (field names, required fields, allowed values). A separate check confirms that renaming a field is still caught. |
| MCP tests could hide CLI tests | The tests skip themselves when FastMCP is missing. Because they shared a file with the CLI tests, those would have been skipped too. | Separate test files, so the CLI tests always run. |
| v2 changed the fingerprint of v1 data | The compatibility test found that v1 records got a new input fingerprint in v2, because the new empty schema 1.1 fields were included in the hash. The numbers were identical, but the fingerprint no longer identified the same input. | Empty new-in-1.1 fields are left out of the hash, so v1.0 data keeps exactly the fingerprint Concordyn 1.0 gave it. A test checks this against the 1.0 reports. |
| The pack README could break the pack | Adding a README after writing checksums made the pack fail verification, and a rebuild would have deleted it. | The build script writes the README too. Two rebuilds from scratch give identical files. |

## 10. What Concordyn does not do

- It does not establish clinical ground truth. It measures agreement with *your* gold labels.
- It cannot fix biased gold labels. Annotator agreement shows disagreement, not shared bias.
- It cannot measure equity on fields you don't supply, or on groups too small to compare.
- Citation grounding checks that a quote exists in the source, not that it supports the decision.
- It does not replace clinical validation, regulatory review, or human oversight.
- Step metrics follow the gold you write. A check or fact the gold doesn't name is not measured.
- `check_runs` shows whether a live run followed its rules, not whether its decision is right.
- Facts are checked in what an agent passes to its tools, not in its free text. A wrong sentence
  in an otherwise correct answer is not caught (the BMI example in section 5).
- The recorded pack is one model, recorded once, on synthetic patients and one task.
- This repository contains synthetic data only. Results here say nothing about real patients.

More detail: [docs/limitations.md](docs/limitations.md).

## 11. MCP server

Agents, pipelines and Certivyn's Measurement Gate can call Concordyn directly:

```bash
pip install -e ".[mcp]"
concordyn serve
```

Tools: `list_available_benchmarks`, `run_benchmark`, `evaluate_predictions`,
`evaluate_trajectories`, `check_runs`, `validate_records`, `verify_benchmark`,
`render_report_markdown`, `get_schemas`. Inputs and outputs are typed, and input errors come back
with the field path and a hint for every problem. The fields a gate may rely on, and the promises
about them, are in [docs/gate_contract.md](docs/gate_contract.md).

Example client configuration:

```json
{ "mcpServers": { "concordyn": { "command": "concordyn", "args": ["serve"] } } }
```

## 12. Repository layout

```
concordyn/
  schemas/      record, settings, report and live-run check models (Pydantic v2)
  engine/       metrics: classification, equity, calibration, silent failures, citations, agreement,
                agent runs (trajectory.py), live-run checks with no gold label (checks.py)
  packs/        benchmark pack loader and checksum verification
  reporting/    Markdown renderer (JSON comes from the report model); figures (plots.py, optional)
  mcp_server/   FastMCP server
  cli.py        command line
benchmarks/eligibility-screening-synthetic-v1/   final-answer pack (CKD), expected answers, golden reports
benchmarks/eligibility-screening-t2d-synthetic-v1/  final-answer pack (type 2 diabetes)
benchmarks/eligibility-trajectory-synthetic-v1/  agent-run pack, expected answers, golden reports
benchmarks/protoscreen-agent-recorded-v1/        150 real agent runs (built from recordings/)
examples/bring_your_own_data/                    a second task, with several annotators per record
docs/                                            schemas (v1.0, v1.1), metrics, v2 design, gate contract, packs, private use, limitations
scripts/                                         pack builders and README figure (maintainers), schema export
recordings/                                      recorded real agent runs (source of the recorded pack)
tests/                                           163 tests; fixtures/v1.0 holds Concordyn 1.0's reports
```

## 13. Relation to ProtoScreen and Certivyn

- **[ProtoScreen](https://github.com/efchea1/protoscreen)** built and evaluated one eligibility-screening pipeline. Its hold-out set stays
  frozen. Concordyn takes its evaluation ideas, generalises them to any labelled task, and uses
  its synthetic cohort for the reference pack.
- **[Certivyn](https://github.com/efchea1/certivyn)** (planned) will call Concordyn through MCP to decide whether an agent's output
  may be finalised, sent back for refinement, or passed to a human.

## 14. Next

Remaining for 2.0.0 ([design](docs/v2_design.md)): release tidy-up (shorter README with the long
tables moved to `docs/`, release notes, tag). Then: Concordyn on PyPI and a public demo.

After that, the Measurement Gate (thresholds; allow / refine / human review) is built in
[Certivyn](https://github.com/efchea1/certivyn), which installs Concordyn as a package and relies
only on the [gate contract](docs/gate_contract.md).

## License and citation

Apache License 2.0 (see `LICENSE`). If you use Concordyn in research, please cite it using
`CITATION.cff`.
