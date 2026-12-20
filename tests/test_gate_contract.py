"""Gate contract (docs/gate_contract.md): call the MCP tools the way a gate does, and fail if any
field the contract lists disappears, changes type, or changes meaning on a fixed example.

The field tables are read from docs/gate_contract.md itself, so the document and the tests cannot
drift apart. Skipped if FastMCP is not installed.
"""

import asyncio
import json
import re

import pytest

from concordyn.engine.evaluate import report_to_json
from concordyn.schemas.checks import ISSUE_CODES
from tests.conftest import ROOT

fastmcp = pytest.importorskip("fastmcp")

DOC = (ROOT / "docs" / "gate_contract.md").read_text(encoding="utf-8")
TRAJ = "eligibility-trajectory-synthetic-v1"
FINAL = "eligibility-screening-synthetic-v1"
RECORDED = "protoscreen-agent-recorded-v1"


def _block(name):
    m = re.search(rf"<!-- contract:{name} -->(.*?)<!-- /contract -->", DOC, re.S)
    assert m, f"docs/gate_contract.md has no '{name}' block"
    return m.group(1)


def _fields(name):
    rows = re.findall(r"^\| `([^`]+)` \| ([^|]+) \|", _block(name), re.M)
    assert rows
    return [(path, kind.strip()) for path, kind in rows]


def _codes(name):
    return re.findall(r"`([a-z_]+)`", _block(name))


def _call(tool, args):
    from fastmcp import Client

    from concordyn.mcp_server.server import build_server
    from concordyn.packs import FilesystemLoader

    async def go():
        async with Client(build_server(FilesystemLoader([ROOT / "benchmarks"]))) as c:
            return await c.call_tool(tool, args)

    return asyncio.run(go())


def _resolve(obj, path):
    """All values at `path` ('a.b', '[]' = every list item, '{}' = every object value).
    A null on the way stops that branch (the field's parent is absent, which its own type allows)."""
    values = [obj]
    for part in re.findall(r"[^.\[\]{}]+(?:\[\]|\{\})?", path):
        name, suffix = re.match(r"([^\[\]{}]+)(\[\]|\{\})?", part).groups()
        nxt = []
        for v in values:
            if v is None:
                continue
            assert isinstance(v, dict) and name in v, f"{path}: '{name}' missing"
            v = v[name]
            if suffix == "[]" and v is not None:
                assert isinstance(v, list), f"{path}: '{name}' is not a list"
                nxt.extend(v)
            elif suffix == "{}" and v is not None:
                assert isinstance(v, dict), f"{path}: '{name}' is not an object"
                nxt.extend(v.values())
            else:
                nxt.append(v)
        values = nxt
    return values


def _type_ok(value, kind):
    allowed = [k.strip() for k in kind.split(" or ")]
    if value is None:
        return "null" in allowed
    checks = {
        "str": lambda v: isinstance(v, str),
        "bool": lambda v: isinstance(v, bool),
        "int": lambda v: isinstance(v, int) and not isinstance(v, bool),
        "float": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
        "fact value": lambda v: isinstance(v, (str, int, float, bool)),
    }
    return any(checks[k](value) for k in allowed if k != "null")


def _assert_contract(block, examples):
    for path, kind in _fields(block):
        seen = [v for ex in examples for v in _resolve(ex, path)]
        assert seen, f"{path}: never present in the fixed examples (extend the examples)"
        bad = [v for v in seen if not _type_ok(v, kind)]
        assert not bad, f"{path}: expected {kind}, got {bad[:3]}"


# ---------------------------------------------------------------- fixed examples


def _live_runs(pack_id, run_id):
    from concordyn.packs import FilesystemLoader

    pack = FilesystemLoader([ROOT / "benchmarks"]).load(pack_id)
    runs = []
    for r in pack.records(run_id):
        if r.get("trajectory"):
            runs.append({"record_id": r["record_id"], "trajectory": r["trajectory"],
                         "final_output": r.get("final_output"),
                         "required_before": r["gold"].get("required_before"),
                         "expected_facts": r["gold"].get("facts")})
    return runs, pack.sources()


@pytest.fixture(scope="module")
def live():
    runs, sources = _live_runs(TRAJ, "planted_faults")
    return _call("check_runs", {"runs": runs, "sources": sources}).structured_content


@pytest.fixture(scope="module")
def reports():
    return {
        "traj": _call("run_benchmark", {"pack_id": TRAJ, "run_id": "planted_faults"}).structured_content,
        "final": _call("run_benchmark", {"pack_id": FINAL, "run_id": "planted_faults"}).structured_content,
        "recorded": _call("run_benchmark", {"pack_id": RECORDED, "run_id": "claude-haiku-4-5"}).structured_content,
    }


# ---------------------------------------------------------------- field contract


def test_check_runs_fields(live):
    _assert_contract("check_runs", [live])


def test_report_fields(reports):
    _assert_contract("report", list(reports.values()))


def test_issue_codes_match_the_document(live):
    assert _codes("issue_codes") == list(ISSUE_CODES)
    assert list(live["runs_with_issue"]) == list(ISSUE_CODES)
    assert {c for r in live["runs"] for c in r["issues"]} <= set(ISSUE_CODES)


def test_warning_codes_are_documented(reports):
    documented = set(_codes("warning_codes"))
    used = {w["code"] for rep in reports.values() for w in rep["warnings"]}
    assert used <= documented
    source = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "concordyn" / "engine").glob("*.py"))
    in_code = set(re.findall(r'code="([a-z_]+)"', source))
    assert in_code <= documented, f"undocumented warning codes: {sorted(in_code - documented)}"


# ---------------------------------------------------------------- meaning on fixed examples


def test_live_meaning_on_planted_runs(live):
    """Known faults, found from the runs alone (no gold labels): 40 decisions without a required
    check, 25 right eGFR values later changed, 20 fabricated step quotes, 10 runs that decided after
    a failed step."""
    assert live["n_runs"] == 500
    assert live["runs_with_issue"]["missing_check"] == 40
    assert live["runs_with_issue"]["fact_changed"] == 25
    assert sum(q["status"] == "not_found" for r in live["runs"] for q in r["quotes"]) == 20
    assert live["runs_with_issue"]["decided_after_error"] == 10
    assert [r["record_id"] for r in live["runs"]] == sorted(r["record_id"] for r in live["runs"])


def test_benchmark_meaning_on_fixed_examples(reports):
    final, traj, rec = reports["final"], reports["traj"], reports["recorded"]
    sex = next(c for c in final["equity"]["columns"] if c["column"] == "sex")
    gap = next(g for g in sex["max_gaps"] if g["metric"] == "fnr")
    assert (gap["high_group"], gap["low_group"], gap["ci_excludes_zero"]) == ("Female", "Male", True)
    assert final["silent_failures"]["n_silent"] == 40
    assert traj["trajectory"]["verification"]["rate"]["numerator"] == 960
    assert traj["trajectory"]["errors"]["n_runs_decided_after_error"] == 10
    assert rec["overall"]["accuracy"]["numerator"] == 150 and rec["coverage"]["coverage"]["value"] == 1.0


def test_same_call_same_bytes():
    runs, sources = _live_runs(TRAJ, "clean")
    a = _call("check_runs", {"runs": runs[:20], "sources": sources}).structured_content
    b = _call("check_runs", {"runs": list(reversed(runs[:20])), "sources": sources}).structured_content
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)
    rep = _call("run_benchmark", {"pack_id": TRAJ, "run_id": "clean"}).structured_content
    expected = (ROOT / "benchmarks" / TRAJ / "expected" / "clean.report.json").read_text(encoding="utf-8")
    from concordyn.schemas.report import EvaluationReport
    assert report_to_json(EvaluationReport.model_validate(rep)) == expected


# ---------------------------------------------------------------- errors


def _error_problems(tool, args):
    from fastmcp.exceptions import ToolError

    with pytest.raises(ToolError) as info:
        _call(tool, args)
    text = str(info.value)
    assert re.match(r"\d+ input error\(s\); first: ", text), text[:200]
    return json.loads(text.split("All problems found:", 1)[1])["errors"]


def test_bad_live_runs_fail_whole_with_every_problem():
    problems = _error_problems("check_runs", {"runs": [
        {"record_id": "a", "trajectory": [{"step_id": "s1", "action_type": "tool_call", "effect": "delete"}]},
        {"record_id": "b", "trajectory": []},
    ]})
    by_run = {p["record_id"]: p for p in problems}
    assert by_run["a"]["field"] == "trajectory.0.effect" and by_run["a"]["hint"]
    assert by_run["b"]["field"] == "trajectory"
    for p in problems:
        assert set(p) >= {"record_index", "record_id", "field", "error_type", "message", "hint"}


def test_bad_benchmark_records_fail_whole_with_every_problem():
    problems = _error_problems("evaluate_predictions", {
        "records": [{"record_id": "a", "gold": {"label": "yes"}, "final_output": {"label": "yes", "confidence": 2}}],
        "config": {"positive_label": "yes"}})
    assert problems[0]["field"] == "final_output.confidence" and problems[0]["hint"]
