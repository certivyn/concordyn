# eligibility-screening-t2d-synthetic-v1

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
