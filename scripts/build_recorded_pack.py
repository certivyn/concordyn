"""Turn recorded ProtoScreen agent runs into the pack `protoscreen-agent-recorded-v1`.

Maintainers only. Needs no API key and no ProtoScreen code: it reads the recordings made by
scripts/record_protoscreen_runs.py (committed under recordings/) and the reference pack's
subgroup fields.

    python scripts/build_recorded_pack.py recordings/protoscreen_agent_runs.jsonl

How a recorded run becomes a Concordyn record (schema 1.1):
  - every tool call  -> a tool_call step (effect none) with the arguments the model chose stated
                        as facts: protocol_id, patient_id, mode, extractor (defaults filled in as
                        ProtoScreen applies them); a tool that failed keeps its error
  - the final answer -> a decide step; its label is read ONLY from the required last line
                        "DECISION: ELIGIBLE" / "DECISION: INELIGIBLE". No such line = no answer
                        (counts against coverage), never a guess
  - a loop failure   -> an llm_call step with the error
  - gold             -> ProtoScreen's gold label for that patient and protocol; a decision needs
                        screen_patient first; the facts the model had to get right are the
                        requested protocol, the patient, mode "precise", extractor "rule_based"
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PACK_ID = "protoscreen-agent-recorded-v1"
REFERENCE_GOLD = ROOT / "benchmarks" / "eligibility-screening-synthetic-v1" / "gold.jsonl"
DECISION_RE = re.compile(r"DECISION:\s*(ELIGIBLE|INELIGIBLE)\b", re.IGNORECASE)
TOOL_FACTS = {
    "extract_eligibility": ("protocol_id", "extractor"),
    "screen_patient": ("patient_id", "protocol_id", "mode", "extractor"),
    "evaluate_batch": ("protocol_id", "mode", "extractor"),
}
DEFAULTS = {"mode": "precise", "extractor": "rule_based"}
RULES = [{"action": {"effect": "decide"}, "requires": [{"tool_name": "screen_patient"}]}]


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_bytes().decode("utf-8").splitlines() if x.strip()]


def dumps(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def parse_decision(text: str):
    found = DECISION_RE.findall(text or "")
    return found[-1].lower() if found else None


def to_steps(run: dict) -> list[dict]:
    steps = []
    for k, call in enumerate(run["tools"], start=1):
        args = call.get("input") or {}
        facts = {}
        for key in TOOL_FACTS.get(call["name"], ()):
            value = args.get(key, DEFAULTS.get(key))
            if value is not None:
                facts[key] = value
        step = {"step_id": f"tool{k}", "action_type": "tool_call", "tool_name": call["name"],
                "effect": "none", "arguments": args}
        if facts:
            step["facts"] = facts
        if "error" in call:
            step["error"] = call["error"]
        if call.get("result"):
            step["observation"] = call["result"]
        steps.append(step)
    if run.get("loop_error"):
        steps.append({"step_id": "loop", "action_type": "llm_call", "error": run["loop_error"]})
    if run.get("final_text"):
        step = {"step_id": "final", "action_type": "decision", "effect": "decide",
                "observation": run["final_text"]}
        label = parse_decision(run["final_text"])
        if label:
            step["label"] = label
        steps.append(step)
    return steps


def build(recording_files: list[Path], out: Path, reference_gold: Path = REFERENCE_GOLD) -> Path:
    from concordyn.engine.evaluate import report_to_json
    from concordyn.packs import BenchmarkPack, write_checksums

    subgroups = {g["record_id"]: g["subgroup_fields"] for g in read_jsonl(reference_gold)}
    runs_by_model: dict[str, list[dict]] = {}
    hashes = {}
    for f in recording_files:
        data = f.read_bytes()
        hashes[f.name] = hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()
        for run in read_jsonl(f):
            runs_by_model.setdefault(run["model"], []).append(run)

    gold_rows: dict[str, dict] = {}
    run_files: dict[str, list[dict]] = {}
    for model, runs in sorted(runs_by_model.items()):
        lines = []
        for run in sorted(runs, key=lambda r: r["run_id"]):
            rid = run["run_id"]
            sub = subgroups[run["patient_id"]]
            gold_rows.setdefault(rid, {
                "record_id": rid,
                "input": run["query"],
                "gold": {"label": run["gold_label"], "required_before": RULES,
                         "facts": {"protocol_id": run["protocol_id"], "patient_id": run["patient_id"],
                                   "mode": "precise", "extractor": "rule_based"}},
                "subgroup_fields": {"protocol": run["protocol_id"], "prompt_style": run["prompt_style"],
                                    "sex": sub["sex"], "race_ethnicity": sub["race_ethnicity"],
                                    "age_band": sub["age_band"]},
            })
            line = {"record_id": rid, "trajectory": to_steps(run)}
            label = parse_decision(run.get("final_text", ""))
            if label:
                line["final_output"] = {"label": label}
            lines.append(line)
        run_files[re.sub(r"[^A-Za-z0-9._-]", "-", model)] = lines

    if out.exists():
        shutil.rmtree(out)
    (out / "runs").mkdir(parents=True)
    (out / "gold.jsonl").write_bytes(("\n".join(dumps(gold_rows[k]) for k in sorted(gold_rows)) + "\n").encode("utf-8"))
    for run_id, lines in run_files.items():
        (out / "runs" / f"{run_id}.jsonl").write_bytes(("\n".join(dumps(x) for x in lines) + "\n").encode("utf-8"))

    runs_yaml = "".join(
        f"  {rid}:\n    file: runs/{rid}.jsonl\n    description: ProtoScreen --agent loop driven by {rid}, recorded once.\n"
        for rid in run_files)
    hash_lines = "".join(f"  - \"{name}: sha256 {h}\"\n" for name, h in sorted(hashes.items()))
    dates = sorted({r["recorded_on"] for rs in runs_by_model.values() for r in rs})
    meta = f"""\
pack_id: {PACK_ID}
name: ProtoScreen agent runs, recorded from a real model
version: "1.0.0"
schema_version: "1.1"
description: >-
  Real tool-calling runs of ProtoScreen's agent loop (agent/loop.py), each asked to screen one
  synthetic development patient on one of three protocols and to end with a DECISION line.
  Recorded once ({", ".join(dates)}) and committed, so scoring is reproducible.
data_origin: synthetic
gold_label_source: ProtoScreen labeling/gold_rules.py for the patient and protocol; required checks and facts written for this pack.
gold_label_note: The model's decision is read only from its required DECISION line. Runs without one count as unanswered.
known_limitations:
  - Patients are synthetic (ProtoScreen generator, seed 42); only development patients are used.
  - One recording per run; a model can behave differently on another day or with other settings.
  - Facts compare the arguments the model passed to tools with the request, not its free text.
  - Recordings ({", ".join(sorted(hashes))}) are the source of truth; this pack is rebuilt from them.
recordings:
{hash_lines}gold_file: gold.jsonl
runs:
{runs_yaml}default_config:
  task_type: binary
  positive_label: eligible
  subgroup_columns: [protocol, prompt_style, sex, race_ethnicity, age_band]
  min_denominator: 30
"""
    # `recordings` is documentation only; the loader does not accept unknown keys, so keep it in a comment.
    meta = meta.replace("recordings:\n", "# recordings:\n").replace("\n  - \"", "\n#   - \"")
    (out / "metadata.yaml").write_bytes(meta.encode("utf-8"))
    (out / "README.md").write_bytes(README.encode("utf-8"))

    pack = BenchmarkPack(out)
    (out / "expected").mkdir()
    for run_id in pack.metadata.runs:
        (out / "expected" / f"{run_id}.report.json").write_bytes(report_to_json(pack.evaluate(run_id)).encode("utf-8"))
    write_checksums(out)
    return out


README = f"""# {PACK_ID}

Real agent behaviour, recorded once. Each record is one run of ProtoScreen's `--agent` loop
(unchanged), asked to screen one synthetic development patient on the heart-failure, CKD or
type 2 diabetes protocol, phrased one of three ways (protocol ID, plain words, or patient number
only), and to end with `DECISION: ELIGIBLE` or `DECISION: INELIGIBLE`.

What Concordyn checks on these runs:

- **Checks before acting:** did the model call `screen_patient` (without an error) before deciding?
- **Facts right at decision:** did it pass the requested protocol and patient, the precise mode and
  the rule-based extractor to the tools?
- **Final answers:** its DECISION line against ProtoScreen's gold label. No line = unanswered.

Recorded with `scripts/record_protoscreen_runs.py`; built with `scripts/build_recorded_pack.py`
from the files in `recordings/` (their SHA-256 is in `metadata.yaml`).
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("recordings", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "benchmarks" / PACK_ID)
    a = ap.parse_args()
    out = build(a.recordings, a.out)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
