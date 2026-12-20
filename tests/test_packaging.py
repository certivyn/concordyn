"""Packaging: every code package is shipped, the four packs ship inside the package, and the
loader finds them. The full check of a built wheel, installed in a clean environment outside the
repository, runs in CI (scripts/check_wheel.py)."""

import tomllib

from concordyn.packs.loader import DEFAULT_ROOT_ENV, bundled_root, default_root
from tests.conftest import ROOT

PACKS = {"eligibility-screening-synthetic-v1", "eligibility-screening-t2d-synthetic-v1",
         "eligibility-trajectory-synthetic-v1", "protoscreen-agent-recorded-v1"}


def _setuptools():
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]


def test_every_code_package_is_listed():
    found = {".".join(p.parent.relative_to(ROOT).parts) for p in (ROOT / "concordyn").rglob("__init__.py")}
    listed = set(_setuptools()["packages"])
    assert found <= listed, f"add to [tool.setuptools] packages in pyproject.toml: {sorted(found - listed)}"
    assert listed - found == {"concordyn_benchmarks"}


def test_packs_ship_as_package_data():
    st = _setuptools()
    assert st["package-dir"]["concordyn_benchmarks"] == "benchmarks"
    assert st["package-data"]["concordyn_benchmarks"] == ["**/*"]
    assert PACKS <= {p.parent.name for p in (ROOT / "benchmarks").glob("*/metadata.yaml")}


def test_loader_prefers_the_environment_variable(monkeypatch, tmp_path):
    monkeypatch.setenv(DEFAULT_ROOT_ENV, str(tmp_path))
    assert default_root() == tmp_path
    monkeypatch.delenv(DEFAULT_ROOT_ENV)
    root = bundled_root()
    if root is not None:  # installed (editable here): the packs are found through the package
        assert PACKS <= {p.parent.name for p in root.glob("*/metadata.yaml")}
        assert default_root() == root
