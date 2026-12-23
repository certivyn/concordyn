# Changelog

## Unreleased

- A public demo in `demo/` (Streamlit): score any reference pack, see each planted fault next to
  what Concordyn found, check single agent runs the way a gate would, and replay the 150 recorded
  real-model runs. It calls no model, needs no API key, takes no uploads and saves nothing. It
  installs Concordyn from PyPI, so it shows the released package. Not part of the package itself.
- Every MCP tool now carries MCP tool annotations: read-only, not destructive, idempotent (same input,
  same answer) and closed-world (contacts no outside service), plus a short title. MCP clients can show
  users that connecting Concordyn changes nothing. A test reads them back over MCP.
- CI job "demo app runs every page": every page, pack, run and filter, with network connections
  blocked.
- The Markdown report says why a small group has no comparison: "too few to compare: 6, needs 30" instead of "not
  compared", which was easy to misread as "no problem found" (reported by a user). JSON reports are unchanged.
- CI: the macOS tests run every Monday and by hand (before a release) instead of on every push, because GitHub's
  macOS runners are often slow to start. Linux and Windows still run on every push.

## 2.0.2 (December 20, 2026)

Housekeeping. No change to any metric, report field or pack record (two pack READMEs get the new
ProtoScreen link, so their checksums change).

- Concordyn, ProtoScreen and Certivyn moved to the [certivyn](https://github.com/certivyn) GitHub
  organization. Every link now uses the new addresses (the old ones redirect).
- PyPI badge in the README.
- CI and publishing use the Node.js 24 versions of GitHub's actions (checkout v7, setup-python v7,
  upload-artifact v7, download-artifact v8), which clears the Node.js 20 deprecation warning.

## 2.0.1 (December 20, 2026)

First release on PyPI: `pip install concordyn`. No change to any metric or report field.

- The four reference packs now ship inside the package (`concordyn_benchmarks`, about 0.3 MB
  compressed), so `concordyn list` and `concordyn run` work straight after `pip install`, offline.
  Before this, an installed copy outside a source checkout found no packs.
- The README's links and figure use full GitHub addresses, so they also work on the PyPI page.
- CI builds the package, installs it in a clean environment outside the repository, and checks
  that every pack verifies and every report matches its golden report byte for byte
  (`scripts/check_wheel.py`).
- Publishing workflow (`.github/workflows/publish.yml`): run by hand for a TestPyPI rehearsal;
  publishing a GitHub Release uploads to PyPI. It uses PyPI Trusted Publishing, so no password
  or API token is stored anywhere.

## 2.0.0 (December 20, 2026)

Concordyn now scores the steps of agent runs as well as final answers, and can check a single live
run that has no gold label. **Nothing in 1.0 changed meaning:** every v1.0 record validates under
schema 1.1 and gets exactly the same numbers and input fingerprint as in Concordyn 1.0 (checked
against the 1.0 reports in `tests/fixtures/v1.0`).

### Added

- **Agent-run (trajectory) scoring**, record schema 1.1 (optional fields only): steps can say what
  they do (`effect`), what they decided (`label`) and which facts they relied on (`facts`); gold
  can say which checks must come first (`required_before`) and which facts are right (`facts`).
  New report sections:
  - checks before acting (also compared across subgroups as `verification`)
  - facts kept right, and right at the moment of decision
  - quotes on steps
  - confident wrong steps
  - failed steps, and decisions made after one
  New setting: `fact_abs_tolerance` (default 0). Definitions: `docs/v2_design.md`, `docs/metrics.md`.
- **`check_runs`** (Python and MCP): checks live runs with no gold label (missing checks, values
  the request named, quote status, failed steps) and gives each run sorted issue codes. Applies no
  thresholds. It shares its step logic with scoring, so the two cannot disagree.
- **Gate contract** (`docs/gate_contract.md`): the fields a gate may rely on, with promises about
  them. Enforced by `tests/test_gate_contract.py`, which reads the document and calls the MCP tools
  the way a gate does.
- **Figures:** `--plots DIR` on `run` and `evaluate`, `concordyn plot report.json --out DIR`, and
  `concordyn.reporting.plots`. They show subgroup rates with intervals and a calibration diagram,
  drawing only what the report says. Optional extra: `concordyn[plots]`.
- **MCP tools:** `evaluate_trajectories`, `check_runs`. `get_schemas` also returns the live-run
  schemas.
- **Packs:**
  - `eligibility-screening-t2d-synthetic-v1`: type 2 diabetes protocol; precise, template and
    planted-fault runs. Its template run misses every eligible patient with obesity.
  - `eligibility-trajectory-synthetic-v1`: 500 generated five-step agent runs, clean and with
    planted step faults.
  - `protoscreen-agent-recorded-v1`: 150 runs of ProtoScreen's agent driven by claude-haiku-4-5,
    recorded once and committed, so the report rebuilds without an API key.
- **Scripts:** `record_protoscreen_runs.py` and `build_recorded_pack.py` (recording real runs, on the
  maintainer's machine), `build_trajectory_pack.py`, `build_t2d_pack.py`.
- **Docs:** `results.md` (full results), `gate_contract.md`, `development_notes.md`, schema 1.1
  files including the live-run schemas.

### Changed

- Record schema 1.0 → 1.1 (additive). The 1.0 schema files stay published and frozen.
- Warnings: `no_record_citations` when only steps carry quotes; `trajectory_not_scored`,
  `trajectory_unscored_records` and `decided_after_error` for agent runs.
- README shortened; full results moved to `docs/results.md`.

### Limits that remain

- Facts are checked in what an agent passes to its tools, not in its free text (the recorded pack
  has one such wrong sentence that no metric catches).
- The recorded pack is one model, recorded once, on synthetic patients and one task.
- See `docs/limitations.md`.

## 1.0.0 (December 19, 2026)

First release.

- Scores final answers against gold labels: coverage, overall agreement, subgroup equity (Wilson
  intervals for rates, Newcombe for differences, a minimum count on each metric's own
  denominator, intersections), calibration (ECE with bootstrap interval, Brier, reliability
  table, informativeness flag), silent failures, citation grounding and gold-label agreement
  (Fleiss' kappa, unanimous-only scores).
- Deterministic plain-Python statistics; byte-identical reports on Windows, macOS and Linux.
- Record schema 1.0, published and frozen by a test.
- Pack `eligibility-screening-synthetic-v1` (CKD protocol) with precise, template and planted-fault
  runs; every planted fault found exactly.
- CLI, Python API, and an MCP server (`concordyn[mcp]`).
