"""MCP server (skipped if FastMCP is not installed)."""

import asyncio

import pytest

from tests.conftest import ROOT, rec

fastmcp = pytest.importorskip("fastmcp")
PACK = "eligibility-screening-synthetic-v1"



def _call(tool, args):
    from fastmcp import Client

    from concordyn.mcp_server.server import build_server
    from concordyn.packs import FilesystemLoader

    async def go():
        async with Client(build_server(FilesystemLoader([ROOT / "benchmarks"]))) as c:
            return await c.call_tool(tool, args)

    return asyncio.run(go())


def test_mcp_run_benchmark():
    res = _call("run_benchmark", {"pack_id": PACK, "run_id": "planted_faults"})
    assert res.structured_content["silent_failures"]["n_silent"] == 40
    assert res.structured_content["provenance"]["data_origin"] == "synthetic"


def test_mcp_list_and_verify():
    assert _call("list_available_benchmarks", {}).structured_content["result"][0]["pack_id"] == PACK
    assert _call("verify_benchmark", {"pack_id": PACK}).structured_content["ok"] is True


def test_mcp_evaluate_and_validate():
    records = [rec("a", "yes", "yes", p=0.9), rec("b", "no", "yes", p=0.95)]
    rep = _call("evaluate_predictions", {"records": records, "config": {"positive_label": "yes"}})
    assert rep.structured_content["silent_failures"]["n_silent"] == 1
    val = _call("validate_records", {"records": [{"record_id": "a", "gold": {"label": "x"}, "oops": 1}]})
    assert val.structured_content["valid"] is False


def test_mcp_errors_are_readable():
    from fastmcp.exceptions import ToolError

    with pytest.raises(ToolError) as info:
        _call("evaluate_predictions", {"records": [{"record_id": "a"}], "config": {}})
    assert "positive_label" in str(info.value)
    with pytest.raises(ToolError):
        _call("run_benchmark", {"pack_id": "nope", "run_id": "x"})


def test_mcp_schemas_and_markdown():
    schemas = _call("get_schemas", {}).structured_content
    assert "EvalRecord" in schemas and schemas["schema_version"] == "1.1"
    rep = _call("run_benchmark", {"pack_id": PACK, "run_id": "precise"}).structured_content
    md = _call("render_report_markdown", {"report": rep}).data
    assert md.startswith("# Concordyn report")


def test_mcp_evaluate_trajectories():
    from fastmcp.exceptions import ToolError

    from tests.test_trajectory import GOOD, run

    rep = _call("evaluate_trajectories", {"records": [run("a", GOOD, facts={"egfr": 52.3})],
                                          "config": {"positive_label": "yes"}}).structured_content
    assert rep["trajectory"]["verification"]["rate"]["value"] == 1.0
    assert rep["trajectory"]["persistence"]["n_acquired"] == 1
    with pytest.raises(ToolError) as info:
        _call("evaluate_trajectories", {"records": [rec("b", "yes", "yes")], "config": {"positive_label": "yes"}})
    assert "evaluate_predictions" in str(info.value)


def test_every_tool_is_labelled_read_only_and_closed_world():
    """What an MCP client is told before connecting: every tool only reads and computes, gives the same
    answer for the same input, and contacts no outside service."""
    from fastmcp import Client

    from concordyn.mcp_server.server import build_server
    from concordyn.packs import FilesystemLoader

    async def go():
        async with Client(build_server(FilesystemLoader([ROOT / "benchmarks"]))) as c:
            return await c.list_tools()

    tools = asyncio.run(go())
    assert len(tools) == 9
    for tool in tools:
        assert tool.annotations is not None, tool.name
        # The wire form, as the MCP spec spells it (camelCase), whatever the Python field names are.
        wire = tool.annotations.model_dump(mode="json", by_alias=True, exclude_none=True)
        assert wire.get("title"), tool.name
        assert {k: wire.get(k) for k in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")} == {
            "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False,
        }, tool.name
