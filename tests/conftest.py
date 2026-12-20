from __future__ import annotations

import json
from pathlib import Path

import pytest

from concordyn.packs import FilesystemLoader

ROOT = Path(__file__).resolve().parents[1]
PACK_ID = "eligibility-screening-synthetic-v1"


@pytest.fixture(scope="session")
def pack():
    return FilesystemLoader([ROOT / "benchmarks"]).load(PACK_ID)


@pytest.fixture(scope="session")
def planted(pack):
    return json.loads((pack.path / "expected" / "planted_faults.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def planted_report(pack):
    return pack.evaluate("planted_faults")


def rec(rid, gold, pred, p=None, conf=None, **sub):
    out = {"record_id": rid, "gold": {"label": gold}, "final_output": {"label": pred}, "subgroup_fields": sub}
    if p is not None:
        out["final_output"]["p_positive"] = p
    if conf is not None:
        out["final_output"]["confidence"] = conf
    return out
