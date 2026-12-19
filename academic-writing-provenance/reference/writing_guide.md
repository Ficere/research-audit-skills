# Writing guide: produce a finished artifact without adding facts

## 1. Before writing (2–3 min)

1. Read `/input/task.md` and every string in `/input/case.json` (`work/case_text.txt` already
   lists them with JSON paths). Write down: action (draft/edit/format/citation/translate/
   structure), genre, audience, language, length, required sections/fields, citation style,
   forbidden/required phrases, output file names.
2. Skim `work/materials.txt` headers first to know which files exist and how big they are,
   then read the blocks that matter. Note block ids for key facts.
3. Write `writing_plan.json` BEFORE drafting. The plan is the contract `verify_writing.py`
   enforces; putting constraints there early avoids last-minute fixes.

## 2. Drafting from sources

- **Lead with the task's own nouns.** If the case says "structured abstract with Background/
  Methods/Results/Conclusions", use exactly those headings.
- **One idea per paragraph.** Background → gap → aim; Methods → design/participants/outcome/
  analysis; Results → primary outcome with effect and uncertainty; Discussion → main finding,
  comparison, limitations, conclusion.
- **Attach citations at the sentence that needs support.** Don't dump all references at the
  end of a paragraph if only one claim needs each.
- **Preserve numbers exactly as written in the source** (same precision, same units, same
  comparison direction). If you compute a difference or percentage, put it in `derivations`.
- **Don't pad.** If the material supports 120 words and the task asks for 200, explain
  implications of the given facts with hedged language rather than importing outside facts.
- **Hedging vocabulary from the source:** "associated with", "suggests", "may", "in this
  sample", "preliminary", "requires replication", "confidence interval", "p = …". Keep the
  source's modal strength. When the source says "in a two-arm randomised study", do not turn
  it into "randomised controlled trials show".
- **Audience adaptation is mostly vocabulary and framing**, not new facts: define acronyms,
  reduce jargon for lay summaries, keep numbers for researchers, keep caveats for clinicians.

## 3. Editing an existing draft

- Work sentence by sentence. For each substantive edit record `{kind, before, after, reason,
  locator}`. Trivial typo fixes can be grouped in one entry.
- Prioritise: factual errors (fix against primary source), overclaims (restore strength),
  missing citations (add from supplied references), structure (reorder/merge), clarity
  (shorten, remove repetition), style consistency (terminology, tense, units).
- Do not delete a limitation, caveat or uncertainty from the draft unless it is factually
  wrong; if removed, record why in the change log.
- If the draft contains facts absent from the primary materials: keep them if they are
  attributable to a cited source in materials; otherwise flag with an uncertainty rather than
  silently keeping or deleting.

## 4. Citation conversion

- Detect the target style from the task. Parse reference metadata from BibTeX/RIS/CSV/JSON
  blocks, not from the draft's already-formatted list (which may contain errors).
- Renumber numbered citations in first-use order; expand ranges `[3–5]` when editing; update
  every in-text marker and the reference list together.
- Author–year: `(Smith & Lee, 2024)` for two authors, `(Smith et al., 2024)` for 3+; keep
  suffixes (`2024a`) if present in the source list.
- Emit only metadata that exists; missing volume/pages/DOI → leave a clearly marked field or
  note in uncertainties, never guess.

## 5. Bilingual / translation

- Translate meaning, not word-by-word; keep numbers, units, gene/protein names, species names,
  trial identifiers and citation markers unchanged.
- Use the task's terminology table / glossary when given; otherwise choose the standard term
  for the field and list key choices in the change log (`kind: translation` or `term`).
- Keep the same section structure; provide both languages side by side if the task says
  "bilingual" rather than "translate".

## 6. Structured outputs

- Use exactly the field names/order from the instruction; valid JSON if JSON is requested.
- Values that are missing → `null` plus an uncertainty entry; do not invent.
- Keep any per-field evidence inside the field value or map it in `evidence_map`.

## 7. Final read-through

Read the deliverable as the target audience. Ask: would a reader think a number or claim came
from somewhere it didn't? Would an author be surprised by a claim stronger than their data?
Would a reviewer find an uncited assertion? Fix before running the gates; then run
`build_ledger.py`, write the structured files, `verify_writing.py`, `assemble_outputs.py`.
