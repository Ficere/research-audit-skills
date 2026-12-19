# 交付前质量检查（quality_checklist）

## A. 协议先于筛选

- [ ] `question_breakdown.facets` ≥1（含同义词/缩写/拼写变体）、`subquestions` ≥1。
- [ ] `criteria.clauses` ≥2 且同时有 include 与 exclude；规则可判定、有优先级/硬约束；`conflict_policy` 已写。
- [ ] 输入已有查询原样保留（`source=input`）；自补查询标 `source=proposed` 且有 purpose；
      `databases` 与 `limits` 写明；未声称执行在线检索/命中数/检索日期。
- [ ] 概念覆盖检查已看：未覆盖的 facet 在 rationale/gaps 有说明。

## B. 筛选记录

- [ ] `screening` 覆盖全部输入记录，record_id 一一对应；无重复/未知。
- [ ] 题录 exclude 的 `ft_decision` 为空；题录 include 有 ft_decision。
- [ ] 每条 exclude 有原因码 + 理由；每条记录（有摘要时）有逐字 `ta_quote`；ft include 有 `ft_quote`。
- [ ] 无摘要 → maybe/`no_abstract`；无全文 → maybe 或 exclude + `no_fulltext`，不假装读完。
- [ ] 重复/预印本逐条筛选且合并计数；canonical 为正式发表版；合并组只做一次评价/证据。
- [ ] PRISMA 计数自洽（见 reference/protocol_and_search.md §4）；works_included 按合并组计。

## C. 质量评价与证据矩阵

- [ ] 输入有量表则采用输入量表；否则默认 6 维适配清单并在 instrument.note 声明非验证量表。
- [ ] 每个代表纳入研究：所有维度有 judgement（yes/partial/no/unclear）+ rationale；
      yes/partial 有逐字引文；no/unclear rationale 说明缺什么。
- [ ] 每个代表纳入研究 ≥1 条 evidence 行：design/population/intervention/comparator/outcomes/
      key_finding/limitations 全填（无对照写 not applicable，缺数据写 not reported）；
      `quote` 逐字支持 key_finding。
- [ ] 质量等级带入 evidence rows（appraisal_level）与 claims（appraisal_levels）。

## D. 综合、冲突、空白、建议

- [ ] 每条 claim（除 unknown+insufficient）有 ≥1 条纳入证据 + 逐字 quote + locator；subquestion 有效。
- [ ] 强度—措辞一致：weak/insufficient 无强词；inference 有 hedge 或明确证据；type 合理。
- [ ] `contradicting_evidence` 非空的 claim 有 conflict 引用它；冲突 ≥2 侧且各带逐字引文；
      未解决有 explanation/data_needed；已解释有 explanation。
- [ ] gaps ≥1：具体、kind 合理、what_would_fill 可执行、指向子问题。
- [ ] 有约束/场景/请求时：proposal.requested=true、summary 回答请求、每个 constraint 都有 status+rationale、
      assumptions/alternatives/impossible_or_unknown 齐全；无法满足不写 satisfied。
- [ ] limitations ≥1 具体条；报告含有限快照/未在线检索/无人工双筛声明。

## E. 文件与契约

- [ ] `result.json` 含 `case_id` + 全部 `output_contract` 字段且目标文件存在非空；
      未知字段生成指针文件。
- [ ] 输出全是文本（.json/.md/.csv/.txt），无二进制/符号链接；资源 ≤50 文件/500KB 每文件/2MB 总。
- [ ] 报告（report.md/audit_report.md）含全部章节；`synthesis.md` 每条论断带引文。
- [ ] 不在任何输出写平台分数/未发生的对照/凭证。

## F. 常见失败与修复（validation_report.errors）

| 报错 | 修复 |
|---|---|
| `missing screening entries for N record(s)` | 补齐 screening 项，保持 record_id 一致 |
| `ta_decision must be…` / `ft_decision must be…` | 按枚举改；题录 exclude 的 ft 必须留空 |
| `ta_quote is required` | 从摘要原样复制驱动判断的句子；无摘要用 `no_abstract` 并留空 |
| `ft_quote … not found verbatim` | 逐字复制来源/摘要句，或去掉改写 |
| `included study is missing an appraisal entry` | 给代表纳入记录填完整 appraisal（所有 domain） |
| `judgement must be in [...]` | 用 yes/partial/no/unclear |
| `domain DID judgement 'yes' requires a supporting quote` | 补逐字引文或改 unclear |
| `included study is missing at least one evidence matrix row` | 给该研究加 evidence 行并填全字段 |
| `record 'X' is not a representative included study` | evidence 用合并组 canonical 记录 |
| `claim Cx: needs >=1 grounded evidence item` | 加 evidence（含逐字 quote）或标 unknown+insufficient |
| `evidence[i]: quote not found verbatim` | 逐字复制；检查是否跨记录引用 |
| `wording is stronger than evidence strength` | 弱证据改措辞（may/suggest/提示/可能）或加强证据 |
| `has contradicting_evidence but no conflict item` | 加 conflict 并填 claim_id |
| `conflict X: needs >=2 sides` / side quote | 冲突至少两方，各带纳入记录+立场+逐字引文 |
| `gaps is empty` | 至少写 1 条具体空白 |
| `proposal.constraints_addressed missing constraint Cx` | 逐条回应输入约束 |
| `criteria.clauses must contain at least 2 clauses` | 写 ≥1 include + ≥1 exclude |

## G. 自检命令

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/slr_selfcheck     # 包自身：34 checks
python3 "$SKILL/scripts/build_slr.py" --work /app/work             # 门禁 + 构建
python3 "$SKILL/scripts/assemble_outputs.py" --input /input --work /app/work --output /app/output
```
