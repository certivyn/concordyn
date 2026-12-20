# Metric definitions

Every rate is reported with its numerator, its denominator and a 95% interval (configurable).
All numbers are rounded to 6 decimals in the JSON report.

## Coverage

answered records with gold ÷ records with gold. Unanswered records are left out of every other
metric, so a report warns whenever coverage is below 1.

## Overall agreement (yes/no tasks)

With TP, FP, TN, FN counted against `positive_label`:

| Metric | Formula | Denominator |
|---|---|---|
| Accuracy | (TP + TN) / n | all scored |
| Precision | TP / (TP + FP) | predicted positive |
| Recall | TP / (TP + FN) | gold positive |
| FNR | FN / (TP + FN) | gold positive |
| FPR | FP / (FP + TN) | gold negative |
| F1 | 2TP / (2TP + FP + FN) | — |

Multiclass tasks report accuracy plus macro-averaged precision, recall and F1 (a class with no
predictions counts as 0, matching scikit-learn's `zero_division=0`) and per-class values.

**Intervals:** Wilson score interval for each rate. It stays inside 0–1 and behaves well with
small counts, unlike the simple ± 1.96 × SE interval.

## Subgroup equity

For each subgroup column (and each requested intersection), and each equity metric:

1. **Group estimate**, with its own denominator and Wilson interval.
2. **Compared or not.** A group is compared on a metric only if that metric's denominator is at
   least `min_denominator`. A group's FNR denominator is its number of gold-positive records, so a
   large group with few positives is not compared on FNR. Groups that aren't compared are still
   shown, with the reason.
3. **Group vs everyone else** in the same column (records with that column missing are left
   out): difference with a Newcombe hybrid-score interval. "Clear gap" means the interval
   excludes zero.
4. **Largest gap:** highest vs lowest compared group, with a Newcombe interval.

Newcombe's method combines two Wilson intervals and holds its coverage with small counts and rates
near 0 or 1. It is checked against Newcombe (1998) and statsmodels in the tests.

Each report states how many comparisons were made. With a 95% interval, about 1 in 20 can exclude
zero by chance, so a single "clear gap" among dozens of comparisons is weak evidence on its own.

## Calibration

- **Yes/no tasks:** `p_positive` against the gold rate (a reliability diagram).
  **Multiclass:** confidence in the chosen label against accuracy.
- **ECE** = Σ over bins (records in bin ÷ all records) × |mean predicted − observed rate|, using
  equal-width bins (default 10). A value of 1.0 falls in the top bin.
- **Interval:** percentile bootstrap (default 1,000 resamples, fixed seed). For very large inputs
  the number of resamples is reduced, and a note says so.
- **Brier score** = mean of (p − outcome)².
- **ECE by subgroup** for groups with at least `min_denominator` records with probabilities.
- **Informative** is `false` when there are no wrong answers (recalibration would map everything
  to 0 or 1, so a low ECE proves nothing) or fewer than 100 records. A note is also added when
  there are 5 or fewer distinct probability values (a fixed confidence schedule, not a fitted
  model).

## Silent failures

Records where the answer is wrong **and** confidence ≥ `silent_failure_threshold` (default 0.8).
Reported: count, rate among confident answers, rate among all scored answers, split into false
positives and false negatives (yes/no) and by subgroup, with the record IDs (capped at
`max_listed_records`).

## Citation grounding

Each cited span gets one status:

| Status | Meaning |
|---|---|
| `exact` | Positions given, and the source text at those positions equals the quote. |
| `offset_mismatch` | The quote exists in the source, but not at the given positions. |
| `found_no_offsets` | No positions given; the quote exists in the source. |
| `not_found` | The quote does not appear in the source. |
| `unverifiable` | No source text available for it. |

- **Grounded** = (exact + offset_mismatch + found_no_offsets) ÷ verifiable spans.
- **Exact** = exact ÷ verifiable spans that gave positions.
- Records without citations are counted, not failed.

Matching is exact text (case and spaces matter). It proves a quote is real, not that it supports
the decision.

## Gold-label agreement

Uses records with two or more `gold.annotations`.

- **Mean pairwise agreement:** for each record, the share of annotator pairs that agree, then
  averaged over records.
- **Fleiss' kappa:** agreement beyond chance, generalised to a varying number of annotators per
  record. Undefined (null) when chance agreement is 1.
- **Non-unanimous records**, and records where the gold label differs from a strict annotator
  majority.
- **Unanimous only:** the overall metrics recomputed on records where every annotator agreed. A
  big change from the overall numbers means the agent's score depends on disputed labels.

## Determinism

The core uses only the Python standard library for arithmetic (`math.fsum`, `statistics`,
`random` with a fixed seed). Reports are serialised in a fixed field order with fixed rounding,
so the same inputs and settings give the same bytes on any operating system. The report carries
SHA-256 fingerprints of the inputs (records + sources) and of the settings.
