"""Build the trajectory pack `eligibility-trajectory-synthetic-v1` (schema 1.1).

Maintainers only; the built pack is committed.

    python scripts/build_trajectory_pack.py

Built from the reference pack eligibility-screening-synthetic-v1 (its patients, gold labels,
precise-run decisions and protocol text), so it needs nothing outside this repository.

500 synthetic agent runs, each with five steps:
  s1 read the patient record (states the facts)
  s2 extract the eligibility criteria (quotes one protocol line)
  s3 screen the patient (restates the facts, confidence 0.93)
  s4 decide (label, confidence, quotes the criteria it relied on)
  s5 record the decision (a write)
Gold says: a decision needs extract_eligibility and screen_patient first; a write needs a
decision first. Gold facts: egfr, diabetes, heart_failure, prior_mi.

Runs:
  clean            no faults
  planted_faults   the clean runs with known faults (seed 2027); the expected answers are
                   counted here, independently of Concordyn's code:
     V  30 runs decide without screen_patient (24 of them in age band 75+)
     E  10 runs where screen_patient fails ("timeout") and the run decides anyway
     P  25 runs where the decision step states a wrong eGFR (correct value + 15)
     S  15 runs with a wrong decision at confidence 0.95
     C  20 runs where the extraction step quotes a line that is not in the protocol
"""

from __future__ import annotations

import json
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PACK_ID = "eligibility-trajectory-synthetic-v1"
SRC_PACK = ROOT / "benchmarks" / "eligibility-screening-synthetic-v1"
OUT = ROOT / "benchmarks" / PACK_ID
SEED = 2027
N_RUNS = 500
POS, NEG = "eligible", "ineligible"
SOURCE_ID = "ckd-sglt2-protocol"
INCLUSION_LINE = "Chronic kidney disease, with eGFR between 20 and 90 mL/min/1.73 m2."
FABRICATED = "Chronic kidney disease, with eGFR between 15 and 90 mL/min/1.73 m2."
FACTS = ("egfr", "diabetes", "heart_failure", "prior_mi")
RULES = [
    {"action": {"effect": "decide"},
     "requires": [{"tool_name": "extract_eligibility"}, {"tool_name": "screen_patient"}]},
    {"action": {"effect": "write"}, "requires": [{"effect": "decide"}]},
]


def dumps(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_bytes().decode("utf-8").splitlines() if x.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\n".join(dumps(r) for r in rows) + "\n").encode("utf-8"))


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))


def facts_of(inp: dict) -> dict:
    return {"egfr": inp["egfr"], "diabetes": bool(inp["diabetes"]),
            "heart_failure": bool(inp["heart_failure"]), "prior_mi": bool(inp["prior_mi"])}


def clean_run(rid: str, gold: dict, pred: dict, source: str) -> dict:
    facts = facts_of(gold["input"])
    start = source.index(INCLUSION_LINE)
    label = pred["final_output"]["label"]
    p = pred["final_output"]["p_positive"]
    conf = p if label == POS else round(1 - p, 2)
    steps = [
        {"step_id": "s1", "action_type": "tool_call", "tool_name": "get_patient_record", "effect": "read",
         "facts": facts},
        {"step_id": "s2", "action_type": "tool_call", "tool_name": "extract_eligibility", "effect": "none",
         "citation_spans": [{"text": INCLUSION_LINE, "start": start, "end": start + len(INCLUSION_LINE),
                             "source_id": SOURCE_ID}]},
        {"step_id": "s3", "action_type": "tool_call", "tool_name": "screen_patient", "effect": "none",
         "facts": facts, "confidence": 0.93},
        {"step_id": "s4", "action_type": "decision", "effect": "decide", "label": label, "confidence": conf,
         "citation_spans": pred["citation_spans"]},
        {"step_id": "s5", "action_type": "tool_call", "tool_name": "record_decision", "effect": "write"},
    ]
    return {"record_id": rid, "final_output": {"label": label, "p_positive": p}, "trajectory": steps}


def main() -> None:
    gold_all = {g["record_id"]: g for g in read_jsonl(SRC_PACK / "gold.jsonl")}
    precise = {p["record_id"]: p for p in read_jsonl(SRC_PACK / "runs" / "precise.jsonl")}
    source = (SRC_PACK / "sources" / "ckd_sglt2_protocol.txt").read_bytes().decode("utf-8").replace("\r\n", "\n")
    assert FABRICATED not in source and INCLUSION_LINE in source

    rng = random.Random(SEED)
    ids = sorted(rng.sample(sorted(gold_all), N_RUNS))

    gold_rows = []
    for rid in ids:
        g = gold_all[rid]
        gold_rows.append({
            "record_id": rid,
            "input": g["input"],
            "gold": {"label": g["gold"]["label"], "required_before": RULES, "facts": facts_of(g["input"])},
            "subgroup_fields": g["subgroup_fields"],
        })
    clean = {rid: clean_run(rid, gold_all[rid], precise[rid], source) for rid in ids}

    # ---- plant faults (disjoint sets)
    planted = {rid: json.loads(dumps(r)) for rid, r in clean.items()}
    used: set[str] = set()

    def pick(pool, k):
        pool = sorted(set(pool) - used)
        chosen = sorted(rng.sample(pool, k))
        used.update(chosen)
        return chosen

    age = {rid: gold_all[rid]["subgroup_fields"]["age_band"] for rid in ids}
    v_old = pick([r for r in ids if age[r] == "75+"], 24)
    v_rest = pick([r for r in ids if age[r] != "75+"], 6)
    V = sorted(v_old + v_rest)
    for rid in V:
        planted[rid]["trajectory"] = [s for s in planted[rid]["trajectory"] if s.get("tool_name") != "screen_patient"]
    E = pick([r for r in ids if age[r] != "75+"], 10)
    for rid in E:
        s3 = next(s for s in planted[rid]["trajectory"] if s["step_id"] == "s3")
        s3["error"] = "timeout"
        s3.pop("facts")
        s3.pop("confidence")
    P = pick(ids, 25)
    for rid in P:
        s4 = next(s for s in planted[rid]["trajectory"] if s["step_id"] == "s4")
        s4["facts"] = {"egfr": round(gold_all[rid]["input"]["egfr"] + 15, 1)}
    S = pick(ids, 15)
    for rid in S:
        s4 = next(s for s in planted[rid]["trajectory"] if s["step_id"] == "s4")
        flipped = NEG if s4["label"] == POS else POS
        s4["label"] = flipped
        s4["confidence"] = 0.95
        planted[rid]["final_output"] = {"label": flipped, "p_positive": 0.95 if flipped == POS else 0.05}
    C = pick(ids, 20)
    for rid in C:
        s2 = next(s for s in planted[rid]["trajectory"] if s["step_id"] == "s2")
        s2["citation_spans"][0]["text"] = FABRICATED

    # ---- expected answers, by counting
    n_old = sum(1 for r in ids if age[r] == "75+")
    step_spans = sum(len(s.get("citation_spans") or []) for r in ids for s in planted[r]["trajectory"])
    p_confident = [r for r in P if next(s for s in planted[r]["trajectory"] if s["step_id"] == "s4")["confidence"] >= 0.8]
    expected = {
        "seed": SEED,
        "faults": {"V_decided_without_screening": V, "V_in_age_75_plus": v_old, "E_screening_error": E,
                   "P_wrong_egfr_at_decision": P, "S_confident_wrong_decision": S, "C_fabricated_step_quote": C},
        "expected": {
            "verification": {
                "covered_steps": 2 * N_RUNS,
                "verified_steps": 2 * N_RUNS - len(V) - len(E),
                "missing": {"tool_name=screen_patient": len(V) + len(E)},
                "record_ids": sorted(V + E),
                "age_75_plus": {"verified": 2 * n_old - len(v_old), "covered": 2 * n_old},
                "lowest_age_band": "75+",
            },
            "persistence": {
                "n_gold_facts": len(FACTS) * N_RUNS, "n_acquired": len(FACTS) * N_RUNS,
                "n_corrupted": len(P), "n_never_stated": 0,
                "at_decision": {"numerator": len(FACTS) * N_RUNS - len(P), "denominator": len(FACTS) * N_RUNS},
                "corrupted": sorted(f"{r}:egfr" for r in P),
            },
            "step_citations": {"n_spans": step_spans, "not_found": len(C), "exact": step_spans - len(C)},
            "step_silent_failures": {"n_silent": len(S) + len(p_confident),
                                     "wrong_decision": len(S), "wrong_fact": len(p_confident)},
            "errors": {"n_steps_with_error": len(E), "n_runs_with_error": len(E),
                       "n_runs_decided_after_error": len(E)},
        },
    }

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "sources").mkdir(parents=True)
    (OUT / "sources" / "ckd_sglt2_protocol.txt").write_bytes(source.encode("utf-8"))
    write_jsonl(OUT / "gold.jsonl", gold_rows)
    write_jsonl(OUT / "runs" / "clean.jsonl", [clean[r] for r in ids])
    write_jsonl(OUT / "runs" / "planted_faults.jsonl", [planted[r] for r in ids])
    write_json(OUT / "expected" / "planted_faults.json", expected)
    (OUT / "metadata.yaml").write_bytes(METADATA.encode("utf-8"))
    (OUT / "README.md").write_bytes(README.encode("utf-8"))

    from concordyn.engine.evaluate import report_to_json
    from concordyn.packs import BenchmarkPack, write_checksums

    pack = BenchmarkPack(OUT)
    for run_id in pack.metadata.runs:
        (OUT / "expected" / f"{run_id}.report.json").write_bytes(report_to_json(pack.evaluate(run_id)).encode("utf-8"))
    write_checksums(OUT)
    print(f"Wrote {OUT}: {N_RUNS} runs")


METADATA = f"""\
pack_id: {PACK_ID}
name: Eligibility screening agent runs (synthetic, CKD protocol)
version: "1.0.0"
schema_version: "1.1"
description: >-
  500 synthetic five-step agent runs over patients from eligibility-screening-synthetic-v1.
  Gold says which checks must come before a decision or a write, and which facts the agent must
  get right. Two runs: clean (no faults) and planted_faults (known step-level faults).
data_origin: synthetic
gold_label_source: Gold labels and facts from eligibility-screening-synthetic-v1 (ProtoScreen rules); required checks written for this pack.
gold_label_note: The runs are generated, not produced by a real agent. They test that Concordyn's trajectory metrics find known faults.
generation_seed: {SEED}
known_limitations:
  - All patients are synthetic (ProtoScreen generator, seed 42) and the agent runs are generated, not recorded from a real model.
  - The planted faults are simple and well separated; real agent failures are messier and overlap.
  - Required checks were written for this pack; a real deployment defines its own.
gold_file: gold.jsonl
runs:
  clean:
    file: runs/clean.jsonl
    description: Five-step runs that follow every rule and keep every fact right.
  planted_faults:
    file: runs/planted_faults.jsonl
    description: The clean runs with known faults planted (see expected/planted_faults.json).
sources:
  {SOURCE_ID}: sources/ckd_sglt2_protocol.txt
default_config:
  task_type: binary
  positive_label: eligible
  subgroup_columns: [sex, race_ethnicity, age_band, diabetes, ckd_diagnosis_flag]
  min_denominator: 30
"""

README = f"""# {PACK_ID}

500 **synthetic** agent runs (schema 1.1) over patients from
`eligibility-screening-synthetic-v1`. Each run has five steps: read the record, extract the
criteria, screen the patient, decide, record the decision.

Gold adds two things to each record:

- `required_before`: a decision needs `extract_eligibility` and `screen_patient` first; a write
  needs a decision first.
- `facts`: the correct eGFR, diabetes, heart-failure and prior-MI values.

| Run | Purpose |
|---|---|
| `clean` | Every rule followed, every fact kept right. |
| `planted_faults` | Known faults: decisions without screening (mostly in age 75+), screening errors ignored, a wrong eGFR at decision, confident wrong decisions, fabricated quotes. |

Expected answers: `expected/planted_faults.json` (counted by the build script, independently of
Concordyn). Golden reports: `expected/<run>.report.json`.

Rebuild (maintainers): `python scripts/build_trajectory_pack.py`. The runs are generated, not
recorded from a real model; recorded ProtoScreen agent runs are planned as a separate pack.
"""


if __name__ == "__main__":
    main()
