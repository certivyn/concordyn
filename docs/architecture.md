# Architecture

```
records (JSONL / Python / MCP)        benchmark pack (gold + runs + sources)
            │                                   │
            └──────────────┬────────────────────┘
                           ▼
                 validation (schema v1.0)
                 every problem, with field path and hint
                           ▼
                 resolve rows (labels, p_positive, confidence)
                           ▼
   ┌───────────┬───────────┬─────────────┬───────────────┬────────────┬────────────┬────────────┐
 overall    equity     calibration   silent failures   citations   gold agreement  agent runs
                           ▼
              EvaluationReport (Pydantic model)
              provenance + fingerprints + warnings + limitations
                 │                          │
           JSON (canonical)            Markdown
                 │
     CLI · Python API · MCP server (→ Certivyn Measurement Gate)
```

## Repository layout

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

## Design rules

- **Engine and data are separate.** Nothing in `concordyn/engine` knows about ProtoScreen,
  eligibility or any cohort. Packs are folders of data.
- **Schema first.** Inputs, settings and reports are Pydantic v2 models. The v1.0 contract is
  published in `docs/schemas/v1.0`, and a test guards it.
- **Deterministic.** Standard-library arithmetic, fixed seeds, fixed rounding, fixed field order.
  CI checks byte-identical golden reports on three operating systems.
- **Small core.** Runtime dependencies are Pydantic and PyYAML. The MCP server (FastMCP) is an
  optional extra.
- **Honest output.** Every report carries its limitations, warnings for anything that weakens a
  number, and flags for numbers that are not informative.

## Modules

| Module | Job |
|---|---|
| `schemas/records.py` | `EvalRecord`, `Prediction`, `GoldLabel`, `CitationSpan`, `TrajectoryStep` |
| `schemas/config.py` | `EvalConfig` |
| `schemas/report.py` | `EvaluationReport` and its parts |
| `schemas/checks.py` | `RunCheckInput`, `CheckSettings`, `RunCheckReport` |
| `engine/validation.py` | Per-record and cross-record checks |
| `engine/stats.py` | Wilson, Newcombe, rounding |
| `engine/classification.py` | Overall metrics |
| `engine/equity.py` | Subgroup estimates, comparisons, largest gaps |
| `engine/calibration.py` | ECE, bootstrap interval, Brier, informativeness |
| `engine/silent.py` | Confident wrong answers |
| `engine/citations.py` | Span grounding |
| `engine/agreement.py` | Annotator agreement, unanimous-only metrics |
| `engine/trajectory.py` | Checks before acting, facts kept right, step citations, confident wrong steps, errors |
| `engine/evaluate.py` | Runs everything; builds the report |
| `engine/checks.py` | `check_runs`: live-run checks with no gold label (shares step logic with `trajectory.py`) |
| `packs/` | Pack loader (`PackLoader`, `FilesystemLoader`) and checksums |
| `reporting/markdown.py` | Markdown report |
| `reporting/plots.py` | Figures from a report (optional, matplotlib); the numbers behind them come from plain functions |
| `mcp_server/server.py` | MCP tools |
| `cli.py` | Command line |

## From v1 to v2

`EvalRecord` had a `trajectory` field from schema 1.0, so a v1 record is a run with no steps.
Concordyn 2.0 scores the steps using optional fields added in schema 1.1, and adds the MCP tool
`evaluate_trajectories`. Nothing in the v1 record format or report changed meaning; the
compatibility tests (`tests/test_compat_v1.py`) check this against the reports Concordyn 1.0
produced.

Concordyn 2.0.0a3 adds `check_runs` (Python and MCP) for live runs that have no gold label, and
`docs/gate_contract.md`, the list of fields a gate may rely on, enforced by
`tests/test_gate_contract.py`. The per-step check logic is one function
(`covered_step_checks`) used by both `evaluate` and `check_runs`, so they cannot disagree.
