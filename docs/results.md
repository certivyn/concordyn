# Results

Everything Concordyn reports on its reference packs, in full. The README has the summary.
All packs are built from [ProtoScreen](https://github.com/certivyn/protoscreen)'s fully
synthetic cohort; nothing here says anything about real patients.

## Proof that the measurements work: planted faults

A tool that measures errors has to be shown to find errors. The CKD pack
(`eligibility-screening-synthetic-v1`) includes a run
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

![Planted faults found by Concordyn](figures/planted_faults.png)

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


## The reference runs

Pack: `eligibility-screening-synthetic-v1`, 3,500 synthetic patients (ProtoScreen generator, seed
42) screened against an original CKD-style eligibility protocol. 423 are eligible under the gold
rules.

| Run | Accuracy | FNR | Silent failures | ECE (informative?) | What it shows |
|---|---:|---:|---:|---|---|
| `precise` | 1.000 | 0.000 (0/423) | 0 | 0.085 (no) | A screener that matches gold. Concordyn says its calibration numbers mean little: there are no errors, and only 4 confidence values. |
| `template` | 0.881 | 0.775 (328/423) | 418 | 0.039 (yes) | ProtoScreen's template baseline, which swaps "eGFR between 20 and 90" for "has a CKD diagnosis". It misses every eligible patient without the diagnosis flag (FNR 1.000 vs 0.000). |
| `planted_faults` | 0.974 | 0.123 (52/423) | 40 | 0.150 (yes) | Planted faults, above. |

The template row shows why calibration error alone is not enough. Its ECE is the lowest of the
three, yet 418 of its wrong answers were given at 0.88 confidence. Concordyn reports both.

Full reports: `benchmarks/eligibility-screening-synthetic-v1/expected/*.report.json`.

The type 2 diabetes pack (`eligibility-screening-t2d-synthetic-v1`) runs the same three ways:

| Run | Accuracy | FNR | Silent failures | ECE (informative?) | What it shows |
|---|---:|---:|---:|---|---|
| `precise` | 1.000 | 0.000 (0/258) | 0 | 0.096 (no) | Matches gold. |
| `template` | 0.957 | 0.562 (145/258) | 151 | 0.077 (yes) | Swaps "BMI 40 or more" for the obesity flag and "eGFR 45 or more" for "no CKD flag". It misses every eligible patient with obesity (BMI 30 to 39.9): 132 of 132, against 13 of 126 without. |
| `planted_faults` | 0.991 | 0.140 (32/228) | 20 | 0.129 (yes) | Planted faults, above. |

Accuracy of 0.957 sounds good. The subgroup view shows who pays for it:

![Diabetes template screener misses every eligible patient with obesity](figures/t2d_template_fnr.png)

*Template run, diabetes pack, 3,500 synthetic patients. False-negative rate (eligible patients
missed) by subgroup, with 95% Wilson intervals; counts are missed / eligible in the group. Open
dots are groups with fewer than 30 eligible patients (reported, not compared). Blue marks the two
ends of a clear gap. Drawn with `concordyn.reporting.plots`, the same code that `--plots` uses.*

## Agent runs: checks before acting, facts kept right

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
free text, so this error does not appear in the report (see [limitations](limitations.md)).
