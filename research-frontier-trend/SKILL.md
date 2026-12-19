---
name: research-frontier-trend-analysis
description: 把一组文献记录/材料变成可复核的研究前沿与趋势分析：按年份口径统计产出量与增长率、按术语归并追踪主题出现/合并/衰退、按阶段多口径选取代表作（不只看被引）、用检索范围+已检查工作+排除理由给出有边界的空白判断，并把每条数字主张复算、回链到文献与文本块。适用于「这个方向现在做到哪、往哪走、哪里还空着」「帮我做趋势分析/研究前沿扫描/选题空白评估」「近十年主题怎么演化、各阶段代表作是谁」等请求。输出 trend_report.md、year_counts.json、topic_evolution.json、representative_works.json、gaps.json、claims.json、uncertainties.json、evidence_matrix.csv 与符合 output_contract 的 result.json。
---

# 研究前沿与趋势分析：用可复核统计回答「做到哪、往哪走、哪里还空着」

把一个研究问题 + 一批文献材料变成**四类可检查产物**：① 时间趋势（年度/分阶段产出，含口径说明）；
② 主题演化（术语归并后的出现、增长、衰退、合并/分裂证据）；③ 分阶段代表作（多口径、含长尾）；
④ 有排除证据的研究空白（不是「没检索到」）。每个数字由脚本从 `corpus.json` 复算；每条结论回链到
记录 / `case.json` 路径 / `[bNNNN]` 文本块。

## 何时使用

- 「这个方向现在做到哪、往哪走、哪里还空着？」「帮我扫一下 X 领域近十年趋势」「这些文献里哪些主题在兴起/衰退」
  「各阶段的代表作是谁」「有没有研究空白，证据是什么」「按时间演化做一页汇报材料」。
- 输入：`/input/case.json`（研究问题、文献记录表、检索/筛选协议、`output_contract` 等）、`/input/task.md`、
  `/input` 下的材料（PDF/TXT/JSON/CSV/DOCX/MD…；记录也可能只以文档形式给出）。
- **不适用**：替用户执行真实数据库检索（无网络时只用所给材料并声明）；写论文正文/投稿；做因果推断或
  显著性检验；把检索结果排成「前沿清单」；审稿结论。

## 不可违反的规则

1. **只用输入材料**：记录、年份、主题、被引数、检索范围全部来自 `/input`；输入没有的写未知/待确认，
   不编造文献、DOI、被引数或检索量。不得声称做过未做过的检索。
2. **口径先行**：先定主年份字段（如 `year` 发表年、`online_year` 在线年、预印本上线年）并写 `time_basis`；
   若替代口径会改变年度计数，必须在 `time_basis.caveats` 与报告中说明差异（脚本会检测并警报）。
3. **小样本只做描述**：年度计数是离散整数；没有显式设计不做显著性/因果断言。用「在所给文献集中」「描述性」
   「可能」等措辞；拐点只能是「候选」，不得写成「已证明的转折点」。
4. **术语先归并再计数**：同义/缩写/拼写变体写入 `term_map`（canonical ← variants）；未归并的标签保留并列出，
   不把「换了说法」当成新兴主题；合并候选（共现≥2 且 Jaccard≥0.5）只是候选，需语义证据。
5. **代表作多口径**：每个阶段至少 1 条、每条至少 2 个口径且**必须含非被引口径**（`first_topic`/
   `method_originality`/`dataset_or_benchmark`/`review_of_stage`/`long_tail`/`boundary_shift`/
   `other_non_citation`）；全篇至少有一条长尾/首创/方法/边界工作；禁止只用总被引排序；每个阶段写
   `coverage_note` 说明覆盖与未覆盖。
6. **空白必须有排除证据**：每条 gap 都要 `scope`（来源/时间/检索式或筛选依据）+ `existing_work_checked`
   （至少 1 条记录、它覆盖了什么）+ `why_not_covered` + `search_exhaustiveness` + `boundary_note`；
   非 `exhaustive` 时不得用「尚无研究/研究空白/未探索/unexplored」等断言式措辞；任何情况下不得写
   「完全空白/无人研究/全球首次」（校验器直接拒绝）。
7. **数字必须复算**：`claims[]` 的每个 `value` 都要等于 `trend_stats.py` 的重算值（`year_count`、
   `growth_delta`、`topic_count`、`topic_first_year`、`topic_last_year`、`topic_period_count`、
   `type_count`、`topic_share`、`total_records`、`coverage_years`、`period_count`、`stage_count`、
   `citation_median`）；不一致时必须先修分析，不得改统计。
8. **区分事实/推断/未知**：`facts_vs_inference` 三列都要写（材料事实、合理推断、无法确定）。
9. **证据可回链**：`evidence_refs` 用 `bNNNN`、`bNNNN#原文片段`、`case.json#字段路径` 或 `文件#定位`；
   `bNNNN` 必须存在（校验器解析）；引文要来自原文。
10. **诚实状态**：缺年份/缺主题/缺被引/解析失败/只做了部分阶段，写进 `limitations`、`run_notes` 与报告；
   没做的不写「已核对」。不提交任何预置答案；三个固定案例各自从真实输入运行。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下材料（PDF/TXT/MD/CSV/JSON/DOCX…） |
| 工作目录 / 输出 | `/app/work` → `/app/output`；`result.json` 必含 `case_id` + `output_contract` 每个字段 + `status`/`summary`/… |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先产出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅用 Python 3 标准库（PDF 优先 `pdftotext`，缺则 PyMuPDF/pdfplumber/pypdf/内置流回退） |
| 输出 | `trend_report.md`、`year_counts.json`、`topic_evolution.json`、`representative_works.json`、`gaps.json`、`claims.json`、`uncertainties.json`、`evidence_matrix.csv`、`result.json`（按 `output_contract` 映射文件名） |
| 状态 | `ok`=校验门禁通过；`partial`=有交付但门禁未过/材料不全；`failed`=无记录可分析。由 `assemble_outputs.py` 填，不手改 |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W" --input "$I"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_corpus.py" --input "$I" --work "$W"
```

读输出并记下：`CASE_ID`、`OUTPUT_CONTRACT`（每个字段 → 文件名）、`RECORDS` 数量/年份范围/类型/主题与被引
覆盖、`SCOPE_KEYS`（case.json 里的检索/筛选协议字段）、`FILE`/`BLOCKS`、`EXTRACT_ERRORS`。
完整读 `$I/task.md`（案例常在这里写研究问题、必须覆盖的阶段/口径/验证项）。再看 `$W/corpus.json` 的
`scope_candidates` 与 `$W/materials.txt`（长文用 read 分块读完；`extract_corpus.py` 也会打印
`NEXT:` 提示）。

**记录从哪来**：`case.json` 中任何「类文献记录表」（列表 of dict，含 title+year 等）都会被自动归一化到
`corpus.json`（`id/title/year/online_year/print_year/type/topics/keywords/citations/doi/limitations/object/scale`）；
若 case.json 没有记录表，则为每个材料文档生成一条记录（年份从文中解析，缺失标 `year_missing`）。
若字段名很特殊没被识别，可在 `analysis.record_annotations` 里补主题/类型/对象/尺度（带证据块号），
或在 `analysis` 的 `excluded_records` 说明排除。

### Step 1 — 通读材料，写 `analysis.json`

按 `$SKILL/reference/analysis_schema.md`（模板 `$SKILL/templates/analysis.template.json`）写 `$W/analysis.json`，
至少包含：

- `research_question`（具体、可回答）、`scope`（sources/date_range/search_note/inclusion_rules/exclusion_rules）；
- `time_basis`（primary_field、rationale、alternate_fields、caveats）；
- `term_map`（canonical ← 同义/缩写/变体）；可选 `ignore_terms`；
- `periods`（2–5 个阶段；覆盖全部年份且首尾相接；写清定界依据 `rationale`）；
- `representative_stages`（每个阶段对应 `periods` 的 id；每条代表作 `record_id` + `criteria`≥2 且含非被引口径
  + `reasons` 写清贡献；`coverage_note`）；
- `gaps`（严格按规则 6；类型 `unanswered_question`/`method_limitation`/`conflict_unresolved`/`evidence_absence`）；
- `conflicts`（若有互相矛盾的证据：两侧主张、涉及记录、`evidence_refs`、`resolution` 写 `unresolved` 或裁决依据）；
- `claims`（≥3 条：至少 1 条时间趋势类 + 1 条主题类；`text`、`kind`、`params`、`value`、`evidence_refs`）；
- `facts_vs_inference`、`limitations`、`run_notes`。可选 `excluded_records`、`record_annotations`。

写作要点见 `reference/gap_evidence_rules.md` 与 `reference/selection_rubric.md`。

### Step 2 — 确定性统计

```bash
python3 "$SKILL/scripts/trend_stats.py" --work "$W"
```

读输出与 `$W/stats.json`：`year_counts`、`by_type`、`growth`、`periods`、`topics`（含 `status`/`first_year`/
`counts_per_period`）、`merge_candidates`、`representative_stages`（候选及阶段内被引序、首现主题）、
`gap_matrix`、`open_questions`、`year_field_discrepancies`、`coverage`、`notes`、`claims_check`。
若 `claims_check` 有 mismatch，回到 `analysis.json` 改声明值/参数（以输入材料为准），再重跑。

### Step 3 — 校验门禁

```bash
python3 "$SKILL/scripts/validate_analysis.py" --work "$W"
```

必须 `RESULT: PASS`。常见错误与修法：

- `E_CLAIM_VALUE` → `stats.json.claims_check` 给出 computed；按复算值改 `claims[].value` 或修正 `kind/params`；
- `E_PERIODS_COVERAGE` / `E_PERIOD_GAP` / `E_PERIOD_OVERLAP` → 让 periods 覆盖 `coverage.years_span`、首尾相接、
  互不重叠，每段至少 1 条记录；
- `E_REP_*` → 检查 `record_id` 是否在对应阶段、criteria 是否 ≥2 且含非被引口径、理由是否≥12 字且具体；
  `E_REP_LONG_TAIL` 表示全篇没有长尾/首创/方法/边界工作；
- `E_GAP_*` → 按规则 6 补齐 scope/existing_work_checked/why_not_covered/boundary_note；去掉「尚无研究」式
  断言或改成「在所给文献集/检索范围内尚未覆盖」；`E_GAP_OVERCLAIM` 表示无范围限定的空白断言；
- `E_REF` / `E_CLAIM_REFS` → 用存在的 `bNNNN` 或可解析的 `case.json#路径`；
- `E_FACTS_INFERENCE` → 补齐三列；
- `E_TIME_BASIS` → 写主口径、理由、≥1 条 caveat。

警告也要读：`W_YEAR_FIELD_DISCREPANCY`（替代年份口径改变计数）、`W_STATS_NOTE`（小样本、缺年份/缺被引、
未归并标签）——在报告中明说或在后续迭代补齐。

### Step 4 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

输出 `ASSEMBLE: PASS` 且 `STATUS: ok` 才算完成。检查：`ls -l "$O"`（契约文件 + `result.json` 非空）；
`result.json` 含 `case_id`、全部 `output_contract` 字段、`key_claims`、`gaps`、`representative_works`；
报告十节齐全（问题/范围 → 口径与覆盖 → 时间趋势 → 主题演化 → 分阶段代表作 → 空白与排除证据 → 冲突 →
不确定性 → 方法与复算 → 来源）。报告的表格与 JSON 由脚本渲染，不要手改数字；如需补充叙述，写一个
`$O/summary.md` 并在 `result.json.outputs` 里注明也可（不替代 `trend_report.md`）。

### Step 5 — 收尾与异常

| 情况 | 处置 |
|---|---|
| 记录缺年份 | `extract_corpus` 标 `year_missing`；统计只算有年份记录并在 `coverage.records_without_year` 列出；不猜年份 |
| 记录缺主题 | 在 `record_annotations` 用材料原文补（带 `evidence` 块号）；没有证据就不补，写入 `coverage.records_without_topics` 与限制 |
| 同义/缩写/译名歧义 | 写入 `term_map` 并在 `topics[].variants` 体现；合并候选须有共现+语义证据 |
| 记录数很少（≤10） | 只做描述（「在 N 条记录中…」），不写趋势显著性、不写拐点；`W_STATS_NOTE` 会提示 |
| 年份口径冲突（online/print/preprint 不同） | `time_basis` 写主口径与差异（脚本列出位移记录）；报告中列出替代口径计数 |
| 检索范围只来自 case.json 还是材料 | 写进 `scope.sources` 与 `gaps[].scope`；没做的事不写做过 |
| 材料解析失败 | `materials.json` 记录 route/error；`limitations` 写明不可读文件；不编造其内容 |
| 材料全无/无记录 | `extract_corpus` 输出空 corpus；`assemble` 输出 `status=failed` 的诚实包（`result.json` + 报告写出失败原因），不虚构文献 |
| `output_contract` 字段未识别 | `discover_input.py` 按关键字映射文件名；`assemble_outputs.py` 按映射写文件并打印 `CONTRACT:`；`result.json` 填每个字段 |

### 效率建议（64 请求 / 900 秒）

- Step 0 三条命令跑一次；读 `materials.txt` 与 `corpus.json` 关键部分（1–3 次 read）；不要重读全文；
- 写 `analysis.json`（1–2 次 write）→ `trend_stats`（1 次）→ `validate`（1 次，失败再修 1–2 次）→ `assemble`（1 次）；
- 报告/JSON/CSV/`result.json` 全部由脚本生成，不要手写整份报告；
- 时间/请求接近上限时先写已核实的子集（例如先 1–2 个阶段 + 1 条 gap + 3 条 claim）跑通全链，
  在 `run_notes.partial=true` 和 `limitations` 写清未完成部分，再补。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/trend-selfcheck
```

用自造合成案例（虚构 2016–2024 水稻冷害与根系微生物组 14 条记录，含社论排除、online_year 差异、
同义主题、综述、预印本、缺被引、冲突证据、两条边界空白）跑通 抽取→统计→门禁→组装，并测 17 个负例
（错误数字、空白无排除证据、空白过度声称、代表作只有被引口径、阶段不覆盖、坏引用、术语重复映射、
排除未知记录、缺事实/推断/未知、口径 caveats 为空、空白 scope 为空、全被引口径、空白引用未知记录、
缺阶段、冲突无证据等）与缺失 `analysis.json` 的诚实降级路径。预期 `RESULT: PASS (67/67 checks)`。
示例输入/输出见 `examples/`（`case_id=SELF-TREND-01`，合成示例，非正式案例答案）。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | Python/PDF/DOCX 路线与 `/input` 清单 |
| `scripts/discover_input.py` | `case_id`、`output_contract` → 文件名映射、材料清单 |
| `scripts/extract_corpus.py` | 记录表归一化 + 文档切块 `[bNNNN]` + 检索协议候选 |
| `scripts/trend_stats.py` | 年度/类型/阶段计数、主题归并演化、代表作候选、空白矩阵、逐条复算 claim |
| `scripts/validate_analysis.py` | 门禁：范围/口径/期间/代表作多口径/空白排除证据/引用解析/数值复算/事实-推断-未知 |
| `scripts/assemble_outputs.py` | 渲染十节报告 + 7 个 JSON + CSV + `result.json`（按契约写文件） |
| `scripts/common.py` | IO、文本规范化、PDF/DOCX/CSV/JSON 块提取、引用解析（纯 stdlib） |
| `scripts/selfcheck.py` | 合成案例端到端 + 17 负例 + 缺失分析降级 |
| `reference/analysis_schema.md` | `analysis.json` 字段、claim 类型、引用格式 |
| `reference/gap_evidence_rules.md` | 空白主张的证据结构、可接受/不可接受措辞 |
| `reference/selection_rubric.md` | 时间口径、阶段划分、代表作口径与长尾规则 |
| `reference/checklist.md` | 交付前自查清单（对应评分维度） |
| `templates/analysis.template.json` | 可直接复制修改的分析模板 |
| `examples/` | 合成案例与示例输出（非正式答案） |

## 限制

- 记录表自动识别基于字段别名 + 启发式；不同 schema 未覆盖的字段需在 `record_annotations` 手工补并给证据；
  文档级回退（每个文件一条记录）的年份/主题解析可能不准，须核对 `year_missing`/原文。
- 统计为描述性：不做显著性检验、不做因果归因；`status` 分类阈值是透明的经验规则，不是领域定论。
- 空白矩阵只在记录/标注含 `object`/`scale` 时有值；空单元仅表示「所给文献集中无同时带这两个标签的记录」。
- 不联网、不检索外部数据库；PDF 无页面级路线时（内置流回退）定位为 `stream`，不能假装有页码。
- 不替用户做最终选题判断；输出的是可复核的分析与边界，供研究者复核与决策。
