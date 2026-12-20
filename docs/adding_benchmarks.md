# Adding a benchmark pack

A pack is a folder. Concordyn's code does not change when you add one.

```
my-pack/
  metadata.yaml
  gold.jsonl            one line per record: record_id, gold, subgroup_fields, input (optional)
  runs/
    model-a.jsonl       one line per record: record_id, final_output, citation_spans, trajectory
    model-b.jsonl
  sources/
    protocol.txt        documents that citations point into
  expected/             optional: expected answers and golden reports for your own tests
  checksums.sha256      optional: created with write_checksums()
```

Gold and run lines are joined by `record_id`. A gold record with no line in a run counts as
unanswered (coverage). A run line with an unknown `record_id` is an error, and so is a field that
appears in both files.

## metadata.yaml

```yaml
pack_id: my-pack
name: Short human name
version: "1.0.0"
schema_version: "1.0"
description: What the task is and what each run is.
data_origin: synthetic          # synthetic | deidentified | institution_synthetic | hybrid | unspecified
gold_label_source: How gold labels were made (rules, clinicians, consensus...)
gold_label_note: Anything a reader must know about the gold labels.
generation_seed: 123            # if the data were generated
known_limitations:
  - Each limitation that applies to this pack. These are copied into every report.
gold_file: gold.jsonl
runs:
  model-a:
    file: runs/model-a.jsonl
    description: What produced these predictions.
sources:
  protocol: sources/protocol.txt
default_config:
  task_type: binary
  positive_label: "yes"
  subgroup_columns: [sex, site]
  min_denominator: 30
```

## Use it

```bash
concordyn --benchmarks path/to/folder-of-packs list
concordyn --benchmarks path/to/folder-of-packs run my-pack model-a --md report.md
```

Or set the environment variable `CONCORDYN_BENCHMARKS` to the folder of packs.

## Make it verifiable

```python
from concordyn.packs import write_checksums, verify_pack
write_checksums("path/to/my-pack")
print(verify_pack("path/to/my-pack"))
```

Strongly recommended: add a planted-fault run (copy a good run and change chosen records in known
ways) and record the expected answers, as `scripts/build_reference_pack.py` does. It is the
simplest proof that the pack measures what you think it does.

## Line endings

Keep pack files as UTF-8 with `\n` line endings. This repository's `.gitattributes` enforces that
for Git checkouts. Concordyn also turns `\r\n` into `\n` when it reads files and computes
checksums, so a pack copied on Windows still verifies.
