"""Command line."""

import json

from concordyn.cli import main
from tests.conftest import ROOT, rec

BENCH = ["--benchmarks", str(ROOT / "benchmarks")]
PACK = "eligibility-screening-synthetic-v1"


def test_cli_list(capsys):
    assert main(BENCH + ["list"]) == 0
    assert PACK in capsys.readouterr().out


def test_cli_run_writes_reports(tmp_path):
    js, md = tmp_path / "r.json", tmp_path / "r.md"
    assert main(BENCH + ["run", PACK, "planted_faults", "--json", str(js), "--md", str(md)]) == 0
    assert json.loads(js.read_text(encoding="utf-8"))["silent_failures"]["n_silent"] == 40
    assert "## Subgroup equity" in md.read_text(encoding="utf-8")


def test_cli_evaluate_and_validate(tmp_path):
    records = tmp_path / "records.jsonl"
    rows = [rec(f"r{i}", "yes" if i % 4 == 0 else "no", "yes" if i % 5 == 0 else "no", p=0.8, site="A")
            for i in range(50)]
    rows[0]["citation_spans"] = [{"text": "eGFR 30", "source_id": "proto"}]
    records.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text("positive_label: 'yes'\ncalibration_bootstrap: 0\n", encoding="utf-8")
    src = tmp_path / "proto.txt"
    src.write_text("Inclusion: eGFR 30 or more\n", encoding="utf-8")
    out = tmp_path / "out.json"
    assert main(["evaluate", "--records", str(records), "--config", str(cfg),
                 "--source", f"proto={src}", "--json", str(out)]) == 0
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["citations"]["status_counts"]["found_no_offsets"] == 1
    assert main(["validate", "--records", str(records), "--config", str(cfg)]) == 0


def test_cli_bad_input_exit_code(tmp_path, capsys):
    records = tmp_path / "bad.json"
    records.write_text(json.dumps([{"record_id": "a", "final_output": {"label": "yes", "p_positive": 2}}]),
                       encoding="utf-8")
    assert main(["evaluate", "--records", str(records)]) == 2
    assert "p_positive" in capsys.readouterr().err


def test_cli_verify_pack(capsys):
    assert main(BENCH + ["verify-pack", PACK]) == 0
    assert '"ok": true' in capsys.readouterr().out


def test_bring_your_own_data_example(tmp_path):
    ex = ROOT / "examples" / "bring_your_own_data"
    out = tmp_path / "ex.json"
    assert main(["evaluate", "--records", str(ex / "records.jsonl"), "--config", str(ex / "config.yaml"),
                 "--source", f"drug-label={ex / 'label.txt'}", "--data-origin", "synthetic",
                 "--json", str(out)]) == 0
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["gold_agreement"]["available"] and rep["gold_agreement"]["n_non_unanimous"] > 0
    assert rep["citations"]["status_counts"]["exact"] == rep["citations"]["n_spans"]
    site = next(c for c in rep["equity"]["columns"] if c["column"] == "site")
    assert site["n_missing"] > 0
