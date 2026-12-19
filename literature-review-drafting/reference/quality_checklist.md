# 交付前质量检查（quality_checklist）

## A. 标准先于写作、筛选一致

- [ ] `criteria.clauses` ≥2 且同时有 include 与 exclude；规则可判定、有优先级/硬约束；
      `conflict_policy` 与 `application_order` 写明；输入已有标准时已保留并写明来源。
- [ ] `screening` 覆盖所有输入记录，record_id 一一对应；exclude 有条款/原因码；include 有逐字引文。
- [ ] 低相关排除、重复/预印本合并但逐条筛选、仅摘要/无摘要记录按边界规则处置（maybe 不进正文证据）。
- [ ] `criteria.json` 含输入原始标准/查询（若输入给出）；报告说明标准一致执行。

## B. 主题与证据表

- [ ] 主题 ≥2（纳入工作 ≥2 时）；名称是领域主题，不是 Background/Methods/Challenges/Future 等通用框架。
- [ ] 每个主题有 definition/inclusion_rule/boundary_note/member_records；成员均为纳入记录；
      所有纳入**工作**代表记录都被覆盖（themes.coverage.uncovered 为空）；共享成员已声明 overlaps_with。
- [ ] 每篇代表纳入工作 ≥1 行 evidence：字段全填（缺的 "not reported"，无对照 "not applicable"）、
      evidence_strength ∈ strong/moderate/weak、quote 逐字可定位、theme_id 与成员一致。
- [ ] 重复/预印本不单开 evidence 行（用 canonical 代表记录）；`screening.merge_groups` 留痕。

## C. 论断、段落、冲突、空白

- [ ] 每条 claim 是完整句；有 ≥1 条纳入证据+逐字 quote（unknown+insufficient 除外）；type/strength/stance 合法。
- [ ] 强度—措辞一致：weak/insufficient 无强词；CI 跨 0 不写“显著降低”；inference 有 hedge。
- [ ] 每条 claim 恰好属于一个段落；claim.theme_id = paragraph.theme_id；每个段落/章节非空。
- [ ] `contradicting_evidence` 非空 → 有 conflict 引用该 claim_id；冲突 ≥2 侧、各带纳入记录+立场+引文；
      未解决有 explanation/data_needed；已解释有 explanation。
- [ ] gaps ≥1 且具体（主题、kind、what_would_fill、evidence_ids），无套话。
- [ ] `draft_metadata.title/scope_statement/audience/limitations` 与顶层 `limitations` 齐全；
      声明有限快照/未在线检索/未人工双筛。

## D. 草稿与文件

- [ ] `draft.md` 中每句都有 `[record_id]` 引用键（或明确标 unknown/insufficient）；弱证据/分歧标注；
      冲突/空白/局限节齐全；论断—证据对照表存在。
- [ ] `report.md`/`audit_report.md` 含标准、筛选表、主题表、证据表、段落映射、草稿全文、复跑、声明。
- [ ] `result.json` 含 `case_id` + 全部 `output_contract` 字段且目标文件存在非空；未知字段有指针文件。
- [ ] 输出全文本（.json/.md/.csv/.txt）、无二进制/符号链接；不在输出写平台分数/未发生对照/凭证。

## E. 常见失败与修复（validation_report.errors）

| 报错 | 修复 |
|---|---|
| `missing screening entries` | 补齐 screening 项 |
| `include requires a verbatim quote` | 复制摘要逐字句；无摘要/文本改 maybe + no_abstract/no_fulltext |
| `exclude requires at least one reason code` | 加条款 id 或词表 code |
| `generic framework label` | 主题改领域具体名称（不是 Background/Methods/Challenges/Future/背景/方法/挑战/展望） |
| `themes must contain at least 2 induced themes` | 按方法/对象/结论分歧拆出 ≥2 个主题 |
| `included work 'X' is not assigned to any theme` | 把该代表记录加入某主题 member_records |
| `themes T1 and T2 share records` | 至少一侧加 overlaps_with，或调整成员 |
| `is not a representative included study` | evidence 行用 canonical 代表记录，不放重复记录 |
| `'design' is required` 等 | 填全 evidence 字段（缺的写 not reported / not applicable） |
| `evidence_strength must be in [...]` | 用 strong/moderate/weak |
| `theme 'T' does not list this record` | 把记录加入该主题成员，或改 theme_id |
| `claim Cx: needs >=1 grounded evidence` | 加 evidence 或改 unknown+insufficient |
| `quote not found verbatim` | 逐字复制；检查是否跨记录引用 |
| `wording is stronger than evidence strength` | 改写为可能/提示/suggest，或提高证据强度（需有据） |
| `claim Cx: not listed in paragraph` / `listed in 2 paragraphs` | 调整 paragraphs.claim_ids 使每条恰好一次 |
| `claim Cx: theme_id ... differs from paragraph` | 统一 claim/paragraph/section 的 theme |
| `has contradicting_evidence but no conflict item` | 建 conflict 并填 claim_id |
| `conflict X: needs >=2 sides` / side quote | 补足双方与逐字引文 |
| `gaps is empty` / `gap must be specific` | 写具体空白与 what_would_fill |
| `draft_metadata.title required` / `scope_statement` | 补标题与范围声明 |
| `limitations must contain...` | 补具体局限 |

## F. 自检命令

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/lr_selfcheck     # 包自身：35 checks
python3 "$SKILL/scripts/build_lr.py" --work /app/work
python3 "$SKILL/scripts/assemble_outputs.py" --input /input --work /app/work --output /app/output
```
