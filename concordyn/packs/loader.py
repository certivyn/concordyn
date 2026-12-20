"""Benchmark packs: a folder of gold labels, one or more prediction runs,
source documents and a metadata.yaml.

    my-pack/
      metadata.yaml
      gold.jsonl          record_id, input, gold, subgroup_fields
      runs/<run>.jsonl    record_id, final_output, citation_spans, trajectory
      sources/<id>.txt    source documents that citations point into
      expected/           optional expected answers (used by tests)
      checksums.sha256    optional; checked by `concordyn verify-pack`

Text files are read as UTF-8 with Windows line endings turned into "\\n",
so citation offsets and checksums are the same on every operating system.
"""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional

import yaml
from pydantic import BaseModel, ConfigDict, Field

from concordyn.engine.evaluate import evaluate
from concordyn.schemas.config import EvalConfig
from concordyn.schemas.report import DataOrigin, EvaluationReport

DEFAULT_ROOT_ENV = "CONCORDYN_BENCHMARKS"


class PackError(ValueError):
    pass


def read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    out = []
    for i, line in enumerate(read_text(path).split("\n"), start=1):
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise PackError(f"{path.name} line {i}: not valid JSON ({exc.msg})") from exc
    return out


class RunInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file: str
    description: str = ""


class PackMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pack_id: str
    name: str
    version: str
    schema_version: str
    description: str = ""
    data_origin: DataOrigin
    gold_label_source: str
    gold_label_note: str = ""
    generation_seed: Optional[int] = None
    known_limitations: list[str] = Field(default_factory=list)
    gold_file: str = "gold.jsonl"
    runs: dict[str, RunInfo]
    sources: dict[str, str] = Field(default_factory=dict)
    default_config: dict[str, Any] = Field(default_factory=dict)


class BenchmarkPack:
    def __init__(self, path: Path):
        self.path = Path(path)
        meta_path = self.path / "metadata.yaml"
        if not meta_path.exists():
            raise PackError(f"{self.path} has no metadata.yaml")
        try:
            raw = yaml.safe_load(read_text(meta_path))
        except yaml.YAMLError as exc:
            raise PackError(f"metadata.yaml is not valid YAML: {exc}") from exc
        self.metadata = PackMetadata.model_validate(raw)

    @property
    def pack_id(self) -> str:
        return self.metadata.pack_id

    def sources(self) -> dict[str, str]:
        return {sid: read_text(self.path / rel) for sid, rel in self.metadata.sources.items()}

    def records(self, run_id: str) -> list[dict[str, Any]]:
        """Gold lines merged with one run's prediction lines, by record_id."""
        if run_id not in self.metadata.runs:
            raise PackError(f"pack '{self.pack_id}' has no run '{run_id}'. Runs: {sorted(self.metadata.runs)}")
        gold = read_jsonl(self.path / self.metadata.gold_file)
        preds = read_jsonl(self.path / self.metadata.runs[run_id].file)
        by_id: dict[str, dict[str, Any]] = {}
        for g in gold:
            rid = str(g.get("record_id"))
            if rid in by_id:
                raise PackError(f"gold file repeats record_id '{rid}'")
            by_id[rid] = dict(g)
        seen: set[str] = set()
        for p in preds:
            rid = str(p.get("record_id"))
            if rid not in by_id:
                raise PackError(f"run '{run_id}' has record_id '{rid}', which is not in the gold file")
            if rid in seen:
                raise PackError(f"run '{run_id}' repeats record_id '{rid}'")
            seen.add(rid)
            for key, value in p.items():
                if key == "record_id":
                    continue
                if key in by_id[rid]:
                    raise PackError(f"field '{key}' is in both the gold file and run '{run_id}' for '{rid}'")
                by_id[rid][key] = value
        return [by_id[k] for k in sorted(by_id)]

    def config(self, overrides: Optional[dict[str, Any]] = None) -> EvalConfig:
        merged = dict(self.metadata.default_config)
        merged.update(overrides or {})
        return EvalConfig.model_validate(merged)

    def evaluate(self, run_id: str, config_overrides: Optional[dict[str, Any]] = None) -> EvaluationReport:
        m = self.metadata
        return evaluate(
            self.records(run_id),
            self.config(config_overrides),
            sources=self.sources(),
            provenance={
                "data_origin": m.data_origin,
                "pack_id": m.pack_id,
                "pack_version": m.version,
                "run_id": run_id,
                "gold_label_source": m.gold_label_source,
                "gold_label_note": m.gold_label_note or None,
                "generation_seed": m.generation_seed,
                "known_limitations": m.known_limitations,
            },
        )


class PackLoader(ABC):
    """Where packs come from. Implement this to read packs from a private store."""

    @abstractmethod
    def list_packs(self) -> list[PackMetadata]: ...

    @abstractmethod
    def load(self, pack_id: str) -> BenchmarkPack: ...


def bundled_root() -> Optional[Path]:
    """The packs shipped inside the installed package (`concordyn_benchmarks`), if any.
    In a source checkout installed with `pip install -e .` this is the repository's benchmarks/."""
    import importlib.util

    try:
        spec = importlib.util.find_spec("concordyn_benchmarks")
    except (ImportError, ValueError):
        return None
    for loc in (spec.submodule_search_locations or []) if spec else []:
        if Path(loc).is_dir():
            return Path(loc)
    return None


def default_root() -> Path:
    """$CONCORDYN_BENCHMARKS if set, else the packs installed with Concordyn, else the
    benchmarks/ folder of a source checkout."""
    env = os.environ.get(DEFAULT_ROOT_ENV)
    if env:
        return Path(env)
    return bundled_root() or Path(__file__).resolve().parents[2] / "benchmarks"


class FilesystemLoader(PackLoader):
    """Reads every folder with a metadata.yaml under one or more root folders."""

    def __init__(self, roots: Optional[list[Path | str]] = None):
        self.roots = [Path(r) for r in roots] if roots else [default_root()]

    def _paths(self) -> dict[str, Path]:
        found: dict[str, Path] = {}
        for root in self.roots:
            if not root.is_dir():
                continue
            for meta in sorted(root.glob("*/metadata.yaml")):
                pack = BenchmarkPack(meta.parent)
                if pack.pack_id in found:
                    raise PackError(f"two packs use the id '{pack.pack_id}'")
                found[pack.pack_id] = meta.parent
        return found

    def list_packs(self) -> list[PackMetadata]:
        return [BenchmarkPack(p).metadata for _, p in sorted(self._paths().items())]

    def load(self, pack_id: str) -> BenchmarkPack:
        paths = self._paths()
        if pack_id not in paths:
            raise PackError(f"no pack '{pack_id}'. Available: {sorted(paths)}")
        return BenchmarkPack(paths[pack_id])
