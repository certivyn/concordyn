# protoscreen-agent-recorded-v1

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
