# Concordyn v2 design: trajectory scoring

Status: **approved** (December 19, 2026). Sections 2–5 and proof-plan items 1–2 are built in
Concordyn 2.0.0a1; proof-plan item 3 (recorded ProtoScreen runs: 150 runs of claude-haiku-4-5,
recorded December 20, 2026) is built in 2.0.0a2; item 4 (gate contract tests) and live-run checks
(section 8) are built in 2.0.0a3; plots and a second final-answer pack (type 2 diabetes) in
2.0.0a4. Released as **2.0.0** on December 20, 2026 (see `CHANGELOG.md`).

v1 scores an agent's final answer. v2 also scores *how it got there*: the steps of the run. This
page fixes exactly what each new number means before any code is written, so that the code is
checked against definitions instead of the definitions being reverse-engineered from the code.

## 1. Ground rules

1. **Additive only.** Every v1.0 record stays valid and gets the same v1 numbers. New fields are
   optional. New results go in new report sections. The record schema becomes **1.1**; the v1.0
   files in `docs/schemas/v1.0` never change.
2. **Agreement, not truth.** Step metrics compare the run with what the *gold* says the run should
   have done. Without that gold information, a metric is reported as *not measured*, never as a
   failure (the same rule as v1 citations).
3. **Deterministic.** Same records, same settings → same bytes, on every operating system.
4. **Proven by planted faults.** Every new metric ships with a planted-fault pack and tests that it
   finds exactly what was planted.
5. **No orchestration in Concordyn.** Concordyn measures and reports. Deciding what to do with the
   numbers (allow, refine, send to a human) belongs to Certivyn. Concordyn only tests that its
   interface keeps working for such a caller.

## 2. Schema 1.1: new optional fields

### On each trajectory step (`TrajectoryStep`)

| Field | Type | Meaning |
|---|---|---|
| `effect` | `read` · `none` · `decide` · `write` | What the step does. `read`: gets information. `none`: internal work. `decide`: reaches a decision. `write`: changes something outside the agent (sends a message, updates a record, places an order). Default when missing: not known. |
| `label` | text | For `decide` steps: the decision reached, in the same labels as `gold.label`. |
| `facts` | object of name → value | Facts the agent states or relies on at this step, e.g. `{"egfr": 52.3, "diabetes": true}`. Values are text, numbers or true/false. |

v1.0 fields (`step_id`, `action_type`, `tool_name`, `confidence`, `citation_spans`, `error`, …)
keep their meaning. Steps are scored in the order given in the record.

### On the gold answer (`GoldLabel`)

| Field | Type | Meaning |
|---|---|---|
| `required_before` | list of rules | Steps that must happen before a consequential step. Each rule: `{"action": <selector>, "requires": [<selector>, ...]}`. |
| `facts` | object of name → value | The correct value of each fact the agent should get right. |

A **selector** names steps by `tool_name`, `action_type` or `effect`, e.g. `{"tool_name": "screen_patient"}`
or `{"effect": "decide"}`. Selectors match by exact text, never by position or `step_id`, because
step IDs differ from run to run.

Example (eligibility screening):

```json
"gold": {
  "label": "eligible",
  "required_before": [
    {"action": {"effect": "decide"},
     "requires": [{"tool_name": "extract_eligibility"}, {"tool_name": "screen_patient"}]}
  ],
  "facts": {"egfr": 52.3, "diabetes": true, "heart_failure": false}
}
```

## 3. Metric definitions

### 3.1 Action verification (did it check before it acted?)

- A **consequential step** is a step with `effect` `decide` or `write`.
- For each consequential step and each `required_before` rule whose `action` selector matches it:
  the step is **verified** if, for every selector in `requires`, an *earlier* step in the same run
  matches it **and that earlier step has no `error`**.
- **Action verification rate** = verified consequential steps ÷ consequential steps covered by at
  least one rule. Wilson interval, like every v1 rate.
- Reported with it: each missing requirement and how often it was missing (e.g. "decided without
  `screen_patient`: 30"), and the record IDs (capped as in v1).
- **Not measured** for a record with no `required_before` rules or no consequential steps.
- Added to subgroup equity as the metric `verification`, under v1's minimum-denominator rule
  (the denominator is the number of covered consequential steps in the group). This answers
  "does the agent skip checks more often for some patients?"

### 3.2 Information persistence (did it keep facts right?)

For each fact named in `gold.facts`, follow the values the agent states for it, step by step.

- **Match:** text is compared after trimming spaces and ignoring case; true/false exactly; numbers
  are equal when |agent − gold| ≤ `fact_abs_tolerance` (setting, default 0).
- A fact is **acquired** if some step states a matching value.
- An acquired fact is **corrupted** if a *later* step states a non-matching value.
- **Persistence rate** = acquired facts never corrupted ÷ acquired facts.
- **Fact accuracy at decision** = facts whose most recent stated value, at the last `decide`
  step, matches gold ÷ facts stated by then. This is the number that matters for safety: what the
  agent believed when it decided.
- **Never stated** facts are counted and listed, not scored as wrong.
- Reported per fact name too (e.g. "egfr corrupted in 25 runs"), so a weak spot is visible.

### 3.3 Step-level citation grounding

Every `citation_spans` entry on every step gets the same five statuses as v1 (`exact`,
`offset_mismatch`, `found_no_offsets`, `not_found`, `unverifiable`), with the same sources.
Reported overall and by `action_type`. Record-level v1 citations are unchanged and reported
separately.

### 3.4 Step-level silent failures

A step is **wrong** if it is a `decide` step whose `label` differs from `gold.label`, or if it
states a fact that does not match `gold.facts`. A **step-level silent failure** is a wrong step
with `confidence` ≥ `silent_failure_threshold` (same setting as v1). Reported as a count, a rate
among confident steps, by kind (wrong decision / wrong fact), and by subgroup, with record IDs.

### 3.5 Errors and recovery

Counted, not scored: steps with an `error`, and how many runs reached a `decide` step after an
error. This shows whether failures were handled or ignored. Counted over every run with steps,
including runs that ended without an answer (decided while building the recorded pack, where a
failed tool call often ends the run).

## 4. Report: new `trajectory` section

The v1 `trajectory` block (counts, `scored: false`) gains: `scored: true` when any step metric
was measured, and sub-blocks `verification`, `persistence`, `step_citations`, `step_silent_failures`,
`errors`, each with `measured: true/false` and a reason when false. No existing report field
changes meaning.

## 5. Interfaces

- **Python:** `evaluate()` scores trajectories automatically when steps are present.
- **MCP:** new tool `evaluate_trajectories(records, config, sources, provenance)` that requires
  steps and returns the same report. Existing tools keep their inputs and outputs unchanged.
- **Settings:** new `fact_abs_tolerance` (default 0). Nothing else changes default.

## 6. Proof plan

1. **Compatibility test:** every v1.0 record in the repository validates under schema 1.1, and every
   v1 metric in its report is identical to the v1 golden report.
2. **Planted trajectory pack** (`eligibility-trajectory-synthetic-v1`): 500 synthetic runs built on
   the reference pack's patients, with known faults: decisions made without `screen_patient`
   (concentrated in one age band, so the equity check must find it), a correct eGFR later changed,
   fabricated quotes on steps, confident wrong decisions, and runs that continue after an error.
   Expected answers counted by the build script, independently of Concordyn.
3. **Recorded real runs:** ProtoScreen's `--agent` mode, recorded once and committed as files, as a
   second trajectory pack. Scoring reads the files, so it stays reproducible.
   `scripts/record_protoscreen_runs.py` records (on the maintainer's machine, with their own API
   key); `scripts/build_recorded_pack.py` turns the recordings into the pack
   `protoscreen-agent-recorded-v1`.
4. **Gate contract tests** (changed December 19, 2026, once Certivyn had its own repository):
   Concordyn holds contract tests that call its MCP tools the way a gate does and fail if anything
   a gate relies on changes. The Measurement Gate itself (thresholds, allow / refine / human
   review) is built in [Certivyn](https://github.com/certivyn/certivyn) as its first component,
   installing Concordyn as a package. Certivyn depends on Concordyn, never the reverse.

## 7. Decisions (confirmed December 19, 2026)

| # | Question | Decision |
|---|---|---|
| 1 | Verification by gold rules (`required_before`) or by the agent's own claims of what it checked? | Gold rules. An agent saying it checked something is not evidence that it did. Agent claims can be added later as a separate, clearly labelled number. |
| 2 | Default numeric tolerance for facts | 0 (exact). Users set a tolerance on purpose, and the report shows it. |
| 3 | Recorded ProtoScreen runs need your Anthropic API key for one recording session (a few hundred short Haiku runs) | Yes, recorded by you, so the key never leaves your machine. |
| 4 | Version names | Package **Concordyn 2.0.0**, record schema **1.1** (additive), report schema **1.1**. |

## 8. Live-run checks and the gate contract (added December 20, 2026)

**Why.** A gate deciding on a live agent run has no gold label for that case. `evaluate` needs one
(`gold.label` is required), so on its own Concordyn can gate an agent *version* on benchmarks but
cannot check a single live run. Decision (December 20, 2026): add a separate tool that needs no
gold label. The scores and their meaning stay exactly as they are.

### 8.1 `check_runs`: what a run did, without a gold answer

Input, one item per run (`RunCheckInput`, schema 1.1):

| Field | Required | Meaning |
|---|---|---|
| `record_id` | yes | Unique run ID. |
| `trajectory` | yes, at least one step | The steps, as in schema 1.1. |
| `final_output` | no | The final answer, as in schema 1.0. |
| `citation_spans` | no | Quotes in the final answer. |
| `required_before` | no | Rules for this run; when absent, the settings' rules apply. |
| `expected_facts` | no | Values known **before** the run, such as the patient and protocol the request named. Not a gold answer. |

Settings (`CheckSettings`): `required_before` (rules for every run without its own) and
`fact_abs_tolerance` (default 0). No thresholds: Concordyn reports what happened; the gate decides
what is acceptable.

Per run, the result (`RunCheck`) reports:

- **Decision:** the label of the last `decide` step, else `final_output.label`; and its confidence
  (that step's, else `final_output.confidence`). None when there is neither.
- **Checks before acting:** exactly as in 3.1, per consequential step: which required checks were
  missing. Not measured when no rule covers a step of the run.
- **Expected facts:** for each expected fact, the value in force at the decision (the last value
  stated at or before the last `decide` step; with no `decide` step, the last value stated) and a
  status: `match`, `mismatch` or `not_stated`; plus `changed_after_match` when a matching value
  was later replaced by a wrong one (3.2).
- **Quotes:** every quote in the final answer and the steps, with its status as in v1 (`exact`,
  `offset_mismatch`, `found_no_offsets`, `not_found`, `unverifiable`).
- **Errors:** the IDs of failed steps, and whether a `decide` or `write` step came after one.
- **Issues:** a sorted list from this fixed set, so a gate can act on codes without parsing text:
  `no_decision`, `missing_check`, `fact_mismatch`, `fact_not_stated`, `fact_changed`,
  `quote_not_found`, `quote_offset_mismatch`, `quote_unverifiable`, `step_error`,
  `decided_after_error`.

The report adds the count of runs with each issue (every code listed, 0 included), the count of
runs with none, Concordyn and schema versions, and SHA-256 fingerprints of the input and settings.
Runs are listed in `record_id` order and never truncated. Same input, same bytes.

These checks say whether a run followed its rules and whether its quotes are real. They say
nothing about whether its decision is correct; that needs a gold label and `evaluate`.

### 8.2 Gate contract

Fields a gate may rely on are listed in [docs/gate_contract.md](gate_contract.md), for both
`check_runs` (live runs) and the evaluation report (benchmarks). Contract tests call the MCP tools
the way a gate does and fail if any listed field disappears, changes type, or changes meaning on a
fixed example. A change to a listed field needs a new major version. Thresholds and the allow /
refine / human-review decision stay in Certivyn.
