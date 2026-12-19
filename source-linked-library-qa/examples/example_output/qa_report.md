# 科研知识库问答报告（带来源引用与回链） — SYN-LIBQA-01

- 生成时间：2026-12-19T00:48:56Z
- 状态：**partial**（`ok`=所有问题 answered 且无不可读/提取失败；`partial`=有问题待定/不可读/缺失；`failed`=无回答）
- 问题数：5；回答状态：{"answered": 3, "not_in_library": 1, "unreadable": 1}
- 引用总数：8；索引块：30；不可读/受限文件：1

## 1. 资料库清单与版本关系

| doc | 文件 | 标题 | 版本 | 状态 | 可读 | sha256(16) | 别名/重复 |
|---|---|---|---|---|---|---|---|
| D01 | case.json | case | unspecified | unknown | 是 | 29612cadbeb5953a | [] |
| D06 | library/README_library.md | Screening library README | v1 | current | 是 | 31fe3674b82e84c9 | [] |
| D04 | library/embargo_summary.md | Embargoed summary | v1 | restricted | 否 | ce0707aadca03dd8 | ["embargo"] |
| D05 | library/label_schema.csv | Screening label schema | v1 | current | 是 | df3c1c5c5ff67189 | ["label schema"] |
| D07 | library/old_copy_protocol_v2.md | Screening Protocol v2 (old copy) | v2 | current | 是 | 2fdc498fcc0b504f | [] dup→library/screening_protocol_v2.md |
| D01 | library/screening_protocol_v1.md | Screening Protocol v1 | v1 | superseded | 是 | 15d1df21e9c9cbb6 | ["SOP-old"] |
| D02 | library/screening_protocol_v2.md | Screening Protocol v2 | v2 | current | 是 | 2fdc498fcc0b504f | ["SOP", "screening SOP"] |
| D03 | library/screening_protocol_v3_draft.md | Screening Protocol v3 (draft) | v3-draft | draft | 是 | 26b565acc6794847 | ["SOP-draft"] |
| D09 | metadata/library_metadata.json | { | unspecified | unknown | 是 | b0a6ecf5cdd8a2f9 | [] |
| D08 | notes/admin_version_notes.md | Administrative version notes | v1 | current | 是 | 01f518f7bc4e34db | ["version notes"] |
| D11 | task.md | task | unspecified | unknown | 是 | 76f223ce514d4dc1 | [] |

### 版本图（每个 logical group 的版本与当前候选）

| logical_id | 版本 | 当前候选 | 确认当前? |
|---|---|---|---|
| admin_version_notes | [["notes/admin_version_notes.md", "v1", "current"]] | ["notes/admin_version_notes.md"] | 是 |
| embargo_summary | [["library/embargo_summary.md", "v1", "restricted"]] | [] | 否（推断/待核实） |
| label_schema | [["library/label_schema.csv", "v1", "current"]] | ["library/label_schema.csv"] | 是 |
| library_readme | [["library/README_library.md", "v1", "current"]] | ["library/README_library.md"] | 是 |
| screening_protocol | [["library/old_copy_protocol_v2.md", "v2", "current"], ["library/screening_protocol_v1.md", "v1", "superseded"], ["library/screening_protocol_v2.md", "v2", "current"], ["library/screening_protocol_v3_draft.md", "v3-draft", "draft"]] | ["library/screening_protocol_v2.md"] | 是 |

### 别名解析

| 别名 | 目标文件 | doc_ids | 目标状态 |
|---|---|---|---|
| SOP-1 | ["screening_protocol_v2.md"] | ["D02"] |  |

### 行政版本备注（原文行定位）

| 文件 | 行 | 内容 |
|---|---|---|
| notes/admin_version_notes.md | 3 | - screening_protocol_v1.md was superseded by screening_protocol_v2.md on 2025-03-10. |
| notes/admin_version_notes.md | 4 | - screening_protocol_v2.md is the current authoritative SOP (threshold recall@20 >= 0.70). |
| notes/admin_version_notes.md | 5 | - screening_protocol_v3_draft.md is a draft and is not approved for use; its numbers are provisional. |
| notes/admin_version_notes.md | 6 | - alias: SOP-1 -> screening_protocol_v2.md |
| notes/admin_version_notes.md | 7 | - restricted: embargo_summary.md is under embargo; do not cite its content. |

### 权限/不可读/提取问题

| 文件 | 问题 | 原因 |
|---|---|---|
| library/embargo_summary.md | unreadable_or_restricted | metadata declares restricted access (restricted) |

## 2. 检索记录

| 问题 | 查询 | 当前版限定 | 命中数 | Top-3 locator(version_status) |
|---|---|---|---|---|
| Q1 | What is the current screening threshold for recall@20, and who approves it? | True | 8 | [["notes/admin_version_notes.md#b0002", "current"], ["library/screening_protocol_v2.md#b0004", "current"], ["library/old_copy_protocol_v2.md#b0004", "current"]] |
| Q2 | What was the screening threshold in version 1 of the screening protocol, and who approved it then? | False | 8 | [["notes/admin_version_notes.md#b0002", "current"], ["library/README_library.md#b0002", "current"], ["library/screening_protocol_v1.md#b0001", "superseded"]] |
| Q3 | Who is the data steward for the label schema, and what is the retention period for raw screening labels? | False | 8 | [["library/screening_protocol_v1.md#b0006", "superseded"], ["library/README_library.md#b0002", "current"], ["notes/admin_version_notes.md#b0002", "current"]] |
| Q4 | What does the embargoed summary say about the number of abstracts? | False | 8 | [["library/README_library.md#b0002", "current"], ["library/label_schema.csv#b0001", "current"], ["library/screening_protocol_v1.md#b0006", "superseded"]] |
| Q5 | Which version of the screening protocol is current, and what does the administrative note say about the v3 draft? | True | 8 | [["notes/admin_version_notes.md#b0002", "current"], ["notes/admin_version_notes.md#b0001", "current"], ["library/README_library.md#b0002", "current"]] |

## 3. 逐题回答（每个论断带引用与原文）

### Q1 — What is the current screening threshold for recall@20, and who approves it?

- 状态：**answered**
- 回答：The current (v2) screening protocol requires recall@20 >= 0.70 on the held-out calibration set; threshold approval requires sign-off from the evidence synthesis committee.

- 论断 `A1`（direct）：The current screening protocol requires recall@20 >= 0.70 on the held-out calibration set.
  - 引用 `library/screening_protocol_v2.md` v`v2` [current] `library/screening_protocol_v2.md#b0004`：> Stage-2 screening must achieve recall@20 >= 0.70 on the held-out calibration set
before the protocol is used for production screening.
- 论断 `A2`（direct）：Threshold approval requires sign-off from the evidence synthesis committee.
  - 引用 `library/screening_protocol_v2.md` v`v2` [current] `library/screening_protocol_v2.md#b0006`：> Approval of the screening threshold requires sign-off from the evidence
synthesis committee. Escalation of unresolved screening disagreements goes to
the chief editor.
- 版本依据：{"used_doc_ids": ["D02"], "why_current": "metadata marks v2 status=current; admin version notes call v2 the current authoritative SOP", "locator": "notes/admin_version_notes.md#b0002"}

### Q2 — What was the screening threshold in version 1 of the screening protocol, and who approved it then?

- 状态：**answered**
- 回答：Version 1 (superseded) required recall@20 >= 0.60 on the held-out calibration set, with approval by the literature review lead.

- 论断 `A3`（direct）：Version 1 required recall@20 >= 0.60 on the held-out calibration set.
  - 引用 `library/screening_protocol_v1.md` v`v1` [superseded] `library/screening_protocol_v1.md#b0004`（历史语境）：> Stage-2 screening must achieve recall@20 >= 0.60 on the held-out calibration set.
- 论断 `A4`（direct）：Version 1 threshold approval required sign-off from the literature review lead.
  - 引用 `library/screening_protocol_v1.md` v`v1` [superseded] `library/screening_protocol_v1.md#b0006`（历史语境）：> Approval of the screening threshold requires sign-off from the literature review
lead. Escalation of unresolved screening disagreements goes to the data steward.
- 版本依据：{"used_doc_ids": ["D01"], "why_current": "historical question: v1 is superseded by v2 (metadata superseded_by and admin notes)", "locator": "notes/admin_version_notes.md#b0002"}

### Q3 — Who is the data steward for the label schema, and what is the retention period for raw screening labels?

- 状态：**not_in_library**
- 回答：The provided library does not state who the data steward for the label schema is, nor a retention period for raw screening labels.

- 缺失/无法判断：["No document names a data steward for the label schema (label_schema.csv only defines fields: include, exclude, stage).", "No retention period for raw screening labels appears in the provided library."]
- 已查/尝试：["data steward label schema", "retention period raw screening labels", "raw label retention"]

### Q4 — What does the embargoed summary say about the number of abstracts?

- 状态：**unreadable**
- 回答：library/embargo_summary.md is declared restricted/embargoed, so its content cannot be read or cited; the number of abstracts cannot be reported from the provided library.

- 缺失/无法判断：["library/embargo_summary.md is declared restricted (embargoed) in metadata and admin version notes; it was not indexed and its content may not be cited."]
- 已查/尝试：["embargoed summary number of abstracts", "embargo abstracts count"]

### Q5 — Which version of the screening protocol is current, and what does the administrative note say about the v3 draft?

- 状态：**answered**
- 回答：Version 2 is the current authoritative screening SOP; the v3 draft is not approved for use and its numbers are provisional; its 0.80 threshold conflicts with the current 0.70 threshold and is retained only as draft context.

- 论断 `A5`（direct）：Version 2 is the current authoritative screening SOP.
  - 引用 `library/screening_protocol_v2.md` v`v2` [current] `library/screening_protocol_v2.md#b0002`：> Status: current authoritative standard operating procedure (SOP), approved 2025-03-10.
  - 引用 `notes/admin_version_notes.md` v`v1` [current] `notes/admin_version_notes.md#b0002`：> - screening_protocol_v1.md was superseded by screening_protocol_v2.md on 2025-03-10.
- screening_protocol_v2.md is the current authoritative SOP (threshold recall@20 >= 0.70).
- screening_protocol_v3_draft.md is a draft and is not approved for use; its numbers are provisional.
- alias: SOP-1 -> screening_protocol_v2.md
- restricted: embargo_summary.md is under embargo; do not cite its content.
- old_copy_protocol_v2.md is a byte-identical duplicate of screening_protocol_v2.md.
- 论断 `A6`（direct）：The v3 draft is not approved for use and its numbers are provisional.
  - 引用 `notes/admin_version_notes.md` v`v1` [current] `notes/admin_version_notes.md#b0002`：> - screening_protocol_v1.md was superseded by screening_protocol_v2.md on 2025-03-10.
- screening_protocol_v2.md is the current authoritative SOP (threshold recall@20 >= 0.70).
- screening_protocol_v3_draft.md is a draft and is not approved for use; its numbers are provisional.
- alias: SOP-1 -> screening_protocol_v2.md
- restricted: embargo_summary.md is under embargo; do not cite its content.
- old_copy_protocol_v2.md is a byte-identical duplicate of screening_protocol_v2.md.
  - 引用 `library/screening_protocol_v3_draft.md` v`v3-draft` [draft] `library/screening_protocol_v3_draft.md#b0002`（历史语境）：> Status: draft, not approved for use. Numbers below are provisional.
- 版本依据：{"used_doc_ids": ["D02"], "why_current": "metadata status=current; admin version notes authoritative", "locator": "notes/admin_version_notes.md#b0002"}
- 版本冲突说明：v3 draft (0.80, provisional) is not approved; v2 (0.70) governs current use. v3 is cited only as draft/historical context and kept in the version graph.

## 4. 冲突与不确定性

| 问题 | 冲突 | 处置 | 引用/定位 |
|---|---|---|---|
| Q5 | The v3 draft threshold (recall@20 >= 0.80, provisional) conflicts with the current v2 threshold (recall@20 >= 0.70); metadata marks v3 as draft and the admin notes say it is not approved for use. | source_preferred | ["library/screening_protocol_v2.md#b0004", "library/screening_protocol_v3_draft.md#b0004", "notes/admin_version_notes.md#b0002"] |

- 不确定性：No document states a data steward for the label schema or a retention period for raw screening labels.
- 不确定性：library/embargo_summary.md is restricted; its content (including the number of abstracts) was not read.
- 不确定性：Version status relies on metadata and admin notes; filenames alone are not treated as authoritative.
- 限制：Only the provided synthetic library was indexed; restricted content was excluded from the index.
- 限制：Synthetic self-check case; not an organizer case and not a benchmark answer.
- 回答只使用 `/input` 资料库中可读、已索引的文件；不可读/受限文件不会被当作证据，只在缺失项中说明。
- 版本判断以元数据与行政版本备注为准；仅文件名推断的版本状态在清单中标注，不作为唯一依据。

## 5. 恢复与索引操作记录

- 操作总数：16；按类型：{"alias_resolve": 1, "classify": 6, "copy_mirror": 7, "dedupe": 1, "skip_unreadable": 1}；按结果：{"ok": 15, "skipped": 1}
- 恢复目录布局：`{"current": "recovered/current/<logical_id>/<file>", "superseded": "recovered/superseded/<logical_id>/<file>", "drafts": "recovered/drafts/<logical_id>/<file>", "archived": "recovered/archived/<logical_id>/<file>", "duplicates": "recovered/duplicates/<logical_id>/<file>", "unclassified": "recovered/unclassified/<logical_id>/<file>"}`
- 别名文件：`/Users/dp/Coding/Arena/batch/harbor_sweep/challenge-80dd5ddc/work/selfcheck/recovered/aliases.json`

| op | 对象 | 说明 | 结果 | 证据 |
|---|---|---|---|---|
| copy_mirror | library/README_library.md | copied to recovered/library/library/README_library.md | ok | sha256:31fe3674b82e84c9118bd6cd28877ef0b4a3d28412c09559c1eadf797f4cda56 |
| classify | library/README_library.md | status=current -> recovered/current/library_readme/README_library.md | ok | metadata |
| skip_unreadable | library/embargo_summary.md | metadata declares restricted access (restricted) | skipped | library_inventory.json#issues |
| copy_mirror | library/label_schema.csv | copied to recovered/library/library/label_schema.csv | ok | sha256:df3c1c5c5ff67189dd61c94ff3f50f3e981772e0e06c0a3e14128897320202a6 |
| classify | library/label_schema.csv | status=current -> recovered/current/label_schema/label_schema.csv | ok | metadata |
| copy_mirror | library/old_copy_protocol_v2.md | copied to recovered/library/library/old_copy_protocol_v2.md | ok | sha256:2fdc498fcc0b504f031df7780a1b1867bf7da113535a315daed577f41b52996d |
| classify | library/old_copy_protocol_v2.md | status=current -> recovered/duplicates/screening_protocol/old_copy_protocol_v2.md | ok | metadata |
| dedupe | library/old_copy_protocol_v2.md | duplicate of library/screening_protocol_v2.md (same sha256); kept canonical copy only in current/superseded buckets | ok | sha256:2fdc498fcc0b504f031df7780a1b1867bf7da113535a315daed577f41b52996d |
| copy_mirror | library/screening_protocol_v1.md | copied to recovered/library/library/screening_protocol_v1.md | ok | sha256:15d1df21e9c9cbb6c57e318b97efbf3b85d7de9ddbfd81c4ffd74908750837b2 |
| classify | library/screening_protocol_v1.md | status=superseded -> recovered/superseded/screening_protocol/screening_protocol_v1.md | ok | metadata |
| copy_mirror | library/screening_protocol_v2.md | copied to recovered/library/library/screening_protocol_v2.md | ok | sha256:2fdc498fcc0b504f031df7780a1b1867bf7da113535a315daed577f41b52996d |
| classify | library/screening_protocol_v2.md | status=current -> recovered/current/screening_protocol/screening_protocol_v2.md | ok | metadata |
| copy_mirror | library/screening_protocol_v3_draft.md | copied to recovered/library/library/screening_protocol_v3_draft.md | ok | sha256:26b565acc6794847c806babe5a44dfdd30dbff2fff9913417ce429b46dd2d745 |
| classify | library/screening_protocol_v3_draft.md | status=draft -> recovered/drafts/screening_protocol/screening_protocol_v3_draft.md | ok | metadata |
| copy_mirror | notes/admin_version_notes.md | copied to recovered/library/notes/admin_version_notes.md | ok | sha256:01f518f7bc4e34dbef3459b12dfbab7c31cdd9fc24c70a7a0543e84d78fc7a65 |
| alias_resolve | SOP-1 | alias -> ['screening_protocol_v2.md'] (doc_ids=['D02'], status=[]) | ok | library_inventory.json#alias_map |

## 6. 复跑

```bash
python3 /skills/weekly-skill/scripts/probe_env.py --work /app/work --input /input
python3 /skills/weekly-skill/scripts/discover_input.py --work /app/work --input /input
python3 /skills/weekly-skill/scripts/inventory_library.py --work /app/work --input /input
python3 /skills/weekly-skill/scripts/recover_library.py --work /app/work --input /input
python3 /skills/weekly-skill/scripts/build_index.py --work /app/work --input /input
python3 /skills/weekly-skill/scripts/search_library.py --work /app/work --input /input
# 读 search_results.json / index.json → 写 work/answers.json
python3 /skills/weekly-skill/scripts/verify_answers.py --work /app/work --input /input
python3 /skills/weekly-skill/scripts/assemble_outputs.py --work /app/work --input /input --output /app/output
```

每条引用可按 `locator`（`文件#块号`/`文件#p页`）回到 `index.json` 中的原始块，按 `doc_id` 回到 `inventory.json` 与 `version_graph.json`，按问题回到 `search_log.json` 的检索记录。
