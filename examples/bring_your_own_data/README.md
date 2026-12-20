# Example: score your own records

A small synthetic dataset (240 records) for a different task than the reference
pack, to show that Concordyn does not depend on any particular data.

- **Task:** does a synthetic patient have a contraindication to a fictional drug,
  according to `label.txt`?
- **Gold:** three simulated annotators per record; the gold label is their majority.
  About 5% of records are disputed (2 to 1).
- **Agent:** simulated. It misses more contraindications at "Clinic B" (a planted gap),
  gives a probability for each answer, and quotes the drug label when it says "yes".
- **Missing data:** about a third of records have no site, to show that missing
  subgroup values are counted and left out, not guessed.

Run it from the repository folder:

```bash
concordyn evaluate --records examples/bring_your_own_data/records.jsonl \
  --config examples/bring_your_own_data/config.yaml \
  --source drug-label=examples/bring_your_own_data/label.txt \
  --data-origin synthetic --md example_report.md
```

PowerShell (one line):

```powershell
concordyn evaluate --records examples\bring_your_own_data\records.jsonl --config examples\bring_your_own_data\config.yaml --source drug-label=examples\bring_your_own_data\label.txt --data-origin synthetic --md example_report.md
```

What to look for in the report:

- **Subgroup equity, site:** Clinic B's false-negative rate is about three times
  Clinic A's, but with only 20 positive cases at Clinic B the interval crosses zero,
  so the report says "no clear gap" for FNR. That is the honest reading of a small sample.
- **Gold-label agreement:** Fleiss' kappa near 0.97, and accuracy recomputed on the
  235 records where all three annotators agreed.
- **Silent failures:** wrong answers given with probability ≥ 0.8.

To rebuild the records: `python examples/bring_your_own_data/make_records.py`.
