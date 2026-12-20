"""Command line.

    concordyn list
    concordyn run eligibility-screening-synthetic-v1 planted_faults --md report.md --json report.json
    concordyn evaluate --records my_records.jsonl --config my_config.yaml --source protocol=protocol.txt
    concordyn validate --records my_records.jsonl --config my_config.yaml
    concordyn verify-pack eligibility-screening-synthetic-v1
    concordyn plot report.json --out figures/   (figures from a saved report; needs concordyn[plots])
    concordyn serve                      (MCP server over stdio; needs concordyn[mcp])
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

import yaml

from concordyn import __version__
from concordyn.engine.evaluate import evaluate, report_to_json
from concordyn.engine.validation import ConcordynInputError, validate_records
from concordyn.packs import FilesystemLoader, PackError, verify_pack
from concordyn.packs.loader import read_jsonl, read_text
from concordyn.reporting.markdown import to_markdown


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _load_records(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".jsonl":
        return read_jsonl(path)
    data = json.loads(read_text(path))
    if not isinstance(data, list):
        raise SystemExit(f"{path} must hold a JSON list of records (or use .jsonl, one record per line)")
    return data


def _load_config(path: Optional[Path]) -> dict[str, Any]:
    if path is None:
        return {}
    data = yaml.safe_load(read_text(path)) or {}
    if not isinstance(data, dict):
        raise SystemExit(f"{path} must hold settings as key: value pairs")
    return data


def _sources(pairs: list[str]) -> dict[str, str]:
    out = {}
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(f"--source needs ID=PATH, got {pair!r}")
        sid, p = pair.split("=", 1)
        out[sid] = read_text(Path(p))
    return out


def _emit(report, args) -> None:
    if args.json:
        _write(Path(args.json), report_to_json(report))
        print(f"Wrote {args.json}")
    if args.md:
        _write(Path(args.md), to_markdown(report))
        print(f"Wrote {args.md}")
    if getattr(args, "plots", None):
        _plots(report, args.plots)
    if not args.json and not args.md and not getattr(args, "plots", None):
        print(to_markdown(report))


def _plots(report, out_dir) -> None:
    try:
        from concordyn.reporting.plots import plot_report
    except ImportError:
        raise SystemExit('Plots need an extra package: pip install "concordyn[plots]"')
    try:
        paths = plot_report(report, Path(out_dir))
    except ImportError as exc:
        raise SystemExit(str(exc))
    for path in paths:
        print(f"Wrote {path}")


def _print_input_error(exc: ConcordynInputError) -> int:
    print("Input problems:", file=sys.stderr)
    for e in exc.result.errors:
        where = f"record {e.record_index}" if e.record_index is not None else "input"
        rid = f" ({e.record_id})" if e.record_id else ""
        print(f"  - {where}{rid}, {e.field}: {e.message}. {e.hint}", file=sys.stderr)
    return 2


def main(argv: Optional[list[str]] = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass

    ap = argparse.ArgumentParser(prog="concordyn", description="Measure agent agreement with gold labels.")
    ap.add_argument("--version", action="version", version=f"concordyn {__version__}")
    ap.add_argument("--benchmarks", action="append", help="folder of benchmark packs (repeatable)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="list benchmark packs")

    p_run = sub.add_parser("run", help="score a run from a benchmark pack")
    p_run.add_argument("pack_id")
    p_run.add_argument("run_id")
    p_run.add_argument("--config", type=Path, help="YAML/JSON settings that override the pack defaults")
    p_run.add_argument("--json")
    p_run.add_argument("--md")
    p_run.add_argument("--plots", metavar="DIR", help="also write figures to DIR (needs concordyn[plots])")

    p_eval = sub.add_parser("evaluate", help="score your own records")
    p_eval.add_argument("--records", type=Path, required=True)
    p_eval.add_argument("--config", type=Path)
    p_eval.add_argument("--source", action="append", default=[], metavar="ID=PATH")
    p_eval.add_argument("--data-origin", default="unspecified",
                        choices=["synthetic", "deidentified", "institution_synthetic", "hybrid", "unspecified"])
    p_eval.add_argument("--json")
    p_eval.add_argument("--md")
    p_eval.add_argument("--plots", metavar="DIR", help="also write figures to DIR (needs concordyn[plots])")

    p_val = sub.add_parser("validate", help="check records without scoring")
    p_val.add_argument("--records", type=Path, required=True)
    p_val.add_argument("--config", type=Path)
    p_val.add_argument("--source", action="append", default=[], metavar="ID=PATH")

    p_ver = sub.add_parser("verify-pack", help="check a pack against its checksums")
    p_ver.add_argument("pack", help="pack id or folder")

    p_plot = sub.add_parser("plot", help="draw figures from a saved JSON report")
    p_plot.add_argument("report", type=Path)
    p_plot.add_argument("--out", required=True, metavar="DIR")

    sub.add_parser("serve", help="run the MCP server over stdio")

    args = ap.parse_args(argv)
    loader = FilesystemLoader(args.benchmarks)

    try:
        if args.cmd == "list":
            for m in loader.list_packs():
                print(f"{m.pack_id}  (v{m.version}, {m.data_origin})  runs: {', '.join(m.runs)}")
            return 0

        if args.cmd == "run":
            report = loader.load(args.pack_id).evaluate(args.run_id, _load_config(args.config))
            _emit(report, args)
            return 0

        if args.cmd == "evaluate":
            report = evaluate(_load_records(args.records), _load_config(args.config),
                              sources=_sources(args.source), provenance={"data_origin": args.data_origin})
            _emit(report, args)
            return 0

        if args.cmd == "validate":
            res = validate_records(_load_records(args.records), _load_config(args.config), _sources(args.source) or None)
            print(json.dumps(res.model_dump(mode="json"), indent=2, ensure_ascii=False))
            return 0 if res.valid else 2

        if args.cmd == "verify-pack":
            path = Path(args.pack)
            if not (path / "metadata.yaml").exists():
                path = loader.load(args.pack).path
            res = verify_pack(path)
            print(json.dumps(res.model_dump(mode="json"), indent=2))
            return 0 if res.ok else 1

        if args.cmd == "plot":
            from concordyn.schemas.report import EvaluationReport

            _plots(EvaluationReport.model_validate_json(read_text(args.report)), args.out)
            return 0

        if args.cmd == "serve":
            try:
                from concordyn.mcp_server.server import build_server
            except ImportError:
                print('The MCP server needs an extra package: pip install "concordyn[mcp]"', file=sys.stderr)
                return 1
            build_server(loader).run()
            return 0
    except ConcordynInputError as exc:
        return _print_input_error(exc)
    except PackError as exc:
        print(f"Pack problem: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
