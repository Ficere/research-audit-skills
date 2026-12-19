# Version, alias, permission and citation rules

## 1. Version status and precedence

Status values from metadata/notes (authoritative) or filename inference (marked):

| status | meaning | may support a current answer? |
|---|---|---|
| `current` | metadata/notes explicitly say current/approved/authoritative | yes |
| `current_inferred` | no status anywhere; highest numeric version in a multi-version group | yes, but flag the inference in `version_basis`/limitations |
| `superseded` / `superseded_inferred` | replaced/obsolete/old | only with `historical_context=true` for historical questions |
| `draft` | not approved / provisional | only as historical/draft context, explicitly labeled |
| `archived` | retired | only historical |
| `restricted` | permissions deny read | never (not indexed) |
| `unknown` | single version, no status info | may cite but say status is unverified; check notes before saying "current" |

Rules:

- A current-version question must rest on `current` (or `current_inferred` with a
  flagged inference). If a `current` version exists in the logical group, citing
  any other status as current evidence is rejected.
- Historical questions ("what was... in version 1") may cite superseded/draft
  versions only with `historical_context=true`, and the answer must say it is
  historical/superseded.
- Advisory version notes are parsed line-by-line and recorded with `file#Lline`;
  they can override filename inference but should be quoted in the report.
- Never treat the filename suffix alone as proof when metadata/notes conflict.
  If metadata and notes disagree, register a conflict and choose per the rules
  (metadata status + explicit approval notes preferred; say why).

## 2. Aliases and logical groups

- `logical_id` groups versions of the same document (metadata field, or stem
  without version token).
- Aliases (e.g. "SOP", "SOP-1", old project names) resolve to concrete docs via
  metadata `aliases` and note lines (`alias: X -> file`). Record `alias_map` with
  targets, doc_ids and resolved statuses in `version_graph.json`.
- Unresolved aliases are recorded as `unresolved` in `library_ops.json`; the
  answer must not silently assume a target.
- Duplicate copies: same sha256 -> duplicate group with canonical chosen by
  (non-copy name, current status, metadata presence, readability, path length).
  Duplicates are indexed and searchable, but answers should cite the canonical
  and say so when a duplicate is mentioned.

## 3. Permissions / unreadable / extraction failures

- Restricted (metadata permissions/access or `status=restricted`), unreadable by
  OS permission, or extraction-failed documents are never indexed and never
  cited. They are listed in `inventory.json.issues`, `index.json.skipped` and
  `library_ops.json` (`skip_unreadable` / `index_skip`).
- If a question can only be answered by such a document, use status
  `unreadable` (or `partial` with the readable part) and name the file in
  `missing[]`. Do not infer content from the title, filename or adjacent files.

## 4. Citations and quotes

- Every claim has at least one citation with `doc_id`, `file`, `version`,
  `locator`, `quote`, `historical_context`.
- `quote` is copied from `work/index.json` chunk text: whitespace-normalized
  substring, contiguous, >= 15 characters. No paraphrase, no ellipsis, no
  stitching across chunks.
- `support`: `direct` (chunk states the claim), `inferred` (combine chunks, state
  the reasoning), `uncertain` (conflicting/edge evidence). `answered/partial`
  needs at least one `direct` claim.
- `answer` text should be consistent with claims; do not add facts not supported
  by claims. If a number appears in the answer, it must appear in a cited quote.

## 5. Missing evidence grading

| status | when | required |
|---|---|---|
| `answered` | direct evidence answers the whole question | claims + citations |
| `partial` | some parts answered, others missing | claims + citations + `missing` |
| `insufficient_evidence` | related material exists but does not answer | `looked_for` + `missing`; claims optional |
| `not_in_library` | no document provides an answer | `looked_for` + `missing`; a search record |
| `unreadable` | answer would depend on a restricted/unreadable file | `looked_for` + `missing` naming the file |

`looked_for` lists actual queries (they should correspond to entries in
`search_log.json`; `search_library.py` runs the case questions automatically and
adds ad-hoc queries if needed).

## 6. Conflicts

- Version conflict: current threshold vs draft/provisional threshold, metadata
  vs note disagreement, two documents giving different values.
- Register in answer `conflict_notes` (when one question cites multiple versions)
  and top-level `conflicts[]` (especially when `case.json` declares conflicts):
  description, affected question, citations/locators, resolution
  (`kept_as_conflict` / `source_preferred` / `insufficient`) and rationale.
- Prefer by authority: metadata `status=current` + explicit approval note >
  draft/provisional > old copy > filename inference. When metrics/data differ
  and cannot be compared, keep the conflict.
