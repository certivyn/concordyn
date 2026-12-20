# eligibility-screening-synthetic-v1

3,500 **fully synthetic** patients screened against an original CKD SGLT2-style eligibility
protocol (`sources/ckd_sglt2_protocol.txt`). 423 are eligible under the gold rules.

- **Patients:** [ProtoScreen](https://github.com/certivyn/protoscreen) synthetic generator, seed 42 (development and hold-out splits together;
  the original split is kept in `input.protoscreen_split`). All 3,500 are used because ProtoScreen's
  500-patient hold-out has only 61 eligible patients, too few for any subgroup FNR comparison at
  the default minimum of 30.
- **Gold labels:** ProtoScreen's `labeling/gold_rules.py`, deterministic rules written from the
  protocol text. Not clinician-labelled.
- **Subgroups:** sex, race_ethnicity, age_band, diabetes, ckd_diagnosis_flag.

## Runs

| Run | Source | Purpose |
|---|---|---|
| `precise` | ProtoScreen rule-based extractor + precise screener | Matches gold on every record. |
| `template` | ProtoScreen template baseline | Swaps "eGFR between 20 and 90" for "has a CKD diagnosis flag". |
| `planted_faults` | `precise` with known errors planted (seed 2026) | Checks that Concordyn finds exactly what was planted. |

Planted faults and their expected answers: `expected/planted_faults.json`. Golden reports:
`expected/<run>.report.json`.

## Rebuild (maintainers)

```bash
python scripts/build_reference_pack.py --protoscreen ../protoscreen
```

The build uses ProtoScreen's code and requirements. The output is deterministic, so a rebuild with
unchanged code gives identical files and checksums.

## Limitations

See `metadata.yaml` → `known_limitations` (copied into every report from this pack).
