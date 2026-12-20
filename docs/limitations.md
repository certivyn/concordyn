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

## Current (v1), planned to shrink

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
- No built-in run history or monitoring. Reports are files; Certivyn will add storage and trends.
- Comparisons are reported with a count and a warning, not with a multiple-comparison correction.

## About the reference pack

- Fully synthetic patients (ProtoScreen generator, seed 42). The generator is race-blind, so race
  differences in the pack come from the screener or the planted faults, not from disease
  prevalence.
- Gold labels are deterministic rules written from the protocol text, not clinician labels.
- The template run is a baseline designed to show one known failure, not a real product.
- The planted faults are deliberately simple and well separated. Real errors are messier and
  overlap.
