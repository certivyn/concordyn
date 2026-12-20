# Record schema (v1.1)

Machine-readable versions: [schemas/v1.1](schemas/v1.1) (current) and [schemas/v1.0](schemas/v1.0)
(Concordyn 1.0). Each published version is frozen: a test fails if the code drifts from it. Schema
1.1 only **adds** optional fields, and a test checks that every v1.0 record still validates and
gets exactly the same v1 numbers and input fingerprint.

## One record

| Field | Required | Type | Meaning |
|---|---|---|---|
| `record_id` | yes | text | Unique ID for the case. |
| `final_output` | for scoring | object | The agent's answer (below). Missing = the agent did not answer; counts against coverage. |
| `gold` | for scoring | object | The reference answer (below). Missing = not scored, with a warning. |
| `subgroup_fields` | no | object | Column → value, e.g. `{"sex": "Female", "site": null}`. `null` or `""` means missing. Numbers are turned into text. |
| `citation_spans` | no | list | Quotes the agent gave as evidence (below). |
| `input` | no | object or text | What the agent was given. Stored for provenance; not scored. |
| `trajectory` | no | list | Agent steps (below). Stored in v1, scored from v2. |

Unknown fields are rejected, so typos (`final_ouput`) are caught instead of silently ignored.

### `final_output`

| Field | Required | Meaning |
|---|---|---|
| `label` | yes | The agent's answer, e.g. `eligible`. Compared as exact text. |
| `p_positive` | no | Yes/no tasks: probability (0–1) that the positive label is right. |
| `confidence` | no | Confidence (0–1) in the label the agent chose. |

For yes/no tasks, give either one and Concordyn derives the other: if the agent said the positive
label, confidence = `p_positive`; otherwise confidence = 1 − `p_positive`.

### `gold`

| Field | Required | Meaning |
|---|---|---|
| `label` | yes | The reference answer. |
| `annotations` | no | Labels from individual annotators, e.g. `["yes", "yes", "no"]`. Turns on the gold-agreement section. |

### `citation_spans` items

| Field | Required | Meaning |
|---|---|---|
| `text` | yes | The quoted text, exactly as the agent gave it. |
| `start`, `end` | no (both or neither) | Character positions in the source; `end` is exclusive, like Python slicing. |
| `source_id` | no | Which source document. If omitted and exactly one source is supplied, that one is used. |

Sources are supplied separately (`--source id=path` on the command line, or `sources={...}` in
Python). Text is read as UTF-8, and Windows line endings are turned into `\n` first, so positions
match on every operating system.

### `trajectory` items (scored from Concordyn 2.0)

`step_id` (required), `action_type` (required: `tool_call`, `llm_call`, `memory_read`,
`memory_write`, `decision`, `interrupt`, `human_feedback`), and optional `timestamp`,
`agent_or_node`, `tool_name`, `node_name`, `arguments`, `observation`, `confidence`,
`citation_spans`, `state_snapshot`, `error`.

Added in schema 1.1, all optional:

| Field | Meaning |
|---|---|
| `effect` | `read` (gets information), `none` (internal work), `decide` (reaches a decision), `write` (changes something outside the agent). |
| `label` | For `decide` steps: the decision reached, in the same labels as `gold.label`. |
| `facts` | Facts the agent states or relies on at this step: name → text, number or true/false. |

Steps are scored in the order given.

### `gold` additions for agent runs (schema 1.1)

| Field | Meaning |
|---|---|
| `required_before` | List of rules `{"action": <selector>, "requires": [<selector>, ...]}`: steps matching every `requires` selector must come before a `decide` or `write` step matching `action`. |
| `facts` | The correct value of each fact: name → text, number or true/false. |

A **selector** names steps by any of `tool_name`, `action_type`, `effect`, e.g.
`{"tool_name": "screen_patient"}` or `{"effect": "decide"}`. All given parts must match. Selectors
never use `step_id`, because step IDs differ from run to run.

## Live runs to check (`check_runs`)

A live run has no gold label. One item per run (JSON Schema:
`docs/schemas/v1.1/run_check_input.schema.json`):

| Field | Required | Meaning |
|---|---|---|
| `record_id` | yes | Unique run ID. |
| `trajectory` | yes | At least one step, as above. |
| `final_output` | no | The final answer, as above. |
| `citation_spans` | no | Quotes in the final answer. |
| `required_before` | no | Rules for this run, as in `gold.required_before`. When absent, the settings' rules apply. |
| `expected_facts` | no | Values known before the run (for example the patient and protocol the request named). Not a gold answer. |

Settings (`check_settings.schema.json`): `required_before` (rules for every run without its own)
and `fact_abs_tolerance` (default 0).

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `task_type` | `binary` | `binary` (yes/no) or `multiclass`. |
| `positive_label` | none | Required for `binary`: the label that means "yes". |
| `subgroup_columns` | all found | Which subgroup columns to analyse. |
| `intersections` | none | Combined columns, e.g. `[[sex, race_ethnicity]]`. |
| `equity_metrics` | `fnr, fpr, accuracy` (+ `verification` when runs carry rules) | Also `recall`, `precision`. Multiclass: `accuracy`, `verification`. |
| `min_denominator` | 30 | Minimum count of each metric's own denominator before a group is compared. |
| `ci_level` | 0.95 | Interval level. |
| `calibration_bins` | 10 | Equal-width bins for ECE. |
| `calibration_bootstrap` | 1000 | Resamples for the ECE interval (0 = off). |
| `bootstrap_seed` | 20261219 | Fixed, so reports are reproducible. |
| `silent_failure_threshold` | 0.8 | A wrong answer (or step) at or above this confidence is a silent failure. |
| `fact_abs_tolerance` | 0 | Schema 1.1: a number stated by the agent matches a gold fact when within this distance. |
| `max_listed_records` | 50 | Cap on record IDs listed in a report. |
| `decimals` | 6 | Rounding of every reported number. |

## Validation

`concordyn validate` (or the `validate_records` MCP tool) lists every problem at once, each with
the record number, the field path, the error type and a hint. It also checks across records:
duplicate IDs, a yes/no task with more than two labels, a missing `positive_label`, subgroup
columns that never appear, and citations pointing to sources that weren't supplied.
