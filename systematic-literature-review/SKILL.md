---
name: systematic-literature-review
description: 可复核的系统性文献综述流程：把研究问题拆成概念要素与子问题，先写定检索式与纳排条款，再对全部题录做「题录→全文」两轮筛选并保留逐条排除理由与逐字引文，对纳入研究做维度化质量评价，抽取可比较的证据矩阵，综合出每条论断都回链到证据的综合结论，并列呈现冲突证据、把研究空白落到证据缺口；在给定约束/场景下给出有界建议并逐条说明约束满足情况。适用于「做系统综述」「系统检索与纳排」「质量评价/偏倚风险」「证据综合/写综述结论」「这个场景下能不能做 meta 分析/给有界建议」等请求；输出 protocol、search_strategy、screening、prisma、quality_appraisal、evidence_matrix、claims、synthesis、conflicts、gaps、bounded_proposal、report 与符合 output_contract 的 result.json。
---

# 系统性文献综述：综合证据，也说明边界

把固定研究问题走成一条**别人可以沿着复核的流程**：问题拆解 → 搜索协议（检索式、库/字段/
限制，保留真实查询输入、提案明确标注）→ 先写定纳排条款 → 全量两轮筛选（题录→全文）与逐条
理由 → 纳入研究的质量评价 → 证据矩阵 → 每条论断回链证据的综合 → 冲突并列、研究空白落点、
给定约束下的有界建议。证据只认输入快照；每一句判断都能回到原文逐字引文；不编造检索命中、
人工筛选或效应量。

## 何时使用

- 「帮我做一篇系统综述 / 系统检索 / 纳排 / 质量评价 / 证据综合」「按 PICO 拆问题并写检索式」
  「逐条筛选这些文献并给出排除理由」「评价纳入研究的质量」「写有证据回链的综述结论并指出冲突
  与空白」「在预算/时间/无法在线检索/没有第二评审等约束下给有界建议」。
- 输入：`/input/case.json`（研究问题、可能已有的查询/结果、题目-摘要、纳入标准/量表、约束/
  场景与 proposal 请求、`output_contract`）与 `/input/task.md`、`/input` 下材料（题录、全文、
  协议、量表等）。
- 输出（默认 `/app/output`）：`protocol.json`、`search_strategy.json`、`screening.json/csv`、
  `prisma.json/csv`、`quality_appraisal.json/csv`、`evidence_matrix.json/csv`、`claims.json/csv`、
  `synthesis.json/md`、`conflicts.json`、`gaps.json`、`bounded_proposal.json`、`uncertainty.json`、
  `audit_report.md`、`report.md`、`result.json`（并满足案例 `output_contract` 字段）。

**不适用**：单篇文献精读/翻译、论文润色、代替学术审查做事实与方法核验；不做在线数据库抓取
（本 Skill 只基于输入快照；提案式检索式会标 `source=proposed`，不声称已执行或给出命中数）。

## 不可违反的规则

1. **先规则、后筛选**：`criteria.clauses`（含条款 id、类型、可判定规则、优先级）先于 `screening`
   写定；筛选的 `reason_codes` 必须用条款 id 或词表 code；排除理由不得在筛选途中被放宽。
2. **全量、两轮、逐条**：每条输入记录都要有 `screening` 条目；题录阶段 `ta_decision` 为
   include/maybe/exclude；题录 include 必须做全文阶段 `ft_decision`（include/maybe/exclude）；
   排除必须有理由+原因码；每条题录判断给出摘要引文（无摘要则 `no_abstract`）。
3. **逐字引文 + 定位**：筛选、质量评价、证据矩阵、论断、冲突各侧的引文必须逐字出现在该记录的
   标题/摘要/供给全文或链接来源块（校验做规范化匹配）；尽量给 `文件#bNNNN` 定位器。
4. **只认输入**：查询、标准、量表、约束、记录都来自输入；输入没给的不要编造。输入已有的
   `query` 必须原样保留（`source=input`）；自己补的检索式标 `source=proposed` 并写意图。
   不声称执行了在线检索/拥有全局召回/有第二评审，除非输入/任务明确提供。
5. **质量评价不是一句“质量较高”**：对每个纳入研究逐维度给 `yes/partial/no/unclear` + 依据 +
   引文（yes/partial 必须有引文；no/unclear 也要 rationale）；总体等级由加权规则算出；等级带入
   证据矩阵与结论措辞。
6. **每条论断回链**：`claims` 的每条（除 type=unknown & strength=insufficient）至少 1 条
   `evidence`：纳入记录 + 逐字 quote + locator；`type` 区分 fact/inference/unknown；
   `strength` 与措辞一致——weak/insufficient 不得用 proves/demonstrates/证明/证实 等强断言。
7. **冲突并列、空白有据**：结论相反/方法互斥的纳入研究在 `conflicts` 并列给出 ≥2 侧（各带
   引文）与未解决原因/所需数据；有 `contradicting_evidence` 的论断必须有对应 conflict；
   研究空白至少 1 条，写明子问题、缺口类型与“什么能填补”，不写套话。
8. **约束逐条回应**：输入给了 constraints/scenario/proposal_request 时，`proposal` 必须给出
   限定在证据与约束内的建议，并逐条 `constraints_addressed`（status ∈ satisfied/partial/
   not_feasible/unknown + rationale）；做不到的写 `impossible_or_unknown`，不夸大。
9. **去重/版本合并**：相同 DOI/arXiv/PMID 或标题+作者/年份相容的记录合并为一篇工作参与计数；
   但**所有记录仍逐条筛选**；重复导出不重复计数、也不重复做质量评价/证据行（用 canonical）。
10. **诚实状态**：有限快照、未在线检索、无人工双筛；`status` 实情填写（无纳入 → partial）；
    缺摘要/缺全文/缺元数据分别写明；材料读不了就说明，不补造。

## 默认原因码与评价量表（输入另有规定时以输入为准）

**原因码**（筛选）：`wrong_population`、`wrong_intervention`、`wrong_design`、`wrong_outcome`、
`wrong_setting`、`out_of_scope`、`not_primary`、`duplicate`、`no_fulltext`、`language`、`date`、
`abstract_only_unverifiable`、`no_abstract`、`other`、`in_scope`、`included_via_ft`、`conflict`、
`superseded_version`、`not_retrieved`、`no_outcome`、`wrong_comparator`（也可直接用条款 id）。

**默认 6 维质量量表**（适配通用清单，非已验证量表；输入提供了量表/质量字段就改用输入的量表，
把维度 id/问题填进 `appraisal_scale`）：
D1 问题与纳排清晰度；D2 设计恰当性；D3 抽样与数据来源；D4 测量与结局效度；D5 分析与偏倚控制；
D6 局限与可复现。判定 `yes=2, partial=1, no=0, unclear=0`；`overall = Σ(weight·value) /
(2·Σweight)`；`high ≥ 0.75`、`moderate ≥ 0.5`、否则 `low`。每维写 rationale + 引文（yes/partial
必填）。输入的 quality/risk-of-bias 工具优先，并在 `protocol.appraisal_plan` 写明名称与规则。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`（研究问题、查询/记录、标准/量表、约束/场景、`output_contract`）、`/input/task.md`、`/input` 材料 |
| 工作目录 | `/app/work`（`analysis.json` 保存全部结构化判断；校验/运行说明） |
| 输出目录 | `/app/output`（最终交付；全部文本 `.json/.md/.csv/.txt`） |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先交付完整可复核结果再改进 |
| 资源限制 | 文本文件 ≤50 个、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本只用 Python 3 标准库 |
| 输出 | 见上；`result.json` 必含 `case_id` + `output_contract` 每个字段（值为输出目录内相对路径） |
| 状态 | `ok`（≥1 纳入）/ `partial`（无纳入或材料不可读）；`run_notes.json`/`work` 留痕 |

脚本只用 Python 3 标准库；PDF 优先 `pdftotext`，其次 PyMuPDF/pdfplumber/pypdf；解析失败的文件
记入 inventory，不编内容（可用运行时 PDF 工具转文本后重跑 `extract_sources.py`）。

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"       # 可选
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

读 `work/schema_report.md`、`work/input_model.json`、`work/criteria.json`、`work/queries.json`、
`work/constraints.json`、`work/contract.json`：确认 case_id、研究问题、记录数、输入已有标准/量表、
实际查询（必须保留）、约束/场景/建议请求、`output_contract` 字段与目标文件名。
**task.md 另有要求（特定输出/量表/字段）时以 task.md + case.json 为准，并在 protocol 中写明来源。**

### Step 1 — 抽取来源文本与定位

```bash
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
```

得到 `work/source_text.json`（`文件#bNNNN` 块）与 `work/source_inventory.md`，记录哪些研究有全文、
哪些只有摘要。PDF 未被提取且有运行时工具时，转成 txt 后再跑或用读取工具核对原文。

### Step 2 — 生成工作清单与 `analysis.json` 模板

```bash
python3 "$SKILL/scripts/make_analysis.py" --work "$W"
```

读 `work/worklist.md`（逐条 record card：元数据、输入标准/查询/约束、摘要、链接来源块摘录）。
`work/analysis.json` 是空结构化模板（不是答案）：包含 `question_breakdown`、`criteria`、`search`、
`appraisal_scale`、`screening`（每条记录一项，保持 record_id）、`appraisal`、`evidence`、`claims`、
`conflicts`、`gaps`、`proposal`、`limitations`。

### Step 3 — 填写 `work/analysis.json`（逐节，可按文件分步编辑）

1. **question_breakdown**：`facets`（概念要素 id/name/terms，含同义词/缩写/拼写变体）；
   `subquestions`（可判定子问题 Q1…，保留原问题为 Q1 或在其下拆分）。`original_question` 用输入原文。
2. **criteria**：≥1 include + ≥1 exclude 条款；每条 `{id, type, rule, operationalisation, priority,
   hard}`；`conflict_policy` 写条款优先级与冲突处理（硬排除优先/含糊留 maybe 等）。
3. **search**：`databases`（库名、为何选、字段、限制；`status` 写 supplied/recommended）；
   `queries`（输入已有查询**不用重抄**，脚本自动并入并标 `source=input`；你补的写
   `{query_id, database, query, purpose, source:"proposed"}`，并写清意图/布尔逻辑/同义词/受控词）；
   `limits`（time/language/publication_types/note）；`concept_coverage` 可留空由脚本算；
   `rationale` 说明构式思路与未覆盖点。
4. **appraisal_scale**：输入有量表就用输入的维度/阈值，`name` 注明来源；没有则保留默认 6 维适配
   清单并保持 `note` 的非验证量表声明。
5. **screening**（每条记录一项）：
   - `ta_decision` include/maybe/exclude；`ta_reason` 具体句；`ta_reason_codes`（条款 id/词表）；
     `ta_quote` 摘要逐字句（无摘要留空 + `no_abstract`）。
   - 题录 exclude → `ft_decision=""`。题录 include → `ft_decision` include/maybe/exclude，
     `ft_reason` 具体句，排除给 `ft_reason_codes`；全文 include 必须给 `ft_quote`。
   - 无全文可用：`ft_decision="maybe"` + `no_fulltext`（保留人工）或 `exclude` + `no_fulltext`；
     不得声称读过全文。
   - ensure 每条记录都保留；重复/预印本也判断（内容相同，用 `duplicate`）；最终是否纳入以
     `final_decision`（脚本按 ft 覆盖 ta）为准。
6. **appraisal**：只对**最终纳入且为代表记录**的研究填写（合并组的 canonical；模板里其他记录
   留空即可）；每个 domain `{judgement, rationale, quote, locator}`；yes/partial 必须有引文；
   总体等级由脚本算，可写 `overall_note`。
7. **evidence**：每个代表纳入研究 ≥1 行（可按发现多行）：`record_id`、`design`、`population`、
   `intervention`、`comparator`（无对照写 "not applicable"）、`outcomes`、`key_finding`、
   `limitations`、`quote`（逐字）、`locator`。字段都填，缺的写 "not reported"。
8. **claims**：每条 `{claim_id, subquestion, type, strength, stance, claim, evidence:[{record_id,
   quote, locator}], contradicting_evidence:[...]}`；claim 是完整陈述句，引用纳入研究原文；
   措辞随 strength（weak/insufficient 用 may/suggest/提示/可能）；fact/inference/unknown 分清；
   `contradicting_evidence` 里有反证 → 必须建 conflict 并引用 `claim_id`。
9. **conflicts**：每条 `{conflict_id, claim_id, description, sides:[{record_id, position, quote}],
   unresolved, explanation, data_needed}`；≥2 侧、各带逐字引文；未解决写清原因/所需数据。
10. **gaps**：至少 1 条 `{gap_id, subquestion, gap, kind, what_would_fill, evidence_ids}`；不写
    套话；kind ∈ no_studies/indirect_only/method_limited/population_missing/inconsistent/
    measurement_gap/other。
11. **proposal**：有约束/场景/请求时，`requested=true`，`summary` 写在约束下的有界建议，
    `constraints_addressed` 覆盖每个 `constraint_id`（`status` + `rationale`），并写 `assumptions`、
    `alternatives`、`impossible_or_unknown`。
12. **limitations**：至少 1 条具体局限（>=8 字）。

> 高效做法：先读完全部卡片的 `screening` 再写 `claims`，确保引文都在卡片文本里；可用
> `python3 -c` 或编辑工具按节增量写入 `analysis.json`（不要另建分叉文件）。

### Step 4 — 校验与构建（硬门禁）

```bash
python3 "$SKILL/scripts/build_slr.py" --work "$W"
echo "exit=$?"
```

失败时读 `work/validation_report.json` 的 `errors`（带 JSON 路径）逐条修 `analysis.json` 再跑：
常见为漏记录、引文不逐字、include 缺全文决定/评价/证据、claims 无证据、冲突缺侧或未引用、
gaps 为空、约束未逐条回应、weak 措辞过强、条款不足 2 条或缺少 include/exclude。
通过后在 `work/` 生成全部结构（protocol/search_strategy/screening/prisma/quality_appraisal/
evidence_matrix/claims/synthesis/conflicts/gaps/bounded_proposal/uncertainty）。

**复核**：读 `work/prisma.json` 计数是否合理；`synthesis.json` 的每条论断是否真的有引文；冲突是否
并列而非被抹平；门槛以外的人为判断（如 maybe 偏多、评价过低）改 `analysis.json` 重跑（确定性）。

### Step 5 — 组装最终输出（含 output_contract 映射）

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

再次门禁并写入 `$O`：`protocol.json`、`search_strategy.json`、`screening.json/csv`、
`prisma.json/csv`、`quality_appraisal.json/csv`、`evidence_matrix.json/csv`、`claims.json/csv`、
`synthesis.json`、`synthesis.md`、`conflicts.json`、`gaps.json`、`bounded_proposal.json`、
`uncertainty.json`、`audit_report.md`、`report.md`、`result.json`；未知 contract 字段生成非空
指针文件并列在 `result.output_contract_fields`。

### Step 6 — 交付前自检

```bash
python3 - <<'PY'
import json, os
r = json.load(open('/app/output/result.json'))
assert r.get('case_id')
contract = json.load(open('/app/work/contract.json'))['items']
for c in contract:
    f = c['field']
    assert f in r and os.path.getsize(os.path.join('/app/output', r[f])) > 0, f
print('CONTRACT CHECK PASS', len(contract))
PY
ls -l "$O"
```

确认 `report.md` 含：问题拆解、检索式与来源标记、纳排条款、PRISMA 计数、逐条筛选理由、质量评价表、
证据矩阵、回链综合、冲突、空白、有界建议/约束回应、局限与复跑。**不要**把平台分数或未做的对照
写成已完成；**不要**声称做过在线检索/人工双筛/真实效应量合并。

## 异常处理

| 情况 | 处置 |
|---|---|
| 记录为空 / 无记录数组 | `screening` 为空、PRISMA 全 0、`status=partial`、报告说明输入无记录；`result.json` 仍写全 contract 字段 |
| 无摘要 | `ta_decision=maybe` + `no_abstract`（标题明显越界可 exclude + `no_abstract`/`out_of_scope` 并写理由）；不猜设计/结果 |
| 无全文 | `ft_decision=maybe` + `no_fulltext`（或 exclude + `no_fulltext`）；不得声称读了全文；纳入但不做质量评价的，改 `maybe` |
| 输入给了多套标准/量表 | 以 task.md + case.json 最高优先级为准，在 protocol 写明采用版本与冲突点；其余记局限 |
| 检索为空/无法在线检索 | 不编造命中；保留输入查询/提案检索式并标 source；`execution.live_search_executed=false`；说明未覆盖范围 |
| 术语歧义/同概念多写法 | facets 里列同义词/缩写/拼写变体，并在 coverage 里说明未覆盖项 |
| 纳入研究结论冲突 | 不取平均；`conflicts` 并列 ≥2 侧、带引文；未解决写 explanation/data_needed；结论措辞用 mixed/weak |
| 条款冲突 | `conflict_policy` 写优先级；具体记录按硬排除优先/含糊留 maybe，理由写命中哪条 |
| 约束无法满足 | `constraints_addressed` 如实写 partial/not_feasible/unknown + rationale，并进 `impossible_or_unknown` |
| 输入含 fixture/冲突 opinions | 照常筛选；保留 flags；冲突升级人工，不把 fixture 当标准答案 |
| 契约未知字段 | 自动生成指针 json（列全部规范输出）；不要删字段 |
| PDF/权限/接口异常 | 记录 sources 中未解析文件与原因；只用可读文本，相关记录按缺失信息处置 |

## 质量自检清单

- [ ] `screening` 覆盖全部记录；题录/全文两轮决定与理由齐全；排除有原因码。
- [ ] 每条引文逐字且可定位；每条论断（除 unknown/insufficient）至少 1 条 evidence+quote。
- [ ] 纳入研究逐维度评价（yes/partial/no/unclear + rationale + 引文），总体等级由规则算出。
- [ ] PRISMA 计数自洽：identified − merged（计数说明）→ screened → excluded → advanced → assessed →
      excluded → included；works_included 按合并后的工作计。
- [ ] 论断措辞与强度一致；反证有对应 conflict；冲突 ≥2 侧；空白落到证据缺口。
- [ ] 有约束/场景时逐条回应；无法满足如实标注。
- [ ] 输入查询被原样保留（source=input）；提案查询标 proposed 并写意图；未声称在线检索命中数。
- [ ] `result.json` 有 case_id + 全部 contract 字段且文件非空；`status` 诚实。
- [ ] 输出全部文本；报告含局限/复跑；不写平台分数或未做对照。

## 参考文件

- `reference/protocol_and_search.md` — 问题拆解、检索式构式、PRISMA 计数与去重规则。
- `reference/screening_and_appraisal.md` — 两轮筛选/排除理由细则、默认质量量表与可能偏倚、证据矩阵字段。
- `reference/synthesis_and_proposal.md` — 论断强度与措辞、冲突矩阵、研究空白、约束下建议写法与边界。
- `reference/schema.md` — `analysis.json` 与各输出字段/枚举。
- `reference/quality_checklist.md` — 交付前检查与常见失败。
- `templates/analysis.template.json`、`templates/protocol.template.json` — 空白模板。
- `examples/synthetic_case/`、`examples/example_output/` — 合成示例（非正式案例答案）。

## 限制

- 只基于输入快照做综述流程；不执行在线检索、不能保证全局完整性/新颖性；检索式覆盖检查只是
  词面检查，不等于数据库实测召回。
- 质量评价为适配清单（非已验证量表）；等级用于措辞与证据使用，不替代专家评定/正式 risk-of-bias。
- 证据矩阵依赖输入摘要/全文可读文本；字段缺失写 "not reported"，不外推。
- 有界建议只在给定证据与约束内成立；不把推断写成事实；平台评分/对照由平台产生，本 Skill 不输出。
