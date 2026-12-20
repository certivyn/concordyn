# Gate contract

What a gate (such as [Certivyn](https://github.com/certivyn/certivyn)'s Measurement Gate) may rely on
when it calls Concordyn. Design: [v2_design.md](v2_design.md), section 8.

Concordyn measures and reports. It applies **no thresholds** and never decides allow, refine or
human review: that is the gate's job.

## Two ways to call Concordyn

| Situation | Tool (MCP) | Python | Needs a gold label? |
|---|---|---|---|
| Is this agent version good enough? (benchmark) | `run_benchmark`, `evaluate_predictions`, `evaluate_trajectories` | `evaluate()` | Yes |
| Did this live run follow its rules? | `check_runs` | `check_runs()` | No |

`check_runs` shows whether a run did its required checks before deciding, kept the values it was
given, quoted real text and avoided failed steps. It does **not** show whether the decision is
correct.

## Promises

1. A field listed below is never removed or renamed, and never changes type or meaning, without
   a new **major** version of Concordyn.
2. New fields may be added in any version. A gate should ignore fields it does not know.
3. Issue codes and warning codes may be **added** in minor versions, never removed or renamed. A
   gate should have a rule for a code it does not know (for example, send to human review).
4. Same input and settings give the same bytes, on every operating system. `input_sha256` and the
   settings fingerprint identify exactly what was measured.
5. Bad input never gives a partial result. The tool fails with every problem listed (see Errors).

Every listed field is checked by `tests/test_gate_contract.py`, which reads the tables below and
calls the MCP tools the way a gate does.

## Fields: live-run checks (`check_runs`)

Path notation: `a.b` is a field, `[]` means every item of a list, `{}` means every value of an
object. "fact value" is true/false, a number or text.

<!-- contract:check_runs -->
| Field | Type | Meaning |
|---|---|---|
| `concordyn_version` | str | Concordyn version that produced the result |
| `schema_version` | str | Record schema version |
| `input_sha256` | str | Fingerprint of the runs and sources |
| `settings_sha256` | str | Fingerprint of the settings |
| `n_runs` | int | Number of runs checked |
| `n_runs_without_issues` | int | Runs with an empty `issues` list |
| `runs_with_issue{}` | int | For every issue code: number of runs that have it (0 included) |
| `runs[].record_id` | str | Run ID; runs are in `record_id` order, never truncated |
| `runs[].decision` | str or null | Label of the last decide step, else the final answer's label |
| `runs[].decision_confidence` | float or null | Confidence of that decision, if given |
| `runs[].checks_before_acting.measured` | bool | False when no rule covers a decide or write step of the run |
| `runs[].checks_before_acting.steps[].step_id` | str | A decide or write step that a rule covers |
| `runs[].checks_before_acting.steps[].missing[]` | str | Required checks that did not come, without failing, before it |
| `runs[].facts[].fact` | str | Name of an expected fact |
| `runs[].facts[].status` | str | `match`, `mismatch` or `not_stated`, judged at the decision |
| `runs[].facts[].at_decision` | fact value or null | Value in force at the decision |
| `runs[].facts[].changed_after_match` | bool | A right value was later replaced by a wrong one |
| `runs[].quotes[].where` | str | `final` or the step_id |
| `runs[].quotes[].status` | str | `exact`, `offset_mismatch`, `found_no_offsets`, `not_found`, `unverifiable` |
| `runs[].failed_steps[]` | str | IDs of steps with an error |
| `runs[].decided_after_error` | bool | A decide or write step came after a failed step |
| `runs[].issues[]` | str | Issue codes, sorted; empty when nothing was found |
<!-- /contract -->

Issue codes (current set):

<!-- contract:issue_codes -->
`no_decision`, `missing_check`, `fact_mismatch`, `fact_not_stated`, `fact_changed`,
`quote_not_found`, `quote_offset_mismatch`, `quote_unverifiable`, `step_error`, `decided_after_error`
<!-- /contract -->

## Fields: benchmark reports (`run_benchmark`, `evaluate_predictions`, `evaluate_trajectories`)

A rate is an object with `value` (null when there is nothing to divide by), `numerator`,
`denominator` and `ci` (`low`, `high`; null when there is nothing to divide by). Lists of record
IDs in reports are capped at `max_listed_records`; `truncated` says when more exist.

<!-- contract:report -->
| Field | Type | Meaning |
|---|---|---|
| `provenance.concordyn_version` | str | Concordyn version |
| `provenance.schema_version` | str | Record schema version |
| `provenance.data_origin` | str | `synthetic`, `deidentified`, `institution_synthetic`, `hybrid` or `unspecified` |
| `provenance.input_sha256` | str | Fingerprint of the records and sources |
| `provenance.config_sha256` | str | Fingerprint of the settings |
| `coverage.coverage.value` | float or null | Answered ÷ records with a gold label |
| `coverage.coverage.numerator` | int | Answered records with a gold label |
| `coverage.coverage.denominator` | int | Records with a gold label |
| `overall.accuracy.value` | float or null | Accuracy on answered records |
| `overall.accuracy.ci.low` | float | Lower end of its interval |
| `overall.accuracy.ci.high` | float | Upper end of its interval |
| `overall.fnr.value` | float or null | False-negative rate (yes/no tasks) |
| `overall.fnr.numerator` | int | False negatives |
| `overall.fnr.denominator` | int | Gold positives answered |
| `overall.fpr.value` | float or null | False-positive rate (yes/no tasks) |
| `equity.min_denominator` | int | Smallest denominator compared |
| `equity.columns[].column` | str | Subgroup column |
| `equity.columns[].groups[].group` | str | Group value |
| `equity.columns[].groups[].n` | int | Records in the group |
| `equity.columns[].groups[].metrics[].metric` | str | `fnr`, `fpr`, `accuracy` or `verification` |
| `equity.columns[].groups[].metrics[].estimate.value` | float or null | The group's rate |
| `equity.columns[].groups[].metrics[].compared` | bool | False when the denominator is below the minimum |
| `equity.columns[].max_gaps[].metric` | str | Metric of the largest gap |
| `equity.columns[].max_gaps[].high_group` | str | Group with the higher rate |
| `equity.columns[].max_gaps[].low_group` | str | Group with the lower rate |
| `equity.columns[].max_gaps[].difference` | float | High minus low |
| `equity.columns[].max_gaps[].ci.low` | float | Lower end of the difference's interval |
| `equity.columns[].max_gaps[].ci.high` | float | Upper end |
| `equity.columns[].max_gaps[].ci_excludes_zero` | bool | The interval excludes zero (a clear gap) |
| `calibration.available` | bool | Probabilities or confidences were supplied |
| `calibration.ece` | float or null | Expected calibration error |
| `silent_failures.n_silent` | int | Wrong answers given with confidence at or above the threshold |
| `silent_failures.record_ids[]` | str | Their record IDs (capped) |
| `silent_failures.truncated` | bool | More IDs exist than are listed |
| `citations.status_counts{}` | int | Quotes in final answers, by status |
| `citations.problems[].record_id` | str | Record with a quote not found or at the wrong place |
| `citations.problems[].status` | str | `not_found` or `offset_mismatch` |
| `trajectory.scored` | bool | Any step metric was measured |
| `trajectory.verification.measured` | bool | Checks before acting were measured |
| `trajectory.verification.rate.value` | float or null | Covered decide/write steps with every required check first |
| `trajectory.verification.record_ids[]` | str | Records with a missing check (capped) |
| `trajectory.persistence.measured` | bool | Facts were measured |
| `trajectory.persistence.at_decision.value` | float or null | Facts right at the decision |
| `trajectory.persistence.corrupted[]` | str | `record_id:fact` for right values later changed (capped) |
| `trajectory.step_citations.measured` | bool | Step quotes were measured |
| `trajectory.step_silent_failures.measured` | bool | Step confidences were measured |
| `trajectory.errors.n_runs_with_error` | int | Runs with a failed step |
| `trajectory.errors.n_runs_decided_after_error` | int | Runs that decided or wrote after a failed step |
| `warnings[].code` | str | Warning code |
| `warnings[].message` | str | What it means and what to do |
<!-- /contract -->

Warning codes (current set):

<!-- contract:warning_codes -->
`no_gold`, `missing_predictions`, `multiple_comparisons`, `small_subgroups`,
`calibration_not_informative`, `no_confidence`, `no_record_citations`, `no_citations`,
`unverifiable_citations`, `trajectory_not_scored`, `trajectory_unscored_records`,
`decided_after_error`, plus the input warnings `unused_label`, `absent_column`, `unknown_source`
<!-- /contract -->

## Errors

Bad input fails the whole call; nothing is scored. Over MCP the tool returns an error whose text
starts with `<n> input error(s); first: ...` and then `All problems found:` followed by JSON with
`errors[]`, each with `record_index`, `record_id`, `field` (a path such as `trajectory.0.effect`),
`error_type`, `message` and `hint`. In Python the same list is on `ConcordynInputError.result`.
Call `validate_records` (benchmarks) to see every problem without scoring.

## Not in this contract

Everything else in the outputs (Markdown text, the order of warnings, notes, intervals' exact method
names) may change between versions. Thresholds and the allow / refine / human-review decision live
in the gate.
