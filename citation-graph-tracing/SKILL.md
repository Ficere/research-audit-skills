---
name: citation-graph-tracing
description: 从种子论文出发做引文追踪与关联文献发现：解析 /input 中保留的 Crossref/EuropePMC/OpenAlex/arXiv/CSV 引文快照，统一把边建成 citing->cited，做后向（参考文献）与前向（施引）多跳扩展、跨库身份合并（预印本/会议版/期刊版/增补版）、共被引/文献耦合/作者/主题关联发现、可解释引用路径与缺口说明，输出带证据定位的文献集、边表、去重报告、路径与 result.json。适用于「以某篇论文为种子找方法/数据出处」「谁后续改进或质疑了它」「找不直接引用但同脉络的平行工作」「解释两篇论文之间的引用链」「合并预印本与正式版」等请求；不适用于普通关键词检索、全文阅读或引文内容语义理解。
---

# 引文追踪与关联文献发现：顺着引用找文献，也保留每条边的来路

从一篇种子论文出发，用 `/input` 里**已经保留的引文快照**做方向感知的扩展：后向找方法与数据出处，
前向找后续使用、改进与质疑，再用共被引/文献耦合/作者/主题信号补上不直接引用种子但与同一脉络
平行的文献；每一条入选文献都要能指回具体的记录与字段（`file#json-pointer`），每一条边都要有方向与
来源，合并版本要留下合并证据，缺口与歧义要如实写出来。

## 何时使用

- 「以这篇论文为种子，找出它的方法/数据集出处」「谁引用了它、后续有哪些改进或批评」
  「有哪些不引用种子但高度相关的平行工作」「这两篇论文之间最短/最可信的引用链是什么」
  「把预印本、会议版、期刊版合并成一篇」「把引用网络里的奠基节点、桥接节点、近期热点找出来」。
- 输入：`/input/case.json`（种子、保留的引文快照、可选 target/depth/`output_contract`）+
  `/input/task.md` + `/input` 下的 JSON/JSONL/CSV/TSV 响应导出（Crossref / EuropePMC / OpenAlex /
  PubMed / Semantic Scholar / arXiv / 本地增量导入状态，单一文件或混合）。

**不适用**：普通关键词检索与排序（用问题驱动检索类 Skill）；全文阅读/引文内容语义理解；
实时抓取或声称全局召回（本 Skill 只分析保留快照，**不联网**）；补造不存在的论文或引用。

## 运行契约

| 项 | 约定 |
|---|---|
| 安装位置 | `/skills/weekly-skill`（含 `SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下的快照文件；未知字段名的 schema 见 §"输入适配" |
| 工作目录 | `/app/work`；输出目录 `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先产出可交付结果再迭代 |
| 依赖 | 仅 Python 3 标准库（无第三方包、无网络）；脚本无状态，可重复运行 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接、无二进制 |
| 输出 | `literature_set.json`、`literature_set.csv`、`citation_edges.json`、`identity_clusters.json`、`paths.json`、`evidence_log.json`、`gaps.json`、`trace_report.md`、`result.json`；并按 `output_contract` 把每个字段映射到要求的相对路径 |
| result.json | **必含 `case_id` + `output_contract` 每个字段**（值为相对路径），另含 `status`、`summary`、`seed`、`counts`、`paths`、`contract`、`files`、`limitations`、`run` |
| 状态 | `ok`（种子解析且有边、全部请求目标找到）｜`partial`（种子解析但有缺口/有目标未找到/无边）｜`failed`（种子未找到或无任何可识别作品）。由 `assemble_outputs.py` 填，不手改 |

## 不可违反的规则

1. **方向唯一**：所有边统一为 `citing -> cited`（A cites B）。后向 = 从种子沿 `citing->cited`；
   前向 = 沿 `cited->citing`。源数据里 `related`/`similar`/`links`/`neighbors` 等**无方向**字段
   只记录为 `unknown_direction_links`，**绝不**当引用边参与扩展。
2. **两个方向分开走**：后向跳数与前向跳数各自计；深度、每节点分支上限（`max_branch`）与节点预算
   （`max_nodes`）在 `request.json` 里明确写出，停止原因写进 `evidence_log.json`。
3. **每条入选都有证据**：非种子文献至少一条可回指的 `evidence`（`citation-edge` / `bibliographic-coupling`
   / `co-citation` / `author-overlap` / `topic-overlap` / `identity-merge`）；`citation-edge`、`seed-record`、
   `bibliographic-coupling`、`co-citation` 必须带 `source + file + pointer`，文件必须真实存在于 `/input`。
   没有证据的候选不得进入文献集。
4. **身份合并有规则也有证据**：强标识符相同直接合并；标题核心 + 第一作者姓 + 年份差 ≤1（含预印本可放宽到 2）
   视为版本合并并记 `merge_evidence`；**同标题不同第一作者永不合并**，列入 `ambiguities` 保留候选。
   缺作者的纯标题 stub 只在标题组只有一个作者姓时才吸收。
5. **不补造**：没有 DOI/标题就不编；快照里没有的引用就写缺口；撤稿/更正保留但打 `retracted`/`corrected` 标记；
   `result.json` 里的数字只能来自本 Skill 的计算输出。
6. **关联不等于引用**：`relation=related` 的文献必须写清信号（共享参考文献 / 共被引 / 共享作者 / 主题重叠 /
   与追踪节点相连），并注明 `topic_only`；不得把高被引或标题相似单独当"密切相关"。
7. **路径逐跳可回指**：每个 hop 标注 `from/to`、`cites`（`from cites to` 或 `to cites from`）、
   每跳的 `sources`（来源库 + 文件 + JSON pointer）。路径类型由跳方向自动判定
   （`direct-reference` / `direct-citation` / `backward-chain` / `forward-chain` / `mixed-chain`）。
8. **只读输入**：不读 `/app/output` 旧产物、不读他人提交、不联网抓取；输出只写 `/app/work` 与 `/app/output`。
9. **可复核**：报告里的每个计数与 `literature_set.json` 一致；`validate_output.py` 失败必须修数据/规则后重跑，
   不得手改校验结果。
10. **不预置答案**：3 个固定案例由平台运行；本包不包含正式案例答案或隐藏测试。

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

看输出：`case_id`、`contract_keys`、输入文件与 top-level keys、`seed_spec`、`seed_hints`、`target_hints`。
打开 `$W/case_summary.json` 与 `$I/task.md` 通读：确认种子、要解释的 target、要求的深度/方向/预算、
是否有明确要求"不要做什么"。

### Step 1 — 生成并校正追踪请求 `$W/request.json`

```bash
python3 "$SKILL/scripts/make_request.py" --input "$I" --work "$W"
```

`make_request.py` 只做草稿（种子目标、targets、depth、query_terms）。**必读** `$W/request.json` 并按
`task.md`/`case.json` 修改（字段见 `templates/request.template.json`）：

- `seed`：`{"doi": ...}` 或 `{"title": ...}`/`{"work_id": ...}`/`{"arxiv": ...}`；多个候选时用最确定的。
- `directions`：`["backward","forward"]` 的子集；`depth`：`{"backward": 2, "forward": 1}`。
- `targets`：要解释路径的文献（`{"doi": ...}` / `{"title": ...}`）；留空则只出文献集。
- `max_nodes`（默认 80）、`max_branch`（默认 12）、`max_related`（默认 25）。
- `query_terms`：用于相关性排序与关联主题信号；从 `task.md` 的问题域补全。

### Step 2 — 收集快照并建原始层

```bash
python3 "$SKILL/scripts/collect_sources.py" --input "$I" --work "$W"
```

- 读 `$W/collect_report.json` 的 `counts`、`files`、`queries`、`errors`。
- 若 `raw_works=0` 或明显漏识别：检查 `case.json` 实际字段名（见下"输入适配"），必要时用 `grep`
  看字段结构；常见字段别名已内置；把发现写进 `request.json` 并在报告限制里说明。

### Step 3 — 身份合并（去重/版本合并/歧义）

```bash
python3 "$SKILL/scripts/resolve_identity.py" --work "$W"
```

读 `$W/identity.json` 的 `n_merged_clusters`、`ambiguities`、`merge_log`；确认没有把同名不同文合并。
若发现规则误合并/漏合并：先改输入侧可解释依据（或调整 `citationlib.py` 的识别键），不要手改输出。

### Step 4 — 图扩展、关联发现与路径

```bash
python3 "$SKILL/scripts/trace_graph.py" --work "$W"
```

输出 `$W/graph.json`。检查：
- `status`、`coverage.n_edges`、`has_reference_lists`、`has_forward_records`；
- `included` 里的 `relation`/`hops`/`tier`/`reasons`/`evidence`；
- `related` 的 `signals` 是否真实（共享参考文献/共被引/作者/主题）；
- `paths` 的 `path_type` 与每跳 `cites`；`unresolved_targets`；
- `gaps.frontier`、`pruned_edges` 与 `limitations`。
如种子认错、target 认错或深度不合适：改 `request.json` 重跑 Step 4（无需重做 Step 2–3）。

### Step 5 — 组装交付物

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

生成 `literature_set.json/csv`、`citation_edges.json`、`identity_clusters.json`、`paths.json`、
`evidence_log.json`、`gaps.json`、`trace_report.md`、`result.json`，并按 `output_contract` 把映射文件写到
要求的相对路径（`citation_set`→文献集、`edge_table`→边表、`identity_report`→去重报告、`paths`→路径、
`report`→报告；其它字段按关键词自动映射，见 `reference/output_schema.md`）。

### Step 6 — 校验门禁（必须 PASS）

```bash
python3 "$SKILL/scripts/validate_output.py" --input "$I" --work "$W" --output "$O"
```

输出 `VALIDATE PASS (n checks)` 才算完成；`FAIL` 行会指出具体文件/字段/定位问题。**不得手改输出绕过**：
改数据/请求/规则后重跑。`work/validation.json` 保存逐项结果。

### Step 7 — 读报告自检与收尾

通读 `$O/trace_report.md`，核对：每篇入选文献依据、关联信号、身份合并/歧义、路径逐跳、缺口与限制与
`gaps.json` 一致；`result.json.status` 诚实（有未找到目标/无边必须是 `partial` 或 `failed`）。
一次性复跑（可选）：`python3 "$SKILL/scripts/run_all.py" --input "$I" --work "$W" --output "$O"`。

## 输入适配（未知 schema 时）

`collect_sources.py` 内置常见键名：标题 `title/paper_title/article_title/article-title/display_name`；
标识 `doi/DOI/ids/externalIds/identifiers/id`；作者 `authors/author/creators/authorships/authorString`；
年份 `year/publication_year/issued/published/pubYear`；出处 `venue/journal/container-title/journalTitle/primary_location`；
参考文献 `references/reference_list/referenced_works/referencedWorks/reference`；
施引 `cited_by/citing_works/citations`（仅列表，不把计数当边）；边记录 `citing/cited`、`*_id`、`*_doi`、
`source_id/target_id`、`source/target`（仅两侧像文献时）。CSV/TSV/JSONL 也可。

若字段名不在上述范围：读 `task.md`/`case.json` 找出真实结构，在 `collect_sources.py` 的键集合里加别名
（属于 Skill 资源修改，需在报告说明），或先把快照规范化成带 `title/doi/authors/year/references` 的
JSON 放到 `/app/work` 并由 Agent 以同样格式喂给后续步骤。**不要**手写文献结果。

## 异常与降级

| 情况 | 处理 |
|---|---|
| 种子在快照中找不到 | `trace_graph.py` 写 `status=failed`；`assemble_outputs.py` 输出 `status=failed` 与空文献集、`limitations`；`validate_output.py` 仍应 PASS（诚实失败） |
| 无前向记录（新预印本/接口只给被引列表） | `coverage.has_forward_records=false` 进缺口；只用后向 + 关联；不编造施引文献 |
| 数据源只给无方向被引列表 | 归入 `unknown_direction_links`，仅作披露，不遍历；报告中写明 |
| 同名不同文 | 永不合并，`ambiguities` + `ambiguous_identity` 标记；交给人工 |
| 预印本/会议版/期刊版 | 按规则合并，`version_variants` 标记；主记录取信息最全的一条，版本列表保留 |
| 撤稿/更正 | 保留但打 `retracted`/`corrected`，在报告"缺口/限制"列出 |
| 某篇缺 DOI/年份/作者 | `missing_fields` 与 gaps 列出；不补造 |
| 目标不在图里 / 无引用路径 | path `not_found`/`not_connected`，`status=partial`；不虚构路径 |
| 输入文件解析失败 | `collect_report.errors` 记录并跳过该文件；报告限制说明 |
| 预算/分支被裁剪 | `frontier`、`pruned_edges` 与停止原因记录，提示继续扩展需提高预算 |

## 参考与模板

- `reference/tracing_policy.md`：方向语义、身份合并规则、扩展/剪枝/停止、关联评分、路径与置信说明。
- `reference/output_schema.md`：每个输出文件的字段、`result.json` 契约与 `output_contract` 映射。
- `reference/quality_checklist.md`：交付前逐项核对表与常见误判。
- `templates/request.template.json`：`work/request.json` 模板；`examples/`：合成输入与示例输出（明确非正式案例答案）。

## 自检与限制

```bash
python3 scripts/selfcheck.py --work work    # 合成案例端到端 + 负例 + 诚实失败 + 确定性
```

- 仅分析 `/input` 保留快照；不联网、不声称全局召回或"最新"。
- 相关性排序/关联评分是可解释加权和，不是被引量排名；阈值在 `reference/tracing_policy.md`。
- 输入 schema 高度异常时，识别可能漏项；报告必须如实写限制，不得脑补引用。
