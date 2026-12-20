"""Released schemas cannot change by accident.

The test compares the *contract* (every object's field names, which fields are
required, and allowed literal values), not the exact JSON text, so a newer
Pydantic that formats schemas slightly differently does not cause a false alarm.
"""

import json

import pytest

from concordyn import SCHEMA_VERSION
from scripts.export_schemas import MODELS
from tests.conftest import ROOT


def contract(schema: dict) -> dict:
    out = {}

    def walk(node, path):
        if isinstance(node, dict):
            if "properties" in node:
                out[path] = {
                    "fields": sorted(node["properties"]),
                    "required": sorted(node.get("required", [])),
                }
            if "enum" in node:
                out[f"{path}:enum"] = sorted(map(str, node["enum"]))
            if "const" in node:
                out[f"{path}:const"] = str(node["const"])
            for k, v in node.items():
                walk(v, f"{path}/{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")

    walk(schema, "")
    return out


@pytest.mark.parametrize("name", sorted(MODELS))
def test_schema_contract_matches_published_file(name):
    path = ROOT / "docs" / "schemas" / f"v{SCHEMA_VERSION}" / f"{name}.schema.json"
    published = json.loads(path.read_bytes().decode("utf-8"))
    live = MODELS[name].model_json_schema()
    assert contract(live) == contract(published), (
        f"The {name} schema changed. If this is intended, bump SCHEMA_VERSION and run "
        "python scripts/export_schemas.py"
    )
