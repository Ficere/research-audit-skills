# Task types, deliverable rules and source-fidelity rules

The three fixed cases share one shape: a task instruction + source materials + an
`output_contract`; the deliverable is an editable writing artifact, plus a fact/source map,
a change log and explicit uncertainties. The actual task type is only known after reading
`/input/case.json` and `/input/task.md`. Classify it first, then follow the matching recipe.
Never hard-code a case-specific answer or assume content from a file label.

## 1. Task-type recipes

| `task_type` | Typical instruction | Deliverable emphasis | Change log emphasis | Hard gates |
|---|---|---|---|---|
| `draft` | write an abstract / section / cover letter / report from a fact sheet | every factual sentence follows sources; citations attached; required sections present | source decisions (which fact went where, what was omitted) | numbers traceable, citations resolve, sections |
| `revision` | improve a draft (structure, clarity, argument) | edit the actual draft; keep facts, do not silently alter numbers/claims | replace/insert/delete with verbatim `before`/`after` and reason | `before` must exist in draft; `after` must be in deliverable; numbers still traceable |
| `polish` | language edit / de-AI / concision / tone | same content and hedging; sentence-level improvements | each edit: before → after, reason (clarity/grammar/terminology) | no new facts; meaning preserved; terminology consistent |
| `format` | convert to a template / journal format / Markdown/LaTeX | required headings, order, citation style, reference list | format changes + reference merging decisions | reference entries formatted; citation markers resolve |
| `citation` | add/fix/convert citations, build reference list, check matches | every claim has a matching citation; reference list complete and style-consistent | which citations added/removed/re-keyed and why | DOI/arXiv/author-year resolution; no hallucinated refs |
| `bilingual` | translate or write bilingual abstract / terminology table | source and target side by side or target only as asked; keep numbers, units, proper nouns | translation decisions, term choices | numbers/units unchanged; terminology table used; uncertainty for untranslatable terms |
| `structured` | structured abstract, table, JSON/Markdown schema, checklist | exact field/section names and order | mapping from free text to fields | required sections/fields present; no extra facts |
| `mixed` | several of the above | do all requested parts; list them in the plan | per-part entries | all listed constraints |

If the instruction is ambiguous, prefer a conservative academic interpretation and record the
assumption in `uncertainties.json` (`type: format_assumption`).

## 2. What "source fidelity" means

1. **No invented facts or numbers.** Every number, unit, date, sample size, statistic, proper
   name and specific claim in the deliverable must come from a material block (or be declared
   as a derivation with formula and inputs). If a needed fact is absent, write around it or mark
   the gap in uncertainties — never fill it with a plausible default.
2. **Quantitative strength is preserved, not upgraded.** "associated with", "may", "in this
   sample", confidence intervals and p-values must keep the source's strength. Editing may
   tighten wording but must not turn association into causation or a preliminary study into a
   clinical recommendation.
3. **Citations stay attached to the right claim.** When rewriting a sentence, keep its citation
   marker; when merging/splitting sentences, keep the citation with the claim it supports. Do
   not add a citation to a source that does not support the claim, and do not list references
   that are not used without saying so.
4. **References are built from the materials.** Use BibTeX/RIS/CSV/JSON reference entries
   supplied in `/input`; if only partial metadata is available, emit the fields you have and
   record missing fields (year/volume/pages/DOI) in uncertainties instead of inventing them.
5. **Terminology and style follow the task.** Use the preferred term from the task/glossary;
   keep abbreviations defined at first use; keep units as given (do not silently convert).
6. **Edits are traceable.** Revision/polish/format tasks must leave a `change_log` that
   reproduces each substantive change (verbatim `before` from the draft, `after` from the
   deliverable, reason, locator). For drafting tasks, record source decisions (which sources
   supply which sections; omitted facts).
7. **Uncertainty is explicit.** Missing material, conflicting material, ambiguous instruction,
   author-only decisions (e.g. competing interests, ethics, clinical framing) and unverified
   claims go into `uncertainties.json` with type, detail and impact.

## 3. Citation styles quick reference

Detect the requested style from `task.md`/`case.json`. If none is given, preserve the draft's
style (edit tasks) or use the style of the supplied reference list (draft tasks).

- **Numbered (Vancouver/Nature/IEEE)**: `[1]`, `[1,2]`, `[3–5]`; references listed in citation
  order, numbered `[n]`. First-citation order must match numbering. Only add a new number when
  a new reference is cited.
- **Author–year (APA/Harvard)**: `(Smith & Lee, 2024)`, `(Smith et al., 2024)`;
  narrative `Smith et al. (2024)`. Reference list entries begin with author, year.
- **BibTeX**: keep keys stable; emit `@article{key, author={...}, title={...}, year={...},
  journal={...}, volume={...}, pages={...}, doi={...}}`; use `--` for page ranges as in the
  source key style.
- **RIS**: `TY  - JOUR`, `AU  - `, `TI  - `, `JO  - `, `PY  - `, `VL  - `, `SP  - `, `EP  - `,
  `DO  - `, `ER  - ` one record per reference.
- **Chinese journals (GB/T 7714)**: `[1] 作者. 题名[J]. 刊名, 年, 卷(期): 页码. DOI.` — only
  when the requested style is Chinese; otherwise keep the source language.

Reference list rules: every in-text marker resolves to an entry; no duplicate entries for the
same DOI/title; page ranges keep the source's start and end page; do not invent volume/issue.

## 4. Genre and structure defaults

Only use these as defaults when the task does not specify structure:

- **Abstract**: Background → Methods → Results → Conclusions (structured) or one paragraph
  (unstructured, 150–300 words); no citations unless the task asks.
- **Background/Introduction**: broad context → specific gap → study aim; cite sources.
- **Methods**: design, participants/samples, procedures, outcomes, analysis; numbers exact.
- **Results**: primary outcome first, with effect size and uncertainty; no interpretation.
- **Discussion**: principal finding → comparison with literature → limitations → conclusion;
  strength of claims matches evidence.
- **Cover letter / lay summary**: audience-appropriate language; still keep facts and numbers;
  no citations unless requested.
- **Response to reviewers**: point-by-point; quote reviewer comment, respond, state changed
  location; no unverifiable claims.

## 5. Handling materials

- Read `work/materials.txt` block-anchored corpus and `work/case_text.txt` (all `case.json`
  strings) before writing. Every block has an id (`bNNNN`) and `file#locator` (page, JSON path,
  or block).
- If a PDF/DOCX cannot be extracted, try the harness's PDF/Office/OCR tools if available; if
  still unreadable, list it in `uncertainties.json` (`missing_material`) and do not write
  content that depends on it.
- If two materials conflict (e.g. draft says 45 participants, fact sheet says 48), the fact
  sheet / primary data wins for facts; note the conflict in uncertainties and (for edit tasks)
  in the change log. Never average or guess.
- If the instruction asks for more length than the sources support, do not pad with new facts;
  deepen explanation of the given facts, or note the limitation.

## 6. Output contract mapping

`output_contract` is a list of field names (or a dict of fields). `result.json` must contain
`case_id` and every listed field. Known names map to files automatically:
`deliverable`→`deliverable.md`, `evidence_map`→`evidence_map.json`,
`change_log`→`change_log.json`, `uncertainties`→`uncertainties.json`,
`sources`→`sources.json`, `references`→`references.json`, `verification`→`verification.json`.
For other field names, `assemble_outputs.py` looks for `work/<field>.md|json|txt|csv` and then
`work/contract_values.json`; write that file if the case asks for a custom field (e.g. a
`translation`, `terminology_table`, `reviewer_responses` artifact). The skill never renames or
drops a contract field; missing content is written as a stub and listed in `limitations`.
