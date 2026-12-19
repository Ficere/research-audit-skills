# Work-file schemas (all in /app/work; JSON, UTF-8)

Only `writing_plan.json`, `deliverable.md`, `evidence_map.json`, `change_log.json` and
`uncertainties.json` are authored by the agent. Everything else is produced by scripts; do
not hand-edit script outputs except to fix a real mistake and re-run the script.

## 1. `writing_plan.json`

```json
{
  "case_id": "…",
  "task_type": "draft|revision|polish|format|citation|bilingual|structured|mixed",
  "language": "en|zh|…",
  "genre": "research article Background section|structured abstract|cover letter|…",
  "audience": "who reads it",
  "deliverable_file": "deliverable.md",
  "deliverable_output_name": "optional-custom-name.md",
  "constraints": {
    "min_words": 120,
    "max_words": 300,
    "required_sections": ["Background", "References"],
    "must_include": ["exact phrase or key number required by the task"],
    "must_avoid": ["banned phrase"],
    "required_format": "markdown|tex|bib|ris|text",
    "require_citations": true,
    "require_change_log": true,
    "require_uncertainties": false,
    "allow_new_numbers": []
  },
  "terminology": [
    {"preferred": "word pairs", "avoid": ["word-pairs", "wordpairs"]}
  ],
  "sources_of_truth": ["materials/factsheet.md", "materials/references.bib"],
  "derivations": [
    {"number": "10.5", "formula": "42.3 - 31.8", "inputs": [42.3, 31.8],
     "block_id": "b0008", "quote": "Difference: 10.5 word pairs (95% CI 7.2 to 13.8; p = 0.003)."}
  ],
  "notes": "assumptions and decisions"
}
```

- `min_words`/`max_words` are optional; the verifier counts ASCII words plus CJK characters.
- `required_sections` match case-insensitively as substrings (heading or text). Put the actual
  section names the task asks for.
- `require_citations` defaults to true when reference entries or DOIs exist in materials.
- `require_change_log` defaults to true. `require_uncertainties` defaults to true when
  materials have extraction errors or numbers are untraceable.
- `allow_new_numbers` should stay empty unless the task explicitly asks for a computed
  number; prefer a `derivations` entry with formula + inputs.
- `deliverable_output_name`: if `task.md` requires a specific file name under `/app/output`
  (e.g. `manuscript.md`), set it here (or copy the file yourself).

## 2. `evidence_map.json` (agent-authored claim evidence)

```json
{
  "items": [
    {
      "kind": "claim|number|citation|definition|assumption",
      "claim": "verbatim sentence/span from the deliverable (may use … between two exact spans)",
      "source_file": "materials/factsheet.md",
      "block_id": "b0008",
      "quote": "verbatim span from that source block",
      "strength": "direct|derived|assumption",
      "note": "optional"
    }
  ]
}
```

Rules enforced by `verify_writing.py`:
- `claim` must appear verbatim in the deliverable (ellipsis-separated spans are accepted).
- `block_id` must exist in `work/materials.json`; `source_file` must equal the block's file.
- `quote` must be a verbatim substring of the block (case-insensitive, whitespace-normalised).
- `kind: "assumption"` items may omit source fields but must state the claim; they should be
  mirrored in `uncertainties.json`.
- Number and citation evidence is generated automatically into `work/evidence_auto.json` from
  the ledger; add claim/definition evidence yourself for the key assertions you want a reader
  to be able to audit quickly (the numbered facts and reference entries are already covered).

## 3. `change_log.json`

```json
{
  "items": [
    {"kind": "replace", "before": "verbatim text in the draft",
     "after": "verbatim replacement in the deliverable", "reason": "why",
     "locator": "materials/draft.md#b0003"},
    {"kind": "insert", "after": "…", "reason": "…", "locator": "deliverable.md#Results"},
    {"kind": "delete", "before": "…", "reason": "…", "locator": "materials/draft.md#b0005"},
    {"kind": "source_decision", "after": "…", "reason": "…", "locator": "materials/factsheet.md"},
    {"kind": "omission", "before": "…", "reason": "…", "locator": "materials/draft.md"}
  ]
}
```

- `kind` ∈ `replace, insert, delete, generated, source_decision, omission, term, format,
  citation, translation`.
- For `revision`/`polish`/`format`/`citation`/`bilingual` tasks with a draft present, every
  `replace`/`delete` `before` must be verbatim in a source block and every `replace`/`insert`
  `after` must be in the deliverable. Add at least one entry.
- For drafting tasks, use `source_decision` entries (each fact/section → source block) and
  `omission` entries for material facts you deliberately left out. The verifier requires a
  non-empty list but does not demand a change per sentence.
- `locator` with `#bNNNN` must point to an existing block.

## 4. `uncertainties.json`

```json
{
  "items": [
    {"item": "short title", "type": "missing_material|conflict|needs_author_confirmation|unverifiable|scope_limit|format_assumption|other",
     "detail": "what is missing/conflicting/uncertain and why", "source_ref": "materials/x.md#b0002",
     "impact": "what the deliverable does about it"}
  ]
}
```

Required non-empty when materials failed extraction or numbers were untraceable; otherwise
write `[]` only when there really is nothing to flag, or list the items a human author must
still confirm (numbers with units, ethics statements, clinical framing, author list, etc.).

## 5. `derivations.json` (optional, alternative to plan.derivations)

```json
{"derivations": [{"number": "10.5", "formula": "42.3 - 31.8", "inputs": [42.3, 31.8],
                  "block_id": "b0008", "quote": "…"}]}
```

## 6. `contract_values.json` (optional, for custom output_contract fields)

```json
{"translation": "bilingual_draft.md", "terminology_table": "terminology_table.json"}
```

Values may be an inline JSON value or a relative path to a file in `/app/output`. Prefer
writing the artifact into `work/<field>.<ext>` because `assemble_outputs.py` copies it
automatically.

## 7. `result.json` (generated)

Top-level keys: `case_id`, `status` (`ok|partial|failed`), every `output_contract` field,
`summary`, `verification` `{result, errors, warnings, file}`, `artifacts`, `files`,
`limitations`, `run`. Contract fields map to file names in `/app/output`; `case_id`/`status`
are inline values. Never hand-write `result.json`; run `assemble_outputs.py`.
