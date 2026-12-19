---
name: research-question-search
description: 把复杂科研问题拆成可检索的子问题，做受控术语扩展与分库查询计划，对保留的检索快照全记录筛选（include/maybe/exclude 均带理由、匹配概念与来源定位），把证据映射回子问题并评估覆盖、逐轮边际收益与停止/人工接管条件，识别并保留冲突立场与 input fixture，输出问题拆解、术语表、查询计划、全记录筛选表、证据映射、覆盖/停止/冲突报告与 result.json。适用于「按这个科研问题系统查文献、说明每个子问题找到什么证据、为什么可以停」「规划多轮检索与关键词扩展」「解释某条文献为什么纳入/排除」等请求；不适用于单篇精读、全文翻译、论文写作或开放式科研问答；不联网抓取、不声称全局召回。
---

# 科研问题驱动检索：找到文献，也保留筛选依据

把一个包含对象、机制、方法、时间与比较关系的复杂问题，拆成**可检索的子问题**；为每个子问题做
受控的术语扩展与分库查询计划；对 `/input` 里保留的**全部**检索记录逐条筛选并写明纳入/排除理由；
把证据映射回子问题，计算覆盖与逐轮边际收益，给出**停止或转人工**的判断；对冲突立场与输入夹具
如实保留、不替用户裁决。

## 何时使用

- 「按这个问题系统检索文献：有哪些关键子问题、每个子问题找到了哪些证据、还缺什么」
  「帮我规划多轮查询和同义词/缩写扩展」「检查这批检索结果里哪些该纳入、为什么排除」
  「检索到什么程度可以停/什么时候需要人工介入」「这些文献结论互相矛盾，冲突在哪」。
- 输入：`/input/case.json`（研究问题、概念/术语、实际查询输入与保留的结果快照、可选时间范围/
  已知论文/输出契约）+ `/input/task.md` + `/input` 下 JSON/JSONL/CSV/TSV 快照。

**不适用**：单篇文献精读与全文翻译；论文写作/润色；开放式科研问答；实时数据库检索或全局召回
声明；把高被引/标题相似当证据。不补造文献、元数据、样本量或人工复核结论。

## 运行契约

| 项 | 约定 |
|---|---|
| 安装位置 | `/skills/weekly-skill`（含 `SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下保留的检索快照；字段别名见 §"输入适配" |
| 工作目录 | `/app/work`；输出目录 `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先产出可交付结果再迭代 |
| 依赖 | 仅 Python 3 标准库（无第三方包、无网络） |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接、无二进制 |
| 输出 | `research_question.json`、`term_expansion.json`、`query_plan.json`、`records.json`、`screening.json`、`screening.csv`、`evidence.json`、`coverage.json`、`stopping.json`、`conflicts.json`、`search_report.md`、`result.json`；按 `output_contract` 映射字段到要求的相对路径 |
| result.json | **必含 `case_id` + `output_contract` 每个字段**（值为相对路径），另含 `status`、`summary`、`counts`、`stopping`、`contract`、`files`、`limitations`、`run` |
| 状态 | `ok`（有纳入记录且所有 must 子问题证据要求满足）｜`partial`（有记录但 must 子问题未满足/无纳入）｜`failed`（无记录或无子问题）。由 `assemble_outputs.py` 填写，不手改 |

## 不可违反的规则

1. **先拆解、再检索**：问题必须拆成子问题（object/mechanism/method/comparison/time/counter 等 facet），
   每个子问题写清证据要求与优先级（must/should）；拆解依据写入 `research_question.json`。
2. **复用真实查询输入**：`case.json` 里的实际查询输入（query + database + 结果快照）**原样保留、不重写**，
   并映射到子问题（声明优先、否则按词面匹配并标 `mapping_basis`）；规划的查询是补缺用的布尔模板。
3. **受控术语扩展**：每个概念给出同义词/缩写/拼写/连字符等变体；**规则生成的变体必须标
   `verified=false` 与 `source=rule:...`**，只有 case/lexicon 提供的才是 verified；不得编造未给出的缩写对应关系。
4. **全记录筛选**：去重后的**每一条**记录都必须有 `decision`（include/maybe/exclude）、`reasons`
   （含 `decision_code`）、概念/术语匹配、来源定位；**不允许静默丢弃**。排除也要给理由码。
5. **纳入有据**：include/maybe 必须分配子问题、列出匹配概念/术语、给出来源定位（`file#pointer`）；
   没有摘要或元数据不足 → `maybe/insufficient_metadata`，不硬判。
6. **重复与身份**：同一论文在多条查询/多个库出现 → 合并为一条记录，保留全部命中（query/库/rank），
   重复簇写 `merge_evidence`；同名不同第一作者不合并。
7. **图表数字/元数据不编**：样本量/研究类型来自显式字段或摘要正则并标明 `extraction` 来源；没有就写 null。
8. **冲突不裁决**：发现对立立场（显式 stance/claim）时保留双方、写清冲突类型/证据强度/什么能解决，
   `status=unresolved`、`auto_resolution=none`；`input fixture` 单独标注，不当作金标准。
9. **停止与转人工有判据**：每个子问题给 `stop_evidence_sufficient / continue_next_round /
   escalate_conflict_review / escalate_budget_exhausted` 等决策与理由；全局给停止/继续/人工复核决策；
   预算耗尽后的缺口必须升级，不得隐藏。
10. **只读输入、不预置答案**：不读 `/app/output` 旧产物/他人提交、不联网；只交 3 个固定案例上真实运行的
    流程与产物；不写隐藏测试或预期答案。

## 工作流（按顺序执行）

```bash
SKILL=/skills/weekly-skill; I=/input; W=/app/work; O=/app/output
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
```

看输出：`case_id`、问题数、`contract_keys`、文件清单与 keys、`case_queries`（query_id/db/结果数）。
通读 `$W/case_summary.json` 与 `$I/task.md`，确认问题、概念/术语、时间范围、证据要求、已知论文、
数据快照结构、是否有 `input fixture` 标注。

### Step 1 — 问题拆解 + 术语扩展 + 查询计划

```bash
python3 "$SKILL/scripts/decompose_question.py" --input "$I" --work "$W"
```

输出 `question_breakdown.json`、`term_expansion.json`、`query_plan_draft.json`。
**必须人工/Agent 核对**：
- `question_breakdown.json`：子问题是否覆盖 task.md 要求；facet/priority/min_records/evidence_requirement；
  约束（年份、设计、人群/结局）；assumptions。可编辑后重跑后续步骤（编辑 `work/` 下 JSON 即可）。
- `term_expansion.json`：每个概念变体是否合理；规则生成变体 `verified=false`，有歧义的缩写删掉或
  在 case lexicon 中补全；`n_terms`、`collisions`。
- `query_plan_draft.json`：provided 查询是否全部映射到子问题；planned 查询式是否符合各库语法与预算。

### Step 2 — 收集并合并检索结果

```bash
python3 "$SKILL/scripts/collect_results.py" --input "$I" --work "$W"
```

看 `records_report.json`：`counts`（raw/unique/duplicate_clusters/queries/fixtures/retracted/annotations）、
`queries`、`duplicates`、`ambiguities`、`unmatched_annotations`、`errors`。
若 `unique_records=0` 或明显漏识别：核对 case 查询结果字段与快照 schema（见"输入适配"），
在限制中说明，不补造记录。

### Step 3 — 全记录筛选与子问题映射

```bash
python3 "$SKILL/scripts/screen_records.py" --work "$W"
```

输出 `screening.json`。检查 `counts`、`by_subquestion`、每条记录的 `decision`/`decision_code`/`reasons`/
`subquestions`/`evidence_role`/`matched_terms`/`extracted`。如阈值或概念缺失导致误筛：
在 `case`/`term_expansion`/`question_breakdown` 修正后重跑 Step 1–3，不手改输出。

### Step 4 — 覆盖、查询绩效、停止与冲突

```bash
python3 "$SKILL/scripts/assess_results.py" --input "$I" --work "$W"
```

输出 `coverage.json`、`query_performance.json`、`stopping.json`、`conflicts.json`。检查：
- 每个子问题 `status`（covered/partially_covered/gap）、`gaps`、`next_queries`；
- 每条查询 `unique_records`/`precision`/`produced_no_records` 与每轮 `marginal_yield`；
- 每个子问题/全局停止决策与 `human_review_required`；
- 冲突双方记录、locator、`fixture` 标记、`what_would_resolve`。若 case 有显式冲突/意见字段，
  确认已进入 `conflicts.json`。

### Step 5 — 组装交付物

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

生成下列文件并按 `output_contract` 写映射副本；`result.json` 顶层含每个契约字段。

### Step 6 — 校验门禁（必须 PASS）

```bash
python3 "$SKILL/scripts/validate_output.py" --input "$I" --work "$W" --output "$O"
```

`VALIDATE PASS (n checks)` 才算完成；`FAIL` 行指出具体不一致。修数据/拆解/计划后重跑，不绕过校验。
`work/validation.json` 保存逐项结果。

### Step 7 — 读报告收尾

通读 `$O/search_report.md`：问题拆解、术语/查询计划与命中、全记录筛选（include/maybe/exclude 理由、
重复合并、fixture）、子问题覆盖与缺口、冲突、停止/人工接管、限制与复现；与 JSON 数字一致。
一键复跑（可选）：`python3 "$SKILL/scripts/run_all.py" --input "$I" --work "$W" --output "$O"`。

## 输入适配

`collect_results.py` 识别：
- 查询包装：`query/query_string/query_text/search_query` + `results/records/hits/items/papers/works/documents/data` 列表，
  以及 `database/db/source/engine`、`query_id/id`、`round`、`purpose/intent`；
- 记录：`title`、`doi/DOI/pmid/arxiv_id/openalex/id/ids/externalIds`、`authors`、`year/pubYear`、
  `venue/journal/container-title`、`type/study_type/design`、`abstract`、`sample_size/n`、
  `stance/finding_direction/opinion/conclusion/claim/finding`、`population/outcome/intervention`、
  `is_fixture/synthetic/label/note`、`is_retracted`、`keywords`；
- 独立标注（有 DOI/标题 + stance/claim 而无标题元数据）会挂到对应记录；未匹配的列在 `unmatched_annotations`。
- CSV/TSV/JSONL 行也按同样字段识别。
若 schema 不在上述范围：读 `case.json` 结构与 `task.md`，在 `collect_results.py` 键集合加别名（属 Skill
资源修改，需在报告说明），不要把结果手写成 JSON。

## 异常与降级

| 情况 | 处理 |
|---|---|
| case/task 没有可读问题 | `question_breakdown.json` 空 + `assumptions`；`assemble_outputs` 写 `status=failed`；校验仍 PASS |
| 无任何检索记录 | `records` 空、`screening` 空、`status=failed`；`limitations` 写明，不虚构记录 |
| 查询无命中 | 该 query `produced_no_records=true`、`precision=0`；计入停止决策的边际收益与缺口，不删查询 |
| 术语歧义/缩写冲突 | 规则变体标 `verified=false`；冲突变体进 `term_expansion.collisions`；必要时人工删改 |
| 重复导出 | 合并记录、保留全部 query/库/rank 命中；重复簇 `merge_evidence`；不虚增样本量 |
| 同名不同文 | 不合并；`ambiguities` 记录 |
| 记录缺摘要/元数据 | 决策降为 `maybe/insufficient_metadata` 或 `exclude`；`flags` 标 `missing_abstract`/`missing_year` |
| 撤稿 | `exclude` + `retracted_record`，保留在筛选表可审计 |
| 输入夹具（fixture） | 保留并标 `input_fixture`/`fixture=true`，不当作金标准；相关冲突标 fixture |
| 证据互相冲突 | 双方保留进 `conflicts.json`（unresolved）+ 停止决策 `escalate_conflict_review`，不自动选边 |
| 预算耗尽仍有缺口 | 停止决策 `escalate_budget_exhausted`，全局 `escalate_gap_or_budget`，`status=partial` |
| 输入解析失败 | `records_report.errors` 记录并跳过；报告限制说明 |

## 参考与模板

- `reference/search_policy.md`：拆解规则、术语扩展规则、查询规划/语法、筛选评分与阈值、覆盖/停止/冲突判据。
- `reference/output_schema.md`：每个输出文件字段、`result.json` 与 `output_contract` 映射。
- `reference/quality_checklist.md`：交付前逐项核对表与常见误判。
- `templates/search_request.template.json`：问题/概念/时间范围/证据要求的输入提示模板（供 Agent 核对 case）。
- `examples/`：合成输入与示例输出（`SYN-SEARCH-01`，明确非正式案例答案）。

## 自检与限制

```bash
python3 scripts/selfcheck.py --work work    # 合成案例端到端 + 负例 + 诚实失败 + 确定性
```

- 仅评估 `/input` 保留快照与题目自带查询输入；不执行实时检索、不声称全局召回或最新性。
- 子问题拆解/概念提取在缺 case 提示时由规则生成，应人工核对；规则扩展变体可能引入歧义缩写。
- 筛选是基于标题/摘要/声称文本的筛查代理，不是全文人工判断；`maybe` 需全文或方法学核对。
- 冲突检测依赖显式 stance/claim 字段；未检测到冲突不等于证据一致。
- 输入 schema 异常时可能漏识别；报告必须如实写限制，不补造记录或结论。
