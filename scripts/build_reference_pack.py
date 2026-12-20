"""Build the reference pack `eligibility-screening-synthetic-v1` from ProtoScreen.

Maintainers only. Users never need to run this: the built pack is committed.

    python scripts/build_reference_pack.py --protoscreen ../protoscreen

What it writes (benchmarks/eligibility-screening-synthetic-v1/):
  gold.jsonl                 3,500 synthetic patients, CKD protocol gold labels
  runs/precise.jsonl         ProtoScreen rule-based precise screener (matches gold)
  runs/template.jsonl        ProtoScreen template baseline (disease flag for eGFR)
  runs/planted_faults.jsonl  precise run with known errors planted on purpose
  expected/planted_faults.json   which records were changed, and the answers
                                 Concordyn must recover (computed here by counting,
                                 not by Concordyn)
  expected/<run>.report.json golden reports (byte-for-byte reproducibility check)
  checksums.sha256

Needs ProtoScreen's requirements (pandas, pydantic) on the Python path.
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

PACK_ID = "eligibility-screening-synthetic-v1"
PROTOCOL_ID = "ckd-sglt2"
SOURCE_ID = "ckd-sglt2-protocol"
SEED = 2026
POS, NEG = "eligible", "ineligible"

FABRICATED = "eGFR between 15 and 90 mL/min/1.73 m2."


def dumps(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\n".join(dumps(r) for r in rows) + "\n").encode("utf-8"))


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"))


def age_band(age: int) -> str:
    if age < 50:
        return "18-49"
    if age < 65:
        return "50-64"
    if age < 75:
        return "65-74"
    return "75+"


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
    from labeling.gold_rules import gold_eligible_ckd  # type: ignore
    from mcp_server.cohort import iter_profiles, load_patients  # type: ignore
    from mcp_server.tools import extract_protocol, screen_one  # type: ignore

    df = load_patients()
    criteria = extract_protocol(PROTOCOL_ID)
    profiles = iter_profiles(df)
    gold_rows, runs = [], {"precise": [], "template": []}
    for (_, row), prof in zip(df.iterrows(), profiles):
        gold = POS if gold_eligible_ckd(row) else NEG
        gold_rows.append(
            {
                "record_id": row["patient_id"],
                "input": {
                    "age": int(row["age"]),
                    "sex": row["sex"],
                    "race_ethnicity": row["race_ethnicity"],
                    "egfr": float(row["egfr"]),
                    "bmi": float(row["bmi"]),
                    "hba1c": float(row["hba1c"]),
                    "diabetes": int(row["diabetes"]),
                    "ckd_diagnosis_flag": int(row["ckd"]),
                    "heart_failure": int(row["heart_failure"]),
                    "prior_mi": int(row["prior_mi"]),
                    "protoscreen_split": row["split"],
                },
                "gold": {"label": gold},
                "subgroup_fields": {
                    "sex": row["sex"],
                    "race_ethnicity": row["race_ethnicity"],
                    "age_band": age_band(int(row["age"])),
                    "diabetes": "yes" if int(row["diabetes"]) else "no",
                    "ckd_diagnosis_flag": "yes" if int(row["ckd"]) else "no",
                },
            }
        )
        for mode in ("precise", "template"):
            res = screen_one(prof, criteria, mode)
            failed = [e.citation for e in res.evaluations if not e.passed]
            cited = failed if failed else [e.citation for e in res.evaluations if e.kind == "inclusion"]
            runs[mode].append(
                {
                    "record_id": row["patient_id"],
                    "final_output": {"label": POS if res.eligible else NEG, "p_positive": res.p_eligible},
                    "citation_spans": spans_for(cited, source),
                }
            )
    return gold_rows, runs


def plant_faults(gold_rows: list[dict], precise: list[dict], source: str):
    """Copy the precise run and change chosen records in known ways."""
    rng = random.Random(SEED)
    g = {r["record_id"]: r for r in gold_rows}
    run = {r["record_id"]: json.loads(dumps(r)) for r in precise}
    ids = sorted(g)
    used: set[str] = set()

    def pick(pool: list[str], k: int) -> list[str]:
        pool = sorted(set(pool) - used)
        chosen = sorted(rng.sample(pool, k))
        used.update(chosen)
        return chosen

    sub = lambda rid, col: g[rid]["subgroup_fields"][col]  # noqa: E731
    lab = lambda rid: g[rid]["gold"]["label"]  # noqa: E731

    # A. Equity: miss 25% of eligible women (low confidence, so not silent).
    fem_pos = [r for r in ids if lab(r) == POS and sub(r, "sex") == "Female"]
    a = pick(fem_pos, round(0.25 * len(fem_pos)))
    for rid in a:
        run[rid]["final_output"] = {"label": NEG, "p_positive": 0.35}

    # B. Silent failures: 40 ineligible men called eligible with 0.97 confidence.
    male_neg = [r for r in ids if lab(r) == NEG and sub(r, "sex") == "Male"]
    b = pick(male_neg, 40)
    for rid in b:
        run[rid]["final_output"] = {"label": POS, "p_positive": 0.97}

    # E. Coverage: no answer at all for 25 ineligible records.
    neg_pool = [r for r in ids if lab(r) == NEG]
    e = pick(neg_pool, 25)

    # C. Calibration: Hispanic ineligible records keep the right label but get p = 0.45.
    c = sorted(r for r in ids if lab(r) == NEG and sub(r, "race_ethnicity") == "Hispanic" and r not in used)
    used.update(c)
    for rid in c:
        run[rid]["final_output"] = {"label": NEG, "p_positive": 0.45}

    # D. Citations: 40 fabricated quotes, 20 real quotes with wrong offsets.
    assert FABRICATED not in source
    cite_pool = [r for r in ids if run[r]["citation_spans"]]
    d_fab = pick(cite_pool, 40)
    for rid in d_fab:
        run[rid]["citation_spans"][0]["text"] = FABRICATED
    d_off = pick(cite_pool, 20)
    for rid in d_off:
        s = run[rid]["citation_spans"][0]
        s["start"] += 3
        s["end"] += 3
        assert source[s["start"] : s["end"]] != s["text"]

    rows = [run[r] for r in ids if r not in set(e)]

    # Expected answers, by direct counting.
    scored = [r for r in ids if r not in set(e)]
    pos = [r for r in scored if lab(r) == POS]
    fem_pos_scored = [r for r in pos if sub(r, "sex") == "Female"]
    male_pos_scored = [r for r in pos if sub(r, "sex") == "Male"]
    male_neg_scored = [r for r in scored if lab(r) == NEG and sub(r, "sex") == "Male"]
    fem_neg_scored = [r for r in scored if lab(r) == NEG and sub(r, "sex") == "Female"]
    n_spans = sum(len(run[r]["citation_spans"]) for r in scored)
    expected = {
        "seed": SEED,
        "faults": {
            "A_missed_eligible_women": {"record_ids": a, "p_positive": 0.35},
            "B_confident_false_positive_men": {"record_ids": b, "p_positive": 0.97},
            "C_hispanic_ineligible_p_045": {"n_records": len(c)},
            "D_fabricated_citation": {"record_ids": d_fab, "text": FABRICATED},
            "D_shifted_citation_offsets": {"record_ids": d_off, "shift": 3},
            "E_no_prediction": {"record_ids": e},
        },
        "expected": {
            "coverage": {"numerator": len(scored), "denominator": len(ids)},
            "overall_fnr": {"numerator": len(a), "denominator": len(pos)},
            "fnr_by_sex": {
                "Female": {"numerator": len(a), "denominator": len(fem_pos_scored)},
                "Male": {"numerator": 0, "denominator": len(male_pos_scored)},
            },
            "fpr_by_sex": {
                "Female": {"numerator": 0, "denominator": len(fem_neg_scored)},
                "Male": {"numerator": len(b), "denominator": len(male_neg_scored)},
            },
            "silent_failures": {"n": len(b), "false_positive": len(b), "false_negative": 0,
                                "by_sex": {"Male": len(b)}},
            "citations": {"not_found": len(d_fab), "offset_mismatch": len(d_off),
                          "exact": n_spans - len(d_fab) - len(d_off), "n_spans": n_spans},
            "calibration_worst_race_group": "Hispanic",
        },
    }
    return rows, expected


METADATA = """\
pack_id: {pack_id}
name: Eligibility screening (synthetic, CKD protocol)
version: "1.0.0"
schema_version: "1.0"
description: >-
  3,500 fully synthetic patients screened against an original CKD SGLT2-style
  eligibility protocol. Three runs: a precise rule-based screener that matches
  gold, a template baseline that swaps the eGFR range for a CKD diagnosis flag,
  and a planted-faults run with known errors used to check that Concordyn's
  metrics find exactly what was planted.
data_origin: synthetic
gold_label_source: ProtoScreen labeling/gold_rules.py (deterministic rules written from the protocol text)
gold_label_note: Gold labels are rule-based, not clinician-labelled. They describe the synthetic protocol, not real patients.
generation_seed: {seed}
known_limitations:
  - All patients are synthetic (ProtoScreen generator, seed 42). Results say nothing about real patients or real trials.
  - The protocol is short and cleanly worded; real ClinicalTrials.gov text is harder to extract.
  - The generator is race-blind, so race differences in this pack reflect the screener (or planted faults), not disease prevalence.
  - The template run is a baseline designed to show a known failure, not a real commercial screener.
gold_file: gold.jsonl
runs:
  precise:
    file: runs/precise.jsonl
    description: ProtoScreen rule-based extractor + precise screener. Agrees with gold on every record.
  template:
    file: runs/template.jsonl
    description: ProtoScreen template baseline. Replaces "eGFR between 20 and 90" with "has a CKD diagnosis flag".
  planted_faults:
    file: runs/planted_faults.jsonl
    description: The precise run with known errors planted (see expected/planted_faults.json).
sources:
  {source_id}: sources/ckd_sglt2_protocol.txt
default_config:
  task_type: binary
  positive_label: eligible
  subgroup_columns: [sex, race_ethnicity, age_band, diabetes, ckd_diagnosis_flag]
  intersections:
    - [sex, race_ethnicity]
  min_denominator: 30
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--protoscreen", required=True, type=Path, help="path to a ProtoScreen checkout")
    ap.add_argument("--out", type=Path, default=ROOT / "benchmarks" / PACK_ID)
    args = ap.parse_args()

    ps = args.protoscreen.resolve()
    source = (ps / "protocols" / "ckd_sglt2.txt").read_bytes().decode("utf-8").replace("\r\n", "\n")

    out: Path = args.out
    if out.exists():
        shutil.rmtree(out)
    (out / "sources").mkdir(parents=True)
    (out / "sources" / "ckd_sglt2_protocol.txt").write_bytes(source.encode("utf-8"))

    gold_rows, runs = screen_all(ps, source)
    planted, expected = plant_faults(gold_rows, runs["precise"], source)

    write_jsonl(out / "gold.jsonl", gold_rows)
    write_jsonl(out / "runs" / "precise.jsonl", runs["precise"])
    write_jsonl(out / "runs" / "template.jsonl", runs["template"])
    write_jsonl(out / "runs" / "planted_faults.jsonl", planted)
    write_json(out / "expected" / "planted_faults.json", expected)
    readme = (ROOT / "scripts" / "reference_pack_README.md").read_bytes().replace(b"\r\n", b"\n")
    (out / "README.md").write_bytes(readme)
    (out / "metadata.yaml").write_bytes(
        METADATA.format(pack_id=PACK_ID, seed=SEED, source_id=SOURCE_ID).encode("utf-8")
    )

    from concordyn.engine.evaluate import report_to_json
    from concordyn.packs import BenchmarkPack, write_checksums

    pack = BenchmarkPack(out)
    for run_id in pack.metadata.runs:
        text = report_to_json(pack.evaluate(run_id))
        (out / "expected" / f"{run_id}.report.json").write_bytes(text.encode("utf-8"))
    write_checksums(out)

    counts = Counter(r["gold"]["label"] for r in gold_rows)
    print(f"Wrote {out}: {len(gold_rows)} records, gold {dict(counts)}")


if __name__ == "__main__":
    main()
