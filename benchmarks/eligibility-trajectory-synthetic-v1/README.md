# eligibility-trajectory-synthetic-v1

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
