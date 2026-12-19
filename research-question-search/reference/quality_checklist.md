# 交付前质量核对表（quality checklist）

逐项确认后再交付；不满足就修 case/拆解/术语/计划/阈值后重跑，**不得手改校验输出**。

## A. 问题拆解与查询规划

- [ ] 问题被拆成 ≥3 个可检索子问题（含 core、methods、counter；问题含机制/比较/时间/风险线索时对应 facet 也在）。
- [ ] 每个子问题有 `facet`、`priority`（must/should）、`min_records`、`evidence_requirement`、`facet_terms`。
- [ ] 概念取自 case 或从问题自动提取，并在 `research_question.json`/`term_expansion.json` 明示来源与假设。
- [ ] 时间范围/设计/人群/结局等约束写进 `constraints`；未给出时写进 `assumptions`，不假装是题目要求。
- [ ] 每个概念有 canonical + 同义词/缩写/拼写/连字符变体；**rule 生成的变体 `verified=false`**；
      明显歧义缩写已删除或在 case lexicon 补全；`collisions` 已检查。
- [ ] case 的每个实际查询输入（`queries/...`）都在 `query_plan.json` 中 `provided=true`、`query_string` 未被改写，
      并映射到子问题（`declared`/`lexical`/`default_core`；未映射的已列出）。
- [ ] planned 查询覆盖每个子问题 × 至少 1 个库，含 Round 2 facet 查询与（有 known_papers 时）Round 3；
      总查询数 ≤ `max_queries`。

## B. 全记录筛选与证据

- [ ] `screening.json` 的记录数 = `records.json` 记录数 = `screening.csv` 行数 = `counts.total_records`。
- [ ] 每条记录有 `decision`、`decision_code`、`reasons`、`provenance[{file,pointer,...}]`，无静默丢弃。
- [ ] include/maybe 都有 `matched_terms`（或 `concept_hits`）、`subquestions`、`score`；exclude 有理由码。
- [ ] 重复导出已合并成一条，`duplicates[]` 有 `n_raw`、`merge_evidence`、全部命中（query/库/rank）；
      `flags` 含 `duplicate_exports`；样本量/样本数未因重复导出被放大。
- [ ] 同名不同文没有合并（`ambiguities`）。
- [ ] 撤稿记录 `exclude/retracted_record` 并在筛选表可审计；缺失摘要/元数据 → maybe/insufficient_metadata 或 exclude。
- [ ] input fixture 记录保留并标 `input_fixture`/`fixture=true`，未当作金标准。
- [ ] 每个子问题的 include/maybe 记录在 `evidence.json` 列出并带 locator；known paper 有检索状态。

## C. 覆盖、停止、冲突

- [ ] 每个子问题 `status`（covered/partially_covered/gap）与 `included/maybe` 计数和筛选表一致。
- [ ] `gaps`/`next_queries` 写出缺失概念、记录不足、缺少反证/所需设计。
- [ ] 查询绩效：每条 query 有 `unique_records`/`include/maybe/exclude`/`precision`/`produced_no_records`；
      每轮 `new_unique_records`/`marginal_yield`/`executed`；无命中查询未被删掉。
- [ ] 每个子问题有停止决策（枚举内）与理由；全局决策与 `human_review_required` 合理（有冲突/缺口时不能假装 stop）。
- [ ] 冲突：双方都有 `record_id`（存在于筛选表）、`title/year/stance/study_type/claim/locator`；`status=unresolved`、
      `auto_resolution` 含 none；`fixture` 透传；`what_would_resolve` 可执行；不替用户选边。
- [ ] case 提供的冲突/意见字段已进入 `conflicts.json` 并标 `case_provided`。

## D. 契约与复现

- [ ] `result.json` 含 `case_id` 与 `output_contract` 每个字段，每个字段指向的文件真实存在。
- [ ] `result.json.status` 诚实：`ok` 要求有 include 且所有 must 子问题 satisfied；无记录/无子问题 → `failed`；
      其余 `partial`（由 `assemble_outputs.py` 判定）。
- [ ] `search_report.md` 含：问题拆解、术语/查询计划、全记录筛选（include/maybe/exclude/重复/fixture）、
      子问题证据覆盖、冲突、停止/人工接管、限制与复现；含"总 N 条记录"且 N 与数据一致；含"缺口/限制/冲突/停止"。
- [ ] 同一输入重跑两次：`screening` 的 record_id/decision/score/subquestions、`coverage`、`conflicts` 一致。
- [ ] `outputs/` 仅文本（MD/JSON/CSV/PY），无 PNG/PDF/DOCX/pyc/符号链接；文件数 ≤50、单文件 ≤500KB、总计 ≤2MB。

## 常见误判（不要这样写）

| 误判 | 正确做法 |
|---|---|
| 把一轮关键词结果当"检索完了"，不给子问题与停止依据 | 先拆子问题，再按覆盖/边际收益/预算给停止或转人工决策 |
| 把同义词/缩写当成"验证过" | 规则生成标 `verified=false`，只有 case/lexicon 来源才是 verified |
| 重复导出当两篇独立研究计入覆盖 | 合并为一条记录、保留全部命中，重复簇写 merge_evidence |
| 只看标题命中就纳入/排除 | 用完整文本+概念覆盖+时间+设计+证据角色，include/maybe 写理由 |
| 冲突里挑一个"更权威"的结论 | 双方保留、标 unresolved、写 what_would_resolve，交人工 |
| input fixture 当金标准或删掉 | 保留并标 fixture，不参与正确性判断 |
| 没检索到就写"不存在" | 写"保留快照中未找到"，记缺口与下一轮查询 |
| 手改 status 让校验通过 | 修拆解/术语/阈值/输入，重跑全流程；校验器按实际结果判定 |
