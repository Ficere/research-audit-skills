# Examples (synthetic only — not hidden/organizer cases)

- `synthetic_case/`: a self-made 9-file library:
  - `paper_final_v3.txt` — published version (2024, DOI 10.5555/sleep.2024.001, Journal of Sleep Research)
  - `Smith2023_preprint.txt` — bioRxiv preprint (2023, arXiv 2301.00001)
  - `smith_2023_duplicate_copy.txt` — byte-identical duplicate of the preprint
  - `Kim2020_blue-light.txt` — review (DOI 10.5555/sleep.2020.043)
  - `supplementary_table_S1.txt` — supplement to the published trial
  - `Jones2021_memory.txt` — independent article (DOI 10.5555/sleep.2021.017)
  - `old_scan.txt` — 0-byte file simulating a scanned record with no text layer
  - `metadata.csv` — explicit metadata catalog (title/authors/year/journal/doi/type/version/keywords/aliases)
  - `README_versions.md` — administrative version notes with relations and aliases
  - plus `case.json` (contract) and `task.md` (naming template, type scheme, 8 questions)
- `example_output/`: real artifacts produced by the pipeline on the synthetic case
  (`case_id=SELF-LIBRARY-01`; **example only**). It contains the result/manifest/journal/duplicates/
  versions/relations/aliases/index/search_results/recovery/report/run_notes/validation files.
  The organized working copy itself is created at runtime under `/app/output/library/`; it is not
  shipped here to keep the Skill package text-only and under the 50-file resource limit.

Reproduce:

```bash
python3 scripts/selfcheck.py --work /tmp/library-selfcheck
```

The self-check asserts 55 checks: discovery/rules, metadata sources/relations/aliases, plan
(classification/naming/tags/duplicates/versions/supplements/quarantine), apply hashes, idempotent
rerun, rollback restores all original paths+hashes, 8 query intents, gate PASS, assembly fields,
and negative gates (missing final file, changed final content, duplicate final path, tampered
journal breaking reversibility, empty input).
