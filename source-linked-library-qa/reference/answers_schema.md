# `answers.json` schema

Agent-authored answer sheet under `/app/work/answers.json`. Every factual claim
must carry verbatim quotes from indexed chunks.

```json
{
  "case_id": "string",
  "answers": [
    {
      "question_id": "Q1",
      "question": "verbatim question",
      "status": "answered|partial|insufficient_evidence|not_in_library|unreadable",
      "answer": "concise answer text",
      "claims": [
        {
          "claim_id": "A1",
          "text": "one atomic assertion",
          "support": "direct|inferred|uncertain",
          "citations": [
            {
              "doc_id": "D02",
              "file": "library/screening_protocol_v2.md",
              "version": "v2",
              "locator": "library/screening_protocol_v2.md#b0004",
              "quote": "verbatim substring of that chunk (>= 15 chars)",
              "historical_context": false
            }
          ]
        }
      ],
      "version_basis": {
        "used_doc_ids": ["D02"],
        "why_current": "metadata status=current; admin note says v2 is authoritative",
        "locator": "notes/admin_version_notes.md#b0002"
      },
      "conflict_notes": "required when the question cites multiple versions of one logical group",
      "missing": ["what the library lacks / which restricted file cannot be read"],
      "looked_for": ["queries actually tried (required for not_in_library / insufficient_evidence / unreadable)"],
      "notes": "optional"
    }
  ],
  "conflicts": [
    {"question_id": "Q5", "description": "what conflicts with what",
     "resolution": "kept_as_conflict|source_preferred|insufficient",
     "locators": ["file#bNNNN", "..."]}
  ],
  "uncertainties": ["..."],
  "limitations": ["..."]
}
```

Rules enforced by `verify_answers.py`:

- `status` and `support` enums; every question in `case.json` has exactly one
  answer; every citation locator exists in `index.json`.
- `quote` (whitespace-normalized) must occur verbatim inside the cited chunk;
  minimum 15 characters; no ellipsis/paraphrase.
- `answered`/`partial`: at least one claim, at least one direct claim, every
  claim has >= 1 citation; `partial` also needs `missing[]`.
- `not_in_library`/`insufficient_evidence`/`unreadable`: `claims` may be empty;
  `missing[]` and `looked_for[]` required; a search for that question must exist
  in `search_results.json`.
- `unreadable`: `missing[]`/`notes` must name the restricted/unreadable file(s).
- Current-version questions (`current/latest/now/现行/最新/当前/...` without
  strong history words) may not cite `superseded/draft/archived` chunks unless
  `historical_context=true`; if `historical_context=true` is used, the answer
  must make clear it is historical. If a current version exists in the same
  logical group, citing another status is rejected.
- If citations mix versions of the same logical group, `conflict_notes` is
  required. If `case.json` has `conflicts`, top-level `conflicts[]` is required
  (description, resolution, citations/locators that resolve).
- `version_basis.locator` (when present) must resolve; `used_doc_ids` must be
  known doc ids.
- Top-level `limitations[]` non-empty; `uncertainties[]` recommended.
- Citing duplicate copies is allowed but raises a warning; prefer canonical.

Citation locator formats: `file#bNNNN` (text chunk), `file#pN` (PDF page).
Locators must be copied from `work/index.json`.
