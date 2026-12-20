# Running Concordyn on private data

Concordyn runs entirely on your machine or server. It makes no network calls, needs no API key,
and sends no data anywhere. The public repository contains synthetic data only and has no
code path that uploads, logs or stores real patient data.

## Steps

1. **Install inside your environment** (on a machine approved for the data):
   ```bash
   pip install -e ".[mcp]"     # from a clone, or install a wheel built from it
   ```
2. **Keep private files outside the repository.** For example `D:\secure\evals\` or
   `/secure/evals/`. The repository's `.gitignore` also ignores `private/`, `*.private.jsonl` and
   `reports/`, as a second line of defence.
3. **Export records** from your agent runs in the format in [data_schema.md](data_schema.md).
   Use pseudonymous record IDs, and include only the subgroup fields you are approved to analyse.
4. **Validate first:**
   ```bash
   concordyn validate --records /secure/evals/run1.jsonl --config /secure/evals/config.yaml
   ```
5. **Score:**
   ```bash
   concordyn evaluate --records /secure/evals/run1.jsonl --config /secure/evals/config.yaml \
     --source protocol=/secure/evals/protocol.txt --data-origin deidentified \
     --json /secure/evals/run1.report.json --md /secure/evals/run1.report.md
   ```
6. **Or package it as a private pack** (see [adding_benchmarks.md](adding_benchmarks.md)) and
   point Concordyn at it with `--benchmarks /secure/packs` or `CONCORDYN_BENCHMARKS`.

## What a report contains

Reports contain counts, rates and intervals, plus **record IDs** for silent failures and citation
problems (up to `max_listed_records`, default 50). Treat reports as internal documents. If they
must leave the secure environment, set `max_listed_records: 0` to remove record IDs.

## Your own loader

To read from a database or a data platform instead of files, subclass
`concordyn.packs.PackLoader` (two methods: `list_packs` and `load`), or build the records in
Python and call `concordyn.evaluate(records, config, sources, provenance)` directly.

## Not included (your organisation's responsibility)

Access control, audit logging of who ran what, retention of reports, and performance testing on
very large cohorts. Concordyn's reports carry input and settings fingerprints (SHA-256) that you
can record in your own audit trail.
