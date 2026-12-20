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
   ┌───────────┬───────────┬─────────────┬───────────────┬────────────┬────────────┐
 overall    equity     calibration   silent failures   citations   gold agreement
                           ▼
              EvaluationReport (Pydantic model)
              provenance + fingerprints + warnings + limitations
                 │                          │
           JSON (canonical)            Markdown
                 │
     CLI · Python API · MCP server (→ Certivyn Measurement Gate)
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
| `engine/validation.py` | Per-record and cross-record checks |
| `engine/stats.py` | Wilson, Newcombe, rounding |
| `engine/classification.py` | Overall metrics |
| `engine/equity.py` | Subgroup estimates, comparisons, largest gaps |
| `engine/calibration.py` | ECE, bootstrap interval, Brier, informativeness |
| `engine/silent.py` | Confident wrong answers |
| `engine/citations.py` | Span grounding |
| `engine/agreement.py` | Annotator agreement, unanimous-only metrics |
| `engine/evaluate.py` | Runs everything; builds the report |
| `packs/` | Pack loader (`PackLoader`, `FilesystemLoader`) and checksums |
| `reporting/markdown.py` | Markdown report |
| `mcp_server/server.py` | MCP tools |
| `cli.py` | Command line |

## Path to v2

`EvalRecord` already has a `trajectory` field, so a v1 record is a trajectory with no steps.
v2 adds metrics over steps (verification before action, persistence of facts across steps,
step-level citation grounding), and MCP tools that take whole trajectories, without changing the
v1 record format.
