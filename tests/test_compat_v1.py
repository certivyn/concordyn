"""Schema 1.1 is additive: v1.0 records stay valid and get exactly the same v1 numbers.

tests/fixtures/v1.0/ holds the reports Concordyn 1.0.0 produced. Every v1 section of the
current report for the same input must be identical to them.
"""

import json

import pytest

from concordyn import evaluate
from concordyn.packs.loader import read_jsonl
from scripts.export_schemas import MODELS
from tests.conftest import ROOT
from tests.test_schema_freeze import contract

FIXTURES = ROOT / "tests" / "fixtures" / "v1.0"
V1_SECTIONS = ["coverage", "overall", "equity", "calibration", "silent_failures", "citations",
               "gold_agreement", "warnings", "limitations"]


def _v1_view(report: dict) -> dict:
    return {k: report[k] for k in V1_SECTIONS}


@pytest.mark.parametrize("run_id", ["precise", "template", "planted_faults"])
def test_reference_pack_v1_numbers_unchanged(pack, run_id):
    old = json.loads((FIXTURES / f"{run_id}.report.json").read_text(encoding="utf-8"))
    new = pack.evaluate(run_id).model_dump(mode="json")
    assert _v1_view(new) == _v1_view(old)
    assert new["provenance"]["input_sha256"] == old["provenance"]["input_sha256"]


def test_example_v1_numbers_unchanged():
    ex = ROOT / "examples" / "bring_your_own_data"
    import yaml

    cfg = yaml.safe_load((ex / "config.yaml").read_text(encoding="utf-8"))
    new = evaluate(read_jsonl(ex / "records.jsonl"), cfg,
                   sources={"drug-label": (ex / "label.txt").read_bytes().decode("utf-8").replace("\r\n", "\n")},
                   provenance={"data_origin": "synthetic"}).model_dump(mode="json")
    old = json.loads((FIXTURES / "example.report.json").read_text(encoding="utf-8"))
    assert _v1_view(new) == _v1_view(old)
    assert new["provenance"]["input_sha256"] == old["provenance"]["input_sha256"]


V1_0_SCHEMAS = sorted(p.name.removesuffix(".schema.json")
                      for p in (ROOT / "docs" / "schemas" / "v1.0").glob("*.schema.json"))


def test_v1_0_schemas_are_all_still_exported():
    assert V1_0_SCHEMAS and set(V1_0_SCHEMAS) <= set(MODELS)


@pytest.mark.parametrize("name", V1_0_SCHEMAS)
def test_schema_1_1_only_adds_to_1_0(name):
    """Every object in the v1.0 contract still exists with all its fields, and nothing
    that was optional became required. Allowed values may grow, never shrink."""
    old = contract(json.loads((ROOT / "docs" / "schemas" / "v1.0" / f"{name}.schema.json").read_text(encoding="utf-8")))
    new = contract(MODELS[name].model_json_schema())
    for path, spec in old.items():
        assert path in new, f"{name}: {path} disappeared"
        if isinstance(spec, dict):
            assert set(spec["fields"]) <= set(new[path]["fields"]), f"{name}: fields removed at {path}"
            assert set(new[path]["required"]) <= set(spec["required"]) | set(), f"{name}: new required field at {path}"
        elif path.endswith(":enum"):
            assert set(spec) <= set(new[path]), f"{name}: allowed values removed at {path}"
        else:
            assert spec == new[path], f"{name}: {path} changed"
