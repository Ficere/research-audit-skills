# Workflow report — SELF-AUTO-01

Status: **ok**

## Target database

- path: `work/selfcheck_tmp/caseA/input/library.sqlite` (copy: `workflow_state.sqlite`)
- sha256 before: `eef7bc90a692e304c3134d07973aa0ddd31893666f46f03e6d54a36cce73ae55`
- sha256 after: `3521d706c846a23c66d2a5e7416fe0950505c0f5efb37886a276344105f52be0`
- operations: {"total": 7, "applied": 6, "skipped": 1, "conflict": 0, "failed": 0, "rolled_back": 0, "noted": 0, "not_run": 0}
- committed: True | dry_run: False | mode: atomic
- integrity: ok | FK violations: 0

| table | before | after |
|---|---:|---:|
| item_aliases | 0 | 1 |

## HTTP / Datasette

| table | rows | pages | partial | csv | html | failures |
|---|---:|---:|---|---|---|---:|
| lib.items | 5 | 3 | False | ok | ok | 0 |
| lib.items[year__exact=2024] | 2 | 1 | False | fallback/missing | missing | 0 |
| lib.nope | 0 | 0 | False | fallback/missing | missing | 3 |

## Verification

- result: **PASS** (9 passed, 0 failed)
  - `integrity_check`: pass (actual='ok')
  - `foreign_key_check`: pass (actual=0)
  - `new_item_present`: pass (actual=1)
  - `duplicate_merged`: pass (actual=0)
  - `alias_recorded`: pass (actual='dup-b')
  - `creators_repointed`: pass (actual=2)
  - `restored_row`: pass (actual=1)
  - `no_duplicate_doi`: pass (actual=0)
  - `sources_collected`: pass (actual=3)

## Failures and recovery

- [http] not_found http://127.0.0.1:52517/lib.json — HTTP 404 (recovered=False)
- [http] not_found http://127.0.0.1:52517/lib/nope.json?_size=50 — HTTP 404 (recovered=False)
- [http] not_found http://127.0.0.1:52517/lib/nope.csv?_size=max — HTTP 404 (recovered=False)
- [http] not_found http://127.0.0.1:52517/lib/nope?_size=10 — HTTP 404 (recovered=False)
- [http] cross_origin_redirect http://127.0.0.1:52517/redir — cross-origin redirect (302) to http://example.invalid/elsewhere (recovered=False)
- [http] timeout http://127.0.0.1:52517/slow.json — request timed out after 0.4s (recovered=False)
- [http] permission_denied http://127.0.0.1:52517/forbidden.json — HTTP 403 (recovered=False)
- [http] not_found http://127.0.0.1:52517/missing.json — HTTP 404 (recovered=False)

## Sources

- `materials/sleep_extension_trial.txt` sha256=a71565b34e88f5e6 — Smith; Jane; Lee; Wei (2024) Sleep extension and episodic memory: a randomised trial doi:10.5555/selfcheck.2024.001
- `materials/trial_registry.txt` sha256=e60878276c0f3f5a — Registry Team (2024) Trial registry record for sleep extension doi:10.5555/selfcheck.2024.003
- `materials/word_pair_recall.txt` sha256=9939110bd6eeaf78 — Chen; Mei; Patel; Arjun (2023) Word-pair recall under controlled sleep schedules doi:10.5555/selfcheck.2023.002
