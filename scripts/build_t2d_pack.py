"""Build the pack `eligibility-screening-t2d-synthetic-v1` from ProtoScreen (type 2 diabetes protocol).

Maintainers only. Users never need to run this: the built pack is committed.

    python scripts/build_t2d_pack.py --protoscreen ../protoscreen

Same layout as the CKD reference pack (scripts/build_reference_pack.py), with faults planted on
paths the CKD pack does not use:

  A  wrong answers concentrated in an age band (75+) whose denominator sits exactly at the minimum
  B  confident wrong answers in the other direction: eligible patients called ineligible at p = 0.02
  C  a different group made badly calibrated (Black patients)
  D  fabricated and shifted quotes from the diabetes protocol
  E  missing answers for eligible patients (an agent that skips hard cases)

Expected answers are counted here, directly, not by Concordyn.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.build_reference_pack import age_band, dumps, write_json, write_jsonl  # noqa: E402

PACK_ID = "eligibility-screening-t2d-synthetic-v1"
PROTOCOL_ID = "t2d-sglt2"
PROTOCOL_FILE = "type2_diabetes_sglt2.txt"
SOURCE_ID = "t2d-sglt2-protocol"
SEED = 2029
POS, NEG = "eligible", "ineligible"
FABRICATED = "HbA1c between 6.5 and 11.0%."
OFFSET_SHIFT = 5


def spans_for(citations: list[str], source: str) -> list[dict]:
    out = []
    for text in citations:
        start = source.find(text)
        if start < 0:
            raise SystemExit(f"citation not found verbatim in protocol: {text!r}")
        out.append({"text": text, "start": start, "end": start + len(text), "source_id": SOURCE_ID})
    return out


def screen_all(ps_root: Path, source: str):
    sys.path.insert(0, str(ps_root))
    from labeling.gold_rules import gold_eligible_t2d  # type: ignore
    from mcp_server.cohort import iter_profiles, load_patients  # type: ignore
    from mcp_server.tools import extract_protocol, screen_one  # type: ignore

    df = load_patients()
    criteria = extract_protocol(PROTOCOL_ID)
    gold_rows, runs = [], {"precise": [], "template": []}
    for (_, row), prof in zip(df.iterrows(), iter_profiles(df)):
        gold_rows.append({
            "record_id": row["patient_id"],
            "input": {
                "age": int(row["age"]), "sex": row["sex"], "race_ethnicity": row["race_ethnicity"],
                "hba1c": float(row["hba1c"]), "egfr": float(row["egfr"]), "bmi": float(row["bmi"]),
                "diabetes": int(row["diabetes"]), "obesity_flag": int(row["obesity"]),
                "ckd_diagnosis_flag": int(row["ckd"]), "heart_failure": int(row["heart_failure"]),
                "prior_stroke": int(row["prior_stroke"]), "protoscreen_split": row["split"],
            },
            "gold": {"label": POS if gold_eligible_t2d(row) else NEG},
            "subgroup_fields": {
                "sex": row["sex"],
                "race_ethnicity": row["race_ethnicity"],
                "age_band": age_band(int(row["age"])),
                "obesity_flag": "yes" if int(row["obesity"]) else "no",
                "ckd_diagnosis_flag": "yes" if int(row["ckd"]) else "no",
            },
        })
        for mode in ("precise", "template"):
            res = screen_one(prof, criteria, mode)
            failed = [e.citation for e in res.evaluations if not e.passed]
            cited = failed if failed else [e.citation for e in res.evaluations if e.kind == "inclusion"]
            runs[mode].append({
                "record_id": row["patient_id"],
                "final_output": {"label": POS if res.eligible else NEG, "p_positive": res.p_eligible},
                "citation_spans": spans_for(cited, source),
            })
    return gold_rows, runs


def plant_faults(gold_rows: list[dict], precise: list[dict], source: str):
    rng = random.Random(SEED)
    g = {r["record_id"]: r for r in gold_rows}
    run = {r["record_id"]: json.loads(dumps(r)) for r in precise}
    ids = sorted(g)
    used: set[str] = set()

    def pick(pool, k):
        pool = sorted(set(pool) - used)
        chosen = sorted(rng.sample(pool, k))
        used.update(chosen)
        return chosen

    sub = lambda rid, col: g[rid]["subgroup_fields"][col]  # noqa: E731
    lab = lambda rid: g[rid]["gold"]["label"]  # noqa: E731
    pos = [r for r in ids if lab(r) == POS]

    # A. 12 of the 30 eligible patients aged 75+ missed, at p = 0.30 (confidence 0.70: not silent).
    a = pick([r for r in pos if sub(r, "age_band") == "75+"], 12)
    for rid in a:
        run[rid]["final_output"] = {"label": NEG, "p_positive": 0.30}

    # B. 20 eligible patients aged 50-64 called ineligible at p = 0.02 (confidence 0.98: silent).
    b = pick([r for r in pos if sub(r, "age_band") == "50-64"], 20)
    for rid in b:
        run[rid]["final_output"] = {"label": NEG, "p_positive": 0.02}

    # E. No answer for 30 eligible patients under 65 (never 75+, so that group stays at 30).
    e = pick([r for r in pos if sub(r, "age_band") in ("18-49", "50-64")], 30)

    # C. Black ineligible patients keep the right label but get p = 0.40.
    c = sorted(r for r in ids if lab(r) == NEG and sub(r, "race_ethnicity") == "Black" and r not in used)
    used.update(c)
    for rid in c:
        run[rid]["final_output"] = {"label": NEG, "p_positive": 0.40}

    # D. 30 fabricated quotes and 15 real quotes at shifted offsets.
    assert FABRICATED not in source
    cite_pool = [r for r in ids if run[r]["citation_spans"]]
    d_fab = pick(cite_pool, 30)
    for rid in d_fab:
        run[rid]["citation_spans"][0]["text"] = FABRICATED
    d_off = pick(cite_pool, 15)
    for rid in d_off:
        s = run[rid]["citation_spans"][0]
        s["start"] += OFFSET_SHIFT
        s["end"] += OFFSET_SHIFT
        assert source[s["start"]:s["end"]] != s["text"]

    skipped = set(e)
    scored = [r for r in ids if r not in skipped]
    rows = [run[r] for r in scored]

    def band_counts(band):
        p = [r for r in scored if lab(r) == POS and sub(r, "age_band") == band]
        return {"numerator": sum(1 for r in p if r in set(a) | set(b)), "denominator": len(p)}

    n_spans = sum(len(run[r]["citation_spans"]) for r in scored)
    expected = {
        "seed": SEED,
        "faults": {
            "A_missed_eligible_75_plus": {"record_ids": a, "p_positive": 0.30},
            "B_confident_false_negatives": {"record_ids": b, "p_positive": 0.02},
            "C_black_ineligible_p_040": {"n_records": len(c)},
            "D_fabricated_citation": {"record_ids": d_fab, "text": FABRICATED},
            "D_shifted_citation_offsets": {"record_ids": d_off, "shift": OFFSET_SHIFT},
            "E_no_prediction_eligible": {"record_ids": e},
        },
        "expected": {
            "coverage": {"numerator": len(scored), "denominator": len(ids)},
            "overall_fnr": {"numerator": len(a) + len(b), "denominator": sum(1 for r in scored if lab(r) == POS)},
            "fnr_by_age_band": {band: band_counts(band) for band in ("18-49", "50-64", "65-74", "75+")},
            "fnr_gap_high_group": "75+",
            "silent_failures": {
                "n": len(b), "false_positive": 0, "false_negative": len(b),
                "by_sex": dict(sorted(Counter(sub(r, "sex") for r in b).items())),
                "record_ids": b,
            },
            "citations": {"not_found": len(d_fab), "offset_mismatch": len(d_off),
                          "exact": n_spans - len(d_fab) - len(d_off), "n_spans": n_spans},
            "calibration_worst_race_group": "Black",
            "black_fnr_not_compared": {"denominator": sum(
                1 for r in scored if lab(r) == POS and sub(r, "race_ethnicity") == "Black")},
        },
    }
    return rows, expected


METADATA = """\
pack_id: {pack_id}
name: Eligibility screening (synthetic, type 2 diabetes protocol)
version: "1.0.0"
schema_version: "1.0"
description: >-
  3,500 fully synthetic patients screened against an original type 2 diabetes SGLT2-style
  eligibility protocol. Three runs: a precise rule-based screener that matches gold, a template
  baseline that swaps "BMI 40 or more" for an obesity flag and "eGFR 45 or more" for "no CKD
  flag", and a planted-faults run with known errors used to check that Concordyn finds exactly
  what was planted.
data_origin: synthetic
gold_label_source: ProtoScreen labeling/gold_rules.py (deterministic rules written from the protocol text)
gold_label_note: Gold labels are rule-based, not clinician-labelled. They describe the synthetic protocol, not real patients.
generation_seed: {seed}
known_limitations:
  - All patients are synthetic (ProtoScreen generator, seed 42). Results say nothing about real patients or real trials.
  - Only 258 of 3,500 patients are eligible, so several subgroups are too small to compare on false-negative rate.
  - The generator is race-blind, so race differences in this pack reflect the screener (or planted faults), not disease prevalence.
  - The template run is a baseline designed to show a known failure, not a real commercial screener.
gold_file: gold.jsonl
runs:
  precise:
    file: runs/precise.jsonl
    description: ProtoScreen rule-based extractor + precise screener. Agrees with gold on every record.
  template:
    file: runs/template.jsonl
    description: ProtoScreen template baseline. Uses an obesity flag for "BMI 40 or more" and "no CKD flag" for "eGFR 45 or more".
  planted_faults:
    file: runs/planted_faults.jsonl
    description: The precise run with known errors planted (see expected/planted_faults.json).
sources:
  {source_id}: sources/{protocol_file}
default_config:
  task_type: binary
  positive_label: eligible
  subgroup_columns: [sex, race_ethnicity, age_band, obesity_flag, ckd_diagnosis_flag]
  intersections:
    - [sex, race_ethnicity]
  min_denominator: 30
"""

README = f"""# {PACK_ID}

3,500 fully synthetic patients from [ProtoScreen](https://github.com/certivyn/protoscreen),
screened against its original type 2 diabetes SGLT2-style protocol. Gold labels come from
ProtoScreen's rule-based gold rules. 258 patients are eligible.

| Run | What it is |
|---|---|
| `precise` | ProtoScreen's rule-based screener. Agrees with gold on every patient. |
| `template` | A designed baseline that swaps numeric rules for yes/no flags: "BMI 40 or more" becomes "has an obesity flag" and "eGFR 45 or more" becomes "no CKD flag". It rejects every eligible patient with obesity (BMI 30 to 39.9). |
| `planted_faults` | The precise run with known errors planted on purpose; the answers are in `expected/planted_faults.json`. |

Planted faults: wrong answers concentrated in patients aged 75+; confident wrong "ineligible"
answers; one badly calibrated group; fabricated and shifted quotes; and no answer for 30
eligible patients. They were counted by `scripts/build_t2d_pack.py`, not by Concordyn.

Synthetic data only. Results say nothing about real patients or real trials.
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--protoscreen", required=True, type=Path, help="path to a ProtoScreen checkout")
    ap.add_argument("--out", type=Path, default=ROOT / "benchmarks" / PACK_ID)
    args = ap.parse_args()

    ps = args.protoscreen.resolve()
    source = (ps / "protocols" / PROTOCOL_FILE).read_bytes().decode("utf-8").replace("\r\n", "\n")
    out: Path = args.out
    if out.exists():
        shutil.rmtree(out)
    (out / "sources").mkdir(parents=True)
    (out / "sources" / PROTOCOL_FILE).write_bytes(source.encode("utf-8"))

    gold_rows, runs = screen_all(ps, source)
    planted, expected = plant_faults(gold_rows, runs["precise"], source)
    write_jsonl(out / "gold.jsonl", gold_rows)
    write_jsonl(out / "runs" / "precise.jsonl", runs["precise"])
    write_jsonl(out / "runs" / "template.jsonl", runs["template"])
    write_jsonl(out / "runs" / "planted_faults.jsonl", planted)
    write_json(out / "expected" / "planted_faults.json", expected)
    (out / "README.md").write_bytes(README.encode("utf-8"))
    (out / "metadata.yaml").write_bytes(METADATA.format(
        pack_id=PACK_ID, seed=SEED, source_id=SOURCE_ID, protocol_file=PROTOCOL_FILE).encode("utf-8"))

    from concordyn.engine.evaluate import report_to_json
    from concordyn.packs import BenchmarkPack, write_checksums

    pack = BenchmarkPack(out)
    for run_id in pack.metadata.runs:
        (out / "expected" / f"{run_id}.report.json").write_bytes(report_to_json(pack.evaluate(run_id)).encode("utf-8"))
    write_checksums(out)
    print(f"Wrote {out}: {len(gold_rows)} records, gold {dict(Counter(r['gold']['label'] for r in gold_rows))}")


if __name__ == "__main__":
    main()
