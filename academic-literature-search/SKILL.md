---
name: academic-literature-search
description: 学术文献检索：给定研究问题，拆解概念、扩展同义词/缩写/拼写变体、规划多轮查询，在开放学术数据库（OpenAlex / Crossref / Europe PMC / PubMed / Semantic Scholar / arXiv 等）或已保存的检索结果上召回候选文献，按可解释的相关性打分排序、去重、筛选，并对每条结果保留题录来源、匹配依据、查询记录与未覆盖范围（含关键文献召回/遗漏说明）。适用于找文献、系统检索、候选排序、检索覆盖审计、研究问题文献综述前检索；当任务要求"结果可核验、不编造、说明遗漏"时使用。
---

# 学术文献检索：找到文献，也保留筛选依据

输入是一个研究问题（+ 约束：年份、语言、条数、数据库、可选的 seed/已知关键文献与已保存的检索结果），
输出是**排序后的候选文献**、**每条候选的相关性依据**、**检索策略与查询记录**、**覆盖/遗漏审计**、
**去重记录**与**关键文献召回**。核心做法是：先把问题拆成概念与扩展词，按库语法生成多轮查询，
把召回记录统一成规范题录，再用确定性、可解释的契合度打分筛选，最后用覆盖审计指导下一轮查询；
**不靠一段"给我找几篇相关论文"的提示词，也不编造文献**。

本 Skill 的链条：**问题拆解 → 概念/同义词扩展 → 按库查询规划 → 结果采集与题录归一 → 可解释去重 →
契合度打分与筛选 → 覆盖/遗漏/关键文献召回审计 → 下一轮查询建议 → 合同产物**。

## 何时使用

触发示例：「帮我检索关于 X 的文献，按相关性排序并给理由」「围绕这个问题做多轮检索，扩展同义词和缩写」
「在 OpenAlex/Europe PMC/PubMed 上找相关论文，保留来源和查询记录」「哪些关键文献漏了/哪些方面没覆盖」
「systematic search / literature search / candidate ranking / recall audit」。

反例（不要用本 Skill）：多库响应的字段级合并与冲突消解（用多数据库合并类 Skill）；单篇论文精读；
写作润色；纯专利/临床指南检索（可套用同流程但需换源）；需要绕过付费墙/权限的全文获取。

## 不变量（任何一步都不能破）

1. **不编造文献**：候选只能来自实际检索/实际保存的结果文件；没有结果就说没有，不能凭记忆补
   "看起来存在"的论文、DOI、作者、年份。失败/限流的检索记为失败，不伪造结果。
2. **来源可追溯**：每条候选保留来源库、结果文件、JSON 指针/URL、检索查询（若有）与抓取时间；
   每条打分保留 `matched_concepts`、命中位置（title/abstract）、命中词与总分公式。
3. **关键词扩展有依据**：同义词/缩写/拼写变体来自 case 提供的词表或明确的语言学变体
   （单复数、连字符、英美拼写）；不把不相关领域词塞进查询；扩展词可核查（`query_expansion.json`）。
4. **多轮查询有策略**：第 1 轮核心概念（AND）→ 第 2 轮同义词/缩写扩展（OR）→ 第 3 轮按覆盖缺口补查
   → 第 4 轮（可选）seed/关键文献定点查找。每轮有目标、有预算、有停止规则；不把同一条查询机械复制到所有库。
5. **筛选依据可复核**：include / maybe / exclude 由显式规则与分数决定（`ranking_config.json`），
   不是黑箱；边界记录进 `maybe`，不进候选；排除的也保留记录与理由（`screening_decisions.json`）。
6. **去重保留来源**：同一作品跨库/跨查询只保留一条，但合并全部成员的来源/查询（`provenance_all`、
   `db_sources`、`n_queries`）；重复判定基于标识符或标题+作者+年份阈值，边界对列 review 不自动合并。
7. **遗漏要说出来**：覆盖审计报告概念覆盖、查询效果、来源覆盖、元数据缺口、seed 召回与 missed 列表、
   失败文件，并给出下一轮查询建议；不把"检索范围外"写成"不存在"。
8. **诚实声明范围**：只用提供的/实际采集到的结果；不声称"已覆盖全部文献/最新"；未执行实时检索就不声称。

## 运行契约（以 `/input/case.json` 与 `/input/task.md` 为准）

- 输入：`/input/case.json`（`case_id`、`task_instruction`、`output_contract`、研究问题、`concepts`/
  `keywords`/`synonyms`、约束、可选 `seed_papers`/`known_papers`）、`/input/task.md`，以及材料文件：
  - 已保存的检索结果（json/jsonl/xml/csv；OpenAlex/Crossref/Europe PMC/PubMed/S2/arXiv/通用/网页搜索式）；
  - 已知/关键文献清单（文件名或字段含 seed/known/key_paper/gold/reference 等）；
  - 查询日志（queries/search_log/request_log）与词表（synonyms/lexicon/concepts/terms）。
  **先实际读文件；字段名不统一，不假设预抽取答案。**
- 输出：`/app/output/`；`result.json` 必须含 `case_id` + `output_contract` 的每个字段，值为产物相对路径。
- 工作目录：`/app/work`；Skill 目录：`/skills/weekly-skill`。
- 资源：Python 3 标准库即可；≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB；不放二进制/凭据。
- 预算：64 次模型请求 / 900 秒 / 每次响应 16384 tokens；先产出可用结果，再迭代。

## 工作流（按顺序执行，不要跳步）

设 `SKILL=/skills/weekly-skill`、`W=/app/work`、`O=/app/output`。

### Step 0 — 侦察环境

```bash
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --input /input --output "$O" --work "$W"
```

看 `/input` 文件清单。**亲自通读 `/input/case.json` 和 `/input/task.md`**：研究问题、必须覆盖的方面、
输出字段（`output_contract`）、年份/语言/条数约束、可用检索工具/数据库、是否给了结果快照或关键文献。
运行时的检索工具/路径以 `environment/resources.yaml` 为准（如存在）。

### Step 1 — 发现契约、问题与概念

```bash
python3 "$SKILL/scripts/read_case.py" --input /input --work "$W"
```

输出 `case_brief.json`：`case_id`、`output_contract`、`research_question`、`concepts`（含 terms）、
`synonyms`、`constraints`、`databases`、`files`（每文件分类为 `stored_results | seeds | query_logs |
lexicon | text | brief`）、`stored_result_files`、`seed_files`、`query_files`、`assumptions`。

- `case.json` 有 `concepts`/`keywords`/`synonyms` 时直接用；没有时脚本从问题派生概念短语
  （去停用词/疑问词/动词，按介词与连词切分，相邻内容词组成短语；如 "blood pressure"、"older adults"）。
- **核对概念**：一个概念应是一个可检索的「对象/干预/结局/人群/方法/限定」。缺了关键概念或混入
  无关词时，在 `$W/case_brief.overrides.json` 写 `{"concepts": [...], "synonyms": {...}}` 覆盖。
- 文件分类不对时（例如某个结果文件被当成关键文献），在 overrides 里改 `files[].kind`（或
  `stored_result_files`/`seed_files`）；不要将错就错。

### Step 2 — 关键词扩展与多轮查询规划

```bash
python3 "$SKILL/scripts/plan_queries.py" --input /input --brief "$W/case_brief.json" --work "$W"
```

输出 `query_plan.json` 与 `query_expansion.json`：
- 概念 → 扩展词（单复数、连字符/空格、英美拼写、case/词表同义词、缩写/全称对）；
- 4 轮：R1 核心概念（AND，每概念主词 2–3 个）→ R2 全扩展（OR，提高召回）→ R3 补缺口（去掉最窄概念
  + `work/next_round_terms.json` 的缺口词/关键词）→ R4 seed/关键文献定点查找（如有）；
- 按库语法生成查询式与 URL：OpenAlex `filter=title_and_abstract.search:`、Crossref
  `query.bibliographic`、Europe PMC `query=...&resultType=core`、PubMed `[Title/Abstract]`、
  Semantic Scholar `query/year/fields`、arXiv `search_query`；未知库给通用查询并提示按其文档语法；
- 每库查询预算、每库返回上限、`stop_rules`、`execution_mode`。

**执行模式**：
- `stored_results`：已有保存的结果文件 → 查询计划用于说明策略并与 `evidence_log.json` 的实际查询对照，
  **不声称执行过计划中的实时查询**。
- `live_retrieval_required`：没有保存结果 → 用运行时可用的 web/http/browser 工具执行查询（遵守限流），
  把每个响应（或错误）保存到 `$W/results/`，把实际请求写进 `$W/results/queries.json`（格式
  `[{"db","query","file","round"}]`），然后重跑 Step 3；也可用 `search_collect.py --fetch`
  （仅当运行时允许网络），它会把原始响应或错误保存到 `$W/results/fetch_<db>_<n>.json` 并记录状态。
  执行不了的查询如实写进 `limitations.md`，不编造结果。

### Step 3 — 采集并归一化候选记录

```bash
python3 "$SKILL/scripts/search_collect.py" --input /input --brief "$W/case_brief.json" --work "$W"
```

输出 `records.jsonl`、`ingest_report.json`、`evidence_log.json`：

- 自动识别 OpenAlex / Crossref / Europe PMC / PubMed esummary / Semantic Scholar / arXiv Atom /
  通用记录列表 / 网页搜索式（`title/url/snippet/published_date`）/ CSV / JSONL；统一为：
  `rid, db, title, doi, pmid, pmcid, arxiv_id, openalex_id, s2_id, authors, author_names, year, venue, type,
  abstract, url, keywords, cited_by, source_id, provenance{file,pointer,query} , missing[]`。
- 查询归因：优先 `query_logs` 里按文件对应的 query → 响应内嵌 query → 该库唯一 query；都没有就留空，
  **不编造查询**。`evidence_log.json` 记录所有查询、每库查询、每库记录数。
- 错误/限流/空响应：`ingest_report.json.files[].status ∈ {ok, empty, error, parse_error}`，不产生假记录；
  `failed_files` 进覆盖审计与 `limitations.md`。
- 无记录时：先补 `$W/results/`（实时检索）或请确认 `/input` 是否真的有结果文件；不要空手编文献。

### Step 4 — 去重、打分、筛选与排序

```bash
python3 "$SKILL/scripts/rank.py" --brief "$W/case_brief.json" --work "$W"
```

输出 `ranked.json`、`candidates.json`、`screening_decisions.json`、`dedupe_report.json`。

**去重**：标识符（DOI/PMID/PMCID/arXiv/OpenAlex/S2）相同 → 合并；否则标题相似度（≥0.92 且有作者/年份
支持、≥0.96、≥0.90+作者重叠≥2+同年）→ 合并；`0.82–0.92` 边界对进 `review_pairs`，**不自动合并**。
合并保留代表记录（元数据最完整）与全部成员的来源/查询（`provenance_all`、`db_sources`、`n_queries`）。

**打分（0–100，权重见 `ranking_config.json`）**：
- `concept_cov` 0.58：每个概念取最佳命中（标题短语 1.0 / 标题全词 0.8 / 摘要短语 0.6 / 摘要全词 0.4），
  再对概念取平均；
- `title_cov` 0.18：标题命中的概念占比；
- `type_bonus` 0.06：article/review 1.0、proceedings/book_chapter 0.8、preprint 0.6、unknown 0.5；
- `metadata` 0.06：title/authors/year/venue/identifier 完整度；
- `recency` 0.06：在指定年份窗内 1.0、窗外 0.2、未知 0.5（无年份窗时中性 0.5）；
- `corroboration` 0.06：被多个不同查询/来源召回（(n_queries−1)/2 截断到 1）。

**判定**：`include` = 分数 ≥ 55 且 concept_cov ≥ 0.5；`maybe` = 分数 ≥ 35 或 concept_cov ≥ 0.34；
其余 `exclude`。阈值/权重可写 `$W/ranking_config.json` 调整（`{"include_threshold": 55, "weights": {...}}`）。
每条候选带 `relevance{score, decision, concept_cov, title_cov, matched_concepts, missing_concepts, reason}`。

- 候选顺序：include 按分数降序，同分按 n_queries、年份、标题；`max_results` 截断（`candidates_returned`）。
- **人工复核**：通读前 10 条与 `maybe`；明显不相关的（虽命中词但主题不符）可在
  `$W/ranking_config.json` 加入 `negative_terms`（实现于 `title/abstract` 含则扣分）或把概念写得更准；
  发现漏掉的关键文献 → 回到 Step 2 加词/加查询补查。

### Step 5 — 覆盖、遗漏与关键文献召回审计

```bash
python3 "$SKILL/scripts/audit.py" --input /input --brief "$W/case_brief.json" --work "$W"
```

输出 `coverage_audit.json/.md`、`seed_coverage.json`、`next_round_queries.json`、`next_round_terms.json`：

- **概念覆盖**：每个概念在全部/入选记录中的命中数与占比；占比 < 30% 或为 0 → `gaps`；
- **查询效果**：每条查询的 records / unique / included / precision proxy=(included/unique)；
  计划了但证据里没有的 R1 查询列为"可能未执行"；
- **来源覆盖**：每库 unique / included / include rate / 单源独有；
- **元数据缺口**：入选候选中 doi/authors/year/venue/abstract/url 的缺失计数；
- **seed/关键文献召回**：如提供关键文献，逐条给出 included / maybe / missed + 最佳候选与相似度；
  `seed_recall = matched_included / n_seeds`（无 seed 时为 null，不编造）；
- **PRISMA-like 计数**：identified → unique → screened → included / maybe / excluded；
- **下一轮建议**：缺口概念的查询式、missed seed 的精确定点查询（按标题/DOI）、入选过少时放宽建议。

如有缺口且还有预算：把 `next_round_terms.json` 交给 `plan_queries.py` 重跑（生成第 3 轮补充查询），
执行/入库新结果后重跑 Step 3–5；每轮把新查询与结果记录在 `queries.json`/`$W/results/`（不覆盖旧文件）。
直到：关键概念均有覆盖、关键文献召回可接受、或预算用完（在报告里说明停止原因）。

### Step 6 — 组装交付物（门禁）

```bash
python3 "$SKILL/scripts/assemble.py" --input /input --work "$W" --output "$O"
```

输出：`candidates.json/.csv`、`ranked.json`、`screening_decisions.json`、`evidence_log.json`、
`query_plan.json`、`query_expansion.json`、`search_strategy.md`、`coverage_audit.json/.md`、
`seed_coverage.json`、`dedupe_report.json`、`next_round_queries.json`、`search_report.md`、`limitations.md`、
`contract_fields/<字段>.json`、`result.json`。

- `RESULT: PASS` 或 `RESULT: PASS (partial: see limitations.md)` 才算完成；`status=ok` 需有候选且无失败文件；
  有失败文件/无入选/无候选用 `partial`，并在 `unresolved` 写明原因（`assemble.py` 在无候选时退出 1）。
- `result.json` 含 `case_id` 与 `output_contract` 每个字段（相对产物路径）、`summary`、`gaps`、
  `seed_recall`、`degraded`、`needs_more_search`、`next_round_suggestions`、`unresolved`、`limitations`。

### Step 7 — 收尾

- 对照 `output_contract` 逐字段检查 `/app/output`；确认每条候选都有 `relevance.reason` 与 `provenance_all`。
- 不要放凭据、原始大响应、无关文件；不要提交/上传。
- 所有未做/失败/未覆盖/未确认的内容写入 `limitations.md` 与 `result.json.unresolved`，不假装完成。

## 检索与排序规则（速查）

- **概念拆解**：问题里的对象/干预/结局/人群/限定各成一个概念；每个概念 3–8 个扩展词
  （同义、缩写/全称、单复数、连字符、英美拼写）；同义词来自输入词表或明确的语言变体，不相关领域的词不加。
- **查询构造**：概念之间 AND、概念内同义词 OR；R1 用主词，R2 用扩展词，R3 去掉最窄概念或加缺口词，
  R4 用 seed 标题/DOI 定点。各库字段语法不同（见 `query_plan.json`），不要原样复制同一串。
- **年份/语言/条数**：遵守 case 约束；年份窗外的记录不因年份被删（可在打分 recency 降权，并在报告说明）；
  年份未知不等于不合规。
- **相关性判据**：命中概念数/位置（标题 > 摘要/关键词）> 类型 > 元数据完整度；仅命中 1 个概念、
  尤其与核心干预/结局无关的记录进 `maybe`/`exclude`，不占候选名额；不要用"引用数高"替代相关性。
- **不要用领域外标签补数据**：输入文件/论文才是事实依据；标题/摘要缺失就如实记录缺失，不补写字段。
- **去重**：见 Step 4；同标题但不同作者/年份/类型不合并；review 对不自动合并。

## 常见坑（真实失败模式）

1. **只发一条查询到所有库**：各库字段/语法/覆盖不同；按概念与语法分库规划，并记录实际查询。
2. **关键词不扩展**：漏掉同义词/缩写（hypertension ↔ high blood pressure；older adults ↔ elderly/seniors）
   → 召回低；用 `query_expansion.json` 核查，R2 再放宽。
3. **同义词进了错的概念**：`hypertension` 应在 blood pressure 下；错放会导致概念覆盖虚高/漏检。
4. **假文献/假 DOI**：凭模型记忆补结果最致命；只用实际结果文件/实际检索响应，保留 file+pointer。
5. **离线案例仍声称"已实时检索"**：`execution_mode` 如实写；没网络/没执行就写 `stored_results` 或
   `limitations`。
6. **把失败当无结果**：429/空响应/解析失败 → `failed_files` + `limitations`，不要声称查过该库。
7. **排序不可解释**：只给一个分数不解释；保留每概念的命中得分、位置、命中词与公式（`ranked.json`）。
8. **低精度凑数**：入选条件不足时宁愿给 fewer candidates + `maybe` + 下一轮建议，不把 1 概念记录硬塞进候选。
9. **覆盖过度声明**：覆盖只在已检索到的候选上计算；seed recall 只在提供 seed 时计算；不声称全网。
10. **重复条目不合并/重复计数**：跨库同一作品应合并并保留 `n_queries`/`db_sources`；否则覆盖率与排序都失真。
11. **年份/语言/条数约束**：不要悄悄违反；条数截断时报告总入选数和截断数。
12. **元数据缺失硬填**：缺 DOI/作者/年份就空着并在元数据缺口里统计；不要猜测补全。

## 环境与降级

- 正常路径（离线可复现）：Python 3 标准库 + `/input` 的保存结果；本 Skill 主路径不要求网络。
- 实时检索：运行时提供 web/http/browser 工具时，用 `plan_queries.py` 的 URL（或等价查询）执行；
  保存每个响应/错误到 `$W/results/`，把请求写到 `$W/results/queries.json` 后重跑 Step 3。遵守速率限制
  （429 → 指数退避重试 ≤2 次；仍失败 → 记录失败并继续）。
- 无结果文件、无网络、无授权：如实写 `limitations.md`（未检索到任何来源 / 哪些查询未执行），
  `status=partial`；不编造文献。
- PDF/网页全文：本 Skill 只处理题录/摘要级结果；需要全文解析时用对应工具并把抽取文本放 `$W/results/`。

## 文件分工

| 文件 | 作用 |
|---|---|
| `scripts/probe_env.py` | 探测 Python/输入文件/输出目录 |
| `scripts/read_case.py` | 契约/问题/概念/词表/约束/文件分类 → `case_brief.json` |
| `scripts/plan_queries.py` | 概念扩展 + 4 轮按库查询式/URL/预算/停止规则 → `query_plan.json`、`query_expansion.json` |
| `scripts/search_collect.py` | 采集并归一化保存/实时结果 → `records.jsonl`、`ingest_report.json`、`evidence_log.json`；`--fetch` 实时取数 |
| `scripts/rank.py` | 去重 + 可解释契合度打分 + include/maybe/exclude + 排序 → `ranked.json`、`candidates.json`、`screening_decisions.json`、`dedupe_report.json` |
| `scripts/audit.py` | 概念/查询/来源/元数据覆盖、seed 召回、下一轮建议 → `coverage_audit.json/.md`、`seed_coverage.json`、`next_round_queries.json`、`next_round_terms.json` |
| `scripts/assemble.py` | 合同字段映射、报告与交付门禁 → `result.json` 与全部输出 |
| `scripts/selfcheck.py` | 合成 5 库结果+失败+seed+查询日志的端到端自检与单元测试（44 项） |
| `reference/query_planning.md` | 概念拆解、关键词扩展、按库查询语法、轮次与停止规则 |
| `reference/ranking_and_screening.md` | 打分公式、阈值、负向词、去重规则、人工复核 |
| `reference/coverage_and_limitations.md` | 覆盖/遗漏/seed 召回口径、失败降级、非声明 |
| `reference/output_contract.md` | 运行契约、字段映射与状态约定 |
| `reference/quality_checklist.md` | 对照评分维度的发布前检查清单 |
| `templates/*.json` | query plan / candidate / seed list / result 模板 |
| `examples/` | 合成示例输入与示意输出（非平台案例） |

## 限制

- 概念匹配是词面级（词表同义词 + 变体）；不在词表里的语义同义/跨语言表达会漏，需要人工补充概念或
  在 `case_brief.overrides.json` 加词。
- 排名是确定性规则打分，不做学习排序/人工相关性判断；`maybe` 需人工复核。
- 覆盖审计基于已采集到的记录；没有提供 seed 时无法给"关键文献召回"的绝对值。
- 实时检索取决于运行时工具与授权；不绕过付费墙/权限，不抓取未授权内容。
