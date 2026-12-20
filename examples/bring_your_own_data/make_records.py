"""Make the small example dataset in this folder (synthetic, seed 7).

Task: does a synthetic patient have a contraindication to a made-up drug,
according to the short label in label.txt? Three simulated annotators label
each record; the gold label is their majority. A simulated agent answers with
a probability and cites the label text.

    python examples/bring_your_own_data/make_records.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
LABEL = (HERE / "label.txt").read_bytes().decode("utf-8").replace("\r\n", "\n")
RULES = [
    "Do not use if creatinine clearance is below 30 mL/min.",
    "Do not use with strong CYP3A4 inhibitors.",
    "Do not use in patients with a history of angioedema.",
]


def main() -> None:
    rng = random.Random(7)
    rows = []
    for i in range(240):
        sex = rng.choice(["Female", "Male"])
        age_band = rng.choice(["18-49", "50-64", "65+"])
        site = rng.choice(["Clinic A", "Clinic B", None])
        truth = rng.random() < 0.3
        # Three annotators; borderline cases (5%) split 2-1.
        anns = ["yes" if truth else "no"] * 3
        if rng.random() < 0.05:
            anns[rng.randrange(3)] = "no" if truth else "yes"
        gold = max(set(anns), key=anns.count)
        # Simulated agent: misses more contraindications at Clinic B (planted equity gap).
        miss = 0.35 if site == "Clinic B" else 0.08
        if gold == "yes":
            pred = "no" if rng.random() < miss else "yes"
        else:
            pred = "yes" if rng.random() < 0.05 else "no"
        p = round(rng.uniform(0.65, 0.98) if pred == "yes" else rng.uniform(0.02, 0.35), 3)
        rule = rng.choice(RULES)
        start = LABEL.find(rule)
        cite = {"text": rule, "start": start, "end": start + len(rule), "source_id": "drug-label"}
        rows.append({
            "record_id": f"EX-{i:04d}",
            "final_output": {"label": pred, "p_positive": p},
            "gold": {"label": gold, "annotations": anns},
            "subgroup_fields": {"sex": sex, "age_band": age_band, "site": site},
            "citation_spans": [cite] if pred == "yes" else [],
        })
    text = "\n".join(json.dumps(r, sort_keys=True) for r in rows) + "\n"
    (HERE / "records.jsonl").write_bytes(text.encode("utf-8"))
    print(f"Wrote {len(rows)} records")


if __name__ == "__main__":
    main()
