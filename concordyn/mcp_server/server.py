"""Concordyn as an MCP server, so agents and Certivyn's Measurement Gate can call it.

    concordyn serve            # stdio
    python -m concordyn.mcp_server.server

Needs the optional extra:  pip install "concordyn[mcp]"
"""

from __future__ import annotations

import json
from typing import Any, Optional

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from concordyn import SCHEMA_VERSION, __version__
from concordyn.engine.evaluate import evaluate
from concordyn.engine.validation import ConcordynInputError, ValidationResult
from concordyn.engine.validation import validate_records as _validate
from concordyn.packs import FilesystemLoader, PackError, PackMetadata, VerifyResult, verify_pack
from concordyn.reporting.markdown import to_markdown
from concordyn.schemas.config import EvalConfig
from concordyn.schemas.records import EvalRecord
from concordyn.schemas.report import EvaluationReport

INSTRUCTIONS = (
    "Concordyn scores an agent's answers against gold labels: accuracy, subgroup gaps with "
    "confidence intervals, calibration, silent failures (confident but wrong) and citation grounding, "
    "and, for agent runs, whether required checks came before each decision and whether facts stayed right. "
    "Results measure agreement with the supplied gold labels, not clinical truth. "
    "Call get_schemas first if you are building records; call validate_records before evaluate_predictions."
)


def build_server(loader: Optional[FilesystemLoader] = None) -> FastMCP:
    loader = loader or FilesystemLoader()
    mcp = FastMCP("concordyn", instructions=INSTRUCTIONS, version=__version__)

    def _input_error(exc: ConcordynInputError) -> ToolError:
        detail = json.dumps(exc.result.model_dump(mode="json"), indent=2)
        return ToolError(f"{exc}\n\nAll problems found:\n{detail}")

    @mcp.tool
    def list_available_benchmarks() -> list[PackMetadata]:
        """List the benchmark packs Concordyn can run, with their runs, data origin and limitations."""
        return loader.list_packs()

    @mcp.tool
    def run_benchmark(pack_id: str, run_id: str, config_overrides: Optional[dict[str, Any]] = None) -> EvaluationReport:
        """Score one prediction run of a benchmark pack. config_overrides change the pack's default settings
        (for example {"min_denominator": 20} or {"silent_failure_threshold": 0.9})."""
        try:
            return loader.load(pack_id).evaluate(run_id, config_overrides)
        except PackError as exc:
            raise ToolError(str(exc)) from exc
        except ConcordynInputError as exc:
            raise _input_error(exc) from exc

    @mcp.tool
    def evaluate_predictions(
        records: list[dict[str, Any]],
        config: dict[str, Any],
        sources: Optional[dict[str, str]] = None,
        provenance: Optional[dict[str, Any]] = None,
    ) -> EvaluationReport:
        """Score your own records. Each record: record_id, final_output {label, p_positive?, confidence?},
        gold {label, annotations?}, subgroup_fields {column: value}, citation_spans [{text, start?, end?, source_id?}].
        config needs positive_label for binary tasks. sources maps source_id to the full source text.
        provenance may set data_origin ('synthetic', 'deidentified', 'institution_synthetic', 'hybrid')."""
        try:
            return evaluate(records, config, sources=sources, provenance=provenance)
        except ConcordynInputError as exc:
            raise _input_error(exc) from exc

    @mcp.tool
    def evaluate_trajectories(
        records: list[dict[str, Any]],
        config: dict[str, Any],
        sources: Optional[dict[str, str]] = None,
        provenance: Optional[dict[str, Any]] = None,
    ) -> EvaluationReport:
        """Score agent runs step by step (schema 1.1). Like evaluate_predictions, but every record must
        include `trajectory` steps. Step fields: step_id, action_type, tool_name, effect (read/none/decide/write),
        label, facts, confidence, citation_spans, error. Gold may add required_before (checks that must come
        before a decide or write step) and facts (correct values). Results are in report.trajectory."""
        no_steps = [str(r.get("record_id")) for r in records if not r.get("trajectory")]
        if no_steps:
            raise ToolError(
                f"{len(no_steps)} records have no trajectory steps (first: {no_steps[:5]}). "
                "Use evaluate_predictions for final answers only."
            )
        try:
            return evaluate(records, config, sources=sources, provenance=provenance)
        except ConcordynInputError as exc:
            raise _input_error(exc) from exc

    @mcp.tool
    def validate_records(
        records: list[dict[str, Any]],
        config: Optional[dict[str, Any]] = None,
        sources: Optional[dict[str, str]] = None,
    ) -> ValidationResult:
        """Check records against the schema without scoring them. Returns every problem with a field path and a hint."""
        return _validate(records, config, sources)

    @mcp.tool
    def verify_benchmark(pack_id: str) -> VerifyResult:
        """Check a pack's files against its published checksums."""
        try:
            return verify_pack(loader.load(pack_id).path)
        except (PackError, FileNotFoundError) as exc:
            raise ToolError(str(exc)) from exc

    @mcp.tool
    def render_report_markdown(report: dict[str, Any]) -> str:
        """Turn a report returned by run_benchmark or evaluate_predictions into readable Markdown."""
        return to_markdown(EvaluationReport.model_validate(report))

    @mcp.tool
    def get_schemas() -> dict[str, Any]:
        """JSON Schemas for one input record and for the evaluation settings."""
        return {
            "schema_version": SCHEMA_VERSION,
            "EvalRecord": EvalRecord.model_json_schema(),
            "EvalConfig": EvalConfig.model_json_schema(),
        }

    return mcp


def main() -> None:
    build_server().run()


if __name__ == "__main__":
    main()
