# Quality checklist before assembly

Use this as a final read-through of the deliverable and the three structured files. The
deterministic gates cover format/fidelity; this checklist covers the judgement the gates
cannot see. Check items you did not verify by hand only if the materials clearly support them.

## A. Actual effect (40)

- [ ] The deliverable does what the instruction asks (action type, genre, audience, language,
      length, section order, file format) — not a different, easier task.
- [ ] Every required section/field is present with substantive content (no empty heading).
- [ ] Every number/unit/statistic is from the materials; no "round" or "typical" value was
      introduced; computed numbers appear in `derivations` with formula + inputs.
- [ ] Claims keep the source's strength: association ≠ causation; "may" ≠ "does"; subgroup or
      single-study results are not generalised; limitations are not deleted in edits.
- [ ] Citations support the specific claim they are attached to; reference entries match
      BibTeX/RIS/CSV metadata (author order, year, title, journal, volume, pages, DOI).
- [ ] The deliverable reads as finished prose: coherent paragraphs, no bullet fragments unless
      the genre allows them, no placeholders, no duplicated sentences, no unfinished tails.
- [ ] Facts that appear only in the draft but not in primary materials are either kept as
      draft claims with their source or flagged; conflicts are resolved transparently.
- [ ] Key objects from the task (specific sections, tables, numbers, terms) are all covered.
- [ ] A reviewer can follow `evidence_map` for the key claims and numbers without guessing.

## B. Usage gain (25)

- [ ] The workflow saved rework: sources extracted once, blocks reused, references
      formatted once, evidence auto-generated from the ledger.
- [ ] The plan records the task constraints up front so the deliverable is right the first
      time instead of being rewritten after a failed check.
- [ ] Output files are ready to continue editing (Markdown/text, same names as contract).

## C. Innovation gain (15)

- [ ] Provenance is practical: fact ledger + auto evidence + verbatim quotes + locators, not
      just a narrative assertion of fidelity.
- [ ] The gates catch real failure modes (invented numbers, altered hedging, non-verbatim
      evidence, broken citation numbering) and point to exact blocks.

## D. Reliability / experience (10)

- [ ] Works with unusual `case.json` (missing fields, dict contract, unknown case id) and
      missing/failed material extraction without crashing; `result.json` is always written.
- [ ] Python standard library only; no network; no writes outside `/app/work` and `/app/output`.
- [ ] Re-running the pipeline on the same inputs gives the same gates and ledger.
- [ ] Missing tools (PDF/DOCX readers) degrade honestly and the limitation is recorded.

## E. Ecosystem (10)

- [ ] `SKILL.md` states triggers, inputs, outputs, workflow, exceptions, limits and self-check.
- [ ] Templates/reference files are reusable for other writing tasks; no case-specific data.
- [ ] `SUBMISSION.md` has the three sections; public GitHub link works.

## Common failure modes to check explicitly

| Symptom | Fix |
|---|---|
| a number in the deliverable not in any source | quote the exact source block or remove the number; if computed, add a derivation |
| `[3]` but no third reference entry | add the entry from the bib source or renumber citations in first-use order |
| reference list has a DOI/year not in the materials | restore the source metadata or mark the missing field in uncertainties |
| edit task changed facts silently | add the change to `change_log` and restore the source value |
| polish removed a hedge ("may", "in this sample") | restore the hedge |
| hedging or strength changed in a way the task did not ask | record the reason and keep the original strength unless the source supports the change |
| PDF text looks like `B¼%&` garbage | try harness PDF tools; if still unreadable, exclude from evidence and list under uncertainties |
| deliverable is a plan/outline instead of the requested text | write the actual deliverable; plans go in `work/` only |
| result.json written by hand | delete it and run `assemble_outputs.py` |
