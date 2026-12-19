# Synthetic case (self-check fixture)

Self-created **synthetic** inputs (4 sources, 5 records) to exercise the deep-research skill.
Not one of the formal organizer cases; no prepared formal answer.

- `sources/source_a_classroom_study.txt` — quasi-experimental classroom study (30-day retention).
- `sources/source_b_cohort.md` — two-semester cohort study (final exam, self-selection).
- `sources/source_c_review.html` — review (23 studies; only 6 beyond 30 days; psychology/biology).
- `sources/source_d_protocol.txt` — randomized 7-day trial text; `selfcheck.py` converts it into a
  simple one-page `source_d_protocol.pdf` at runtime to test PDF extraction (binaries are not
  shipped in the skill package).
- `records.json` — 5 records (R5 is a duplicate conference report of R1 → excluded).
- `analysis.synthetic.json` — a synthetic analysis used by `selfcheck.py` only; quotes are copied
  from the synthetic sources above.
