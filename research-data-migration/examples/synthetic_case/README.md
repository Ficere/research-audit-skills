# Synthetic case (self-check fixture)

This folder is a **synthetic** case created by the skill authors to exercise the full
pipeline (3 sources: JSON / CSV / HTML, 10 source records; initial SQLite target with 3
seed rows). It is **not** one of the formal organizer cases and contains no prepared answer.

- `sources/source_a_bibliography.json`: 3 records with `Title/Authors/Year/DOI/Journal/Abstract`.
- `sources/source_b_table.csv`: 3 records with different field names, DOI URL form and date format.
- `sources/source_c_page.html`: 4 table rows including one duplicate (same DOI), one record
  merging into the same DOI cluster with a different title, one same-title-different-year
  paper, and one near-duplicate title with a different DOI (suspected only).
- `target_seed.json`: initial SQLite schema + rows; `selfcheck.py` builds `target.sqlite` at
  runtime because binary files are not shipped in the skill package.

Run `python3 scripts/selfcheck.py --work work` to reproduce (expected `RESULT: PASS`).
