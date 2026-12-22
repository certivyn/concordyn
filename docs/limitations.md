# Limitations

## Permanent

These describe what any measurement of agreement can and cannot do. They will not be removed.

1. **Agreement, not truth.** Concordyn measures agreement with the gold labels you supply. It does
   not establish clinical ground truth.
2. **Gold quality limits everything.** Low-quality or biased gold labels produce misleading
   results on every metric, including equity and calibration. Annotator agreement (when supplied)
   shows where annotators disagree. It cannot show a bias they all share.
3. **Equity needs data.** Equity results exist only for the subgroup fields you supply, and only
   for groups large enough to compare. Missing values are counted and left out, never imputed.
4. **Not a substitute** for clinical validation, regulatory review, institutional governance or
   human oversight.
5. **Citation grounding is textual.** It checks that a quote exists in the source (and where).
   It does not judge whether the quote supports the decision.

## How Concordyn narrows the usual limits of evaluation

Some limits are permanent (above). These are the ones a measurement tool *can* do something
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
| Schemas changing under users | Each published schema ([v1.0](schemas/v1.0), [v1.1](schemas/v1.1)) is frozen by a test. Schema 1.1 only adds optional fields, and a test checks that every v1.0 record gets exactly the numbers and input fingerprint Concordyn 1.0 gave it. |
| Right answers reached the wrong way | Agent runs are scored step by step: required checks before each decision, facts kept right, quotes on steps, confident wrong steps. |
| An agent that cuts corners for some patients | "Checks before acting" is compared across subgroups under the same minimum-count rule. |
| Scoring an agent's own claims | Checks are judged by the steps the run shows, not by what the agent says it checked. |

## Current (2.0), planned to shrink

- Trajectory metrics follow the gold you write: a missing required check or fact is not measured,
  and checks are judged by what the run shows, not by the agent's own claims.
- `check_runs` (live runs, no gold label) shows whether a run followed its rules, kept the values
  it was given and quoted real text. It cannot show whether the decision is correct.
- Facts are compared in the arguments an agent passes to its tools, not in its free text. In the
  recorded pack, one answer said "No obesity (BMI 33.5 kg/m²)": the decision was right, the
  sentence was wrong, and no metric caught it. Checking free-text claims against the record is a
  candidate metric after 2.0.0.
- The recorded pack (`protoscreen-agent-recorded-v1`) is one model (claude-haiku-4-5), recorded
  once, on synthetic patients and one task. Another model, day or setting can behave differently.
- Two final-answer reference packs (synthetic CKD and type 2 diabetes eligibility), both on the
  same synthetic cohort. A heart-failure pack and a pack from real ClinicalTrials.gov eligibility
  text are planned.
- Figures are drawn with matplotlib, whose image files can differ slightly between versions and
  systems. The numbers behind each figure are exact and tested; the images are not compared byte
  for byte.
- Exact-match citation checking only (no whitespace-tolerant or fuzzy matching).
- No built-in run history or monitoring. Reports are files; [Certivyn](https://github.com/certivyn/certivyn) keeps a run history
  and trends.
- Comparisons are reported with a count and a warning, not with a multiple-comparison correction.

## About the reference pack

- Fully synthetic patients (ProtoScreen generator, seed 42). The generator is race-blind, so race
  differences in the pack come from the screener or the planted faults, not from disease
  prevalence.
- Gold labels are deterministic rules written from the protocol text, not clinician labels.
- The template run is a baseline designed to show one known failure, not a real product.
- The planted faults are deliberately simple and well separated. Real errors are messier and
  overlap.
