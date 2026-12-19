---
name: traceable-literature-search
description: 可追溯的文献检索与全记录筛选工作流。用于给定研究问题、实际检索式与多数据库导出/论文全文的快照，做查询记录、跨库去重与冲突登记、逐条 include/maybe/exclude（带逐字证据与原因码）、可解释排序、遗漏与范围限制，并交付含全部 output_contract 字段的 result.json。当任务要求“找到文献也保留筛选依据”“候选集可追溯”“不补造文献”“冲突/重复导出要说明”时使用；不适用于无输入文献数据的开放网络检索。
---

# traceable-literature-search — 科研检索：找到文献，也保留筛选依据

版本 **1.0.0**。运行环境：Python 3.9+ 标准库（`pdftotext`/`pypdf`/`pymupdf` 可用时自动用于 PDF；不依赖第三方包）。
入口：本文件；脚本 `scripts/`；规则 `reference/`；模板 `templates/`；合成示例 `examples/`。

## 0. 何时触发 / 不触发

**触发**：
- 输入 `/input/case.json` + `/input/task.md` 含研究问题、实际查询、文献导出（JSON/CSV）或论文全文（PDF/TXT），要求筛选、排序、去重、冲突/遗漏说明；
- 用户说「检索并筛选这些文献」「保留筛选依据」「写检索式/检索日志」「去重」「哪些没找到/遗漏」；
- 任务评分含「候选集可追溯 / 筛选依据 / 遗漏说明 / 不补造文献」。

**不触发**：没有输入文献记录、只要求上网搜新文献（本 Skill 不联网、不造文献）；论文写作/审查（转 `academic-review` 类流程）。

## 1. 运行契约（先读，后动手）

| 项 | 约定 |
|---|---|
| 原始输入 | `/input/case.json`、`/input/task.md`、导出 JSON/CSV、论文 PDF/TXT；**只读** |
| 工作区 | `/app/work`（证据/决策/计划） |
| 最终产物 | `/app/output`（`result.json` + 报告 + 冲突/遗漏/排序/去重/证据日志；**含 `case_id` 与 `output_contract` 全部字段**） |
| 预算 | 64 次模型请求、900 秒；先保存最小成果再增量完善 |
| 范围纪律 | **只对输入快照负责**：不声称实时数据库、全局召回或虚构人工复核；冲突/合成 fixture 如实标为 unresolved input fixture，不做“裁决” |
| 事实原则 | 文献元数据、引文、证据只能来自输入文件；缺失就写缺失，不补造标题/作者/DOI/期刊/年份 |

**契约优先**：`case.json` 的 `output_contract` 是字段权威；`task.md` 的任务要求优先解释字段内容。`finalize.py` 会从产物自动填充常见契约字段（见 `reference/output_contract.md`），Agent 只需写无法推导的字段。

## 2. 工作流（Step 0–6）

```bash
SKILL=/skills/weekly-skill; I=/input; W=/app/work; O=/app/output
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/discover.py" --input "$I" --output "$O"
python3 "$SKILL/scripts/ingest.py"   --input "$I" --work "$W"
python3 "$SKILL/scripts/dedupe.py"   --work "$W"
# 读 $W/{questions,queries,records_raw,records_deduped,opinions,ingest_report}.json 与 task.md
# 写 $W/criteria.json（先定标准）→ 再跑 screen.py 生成 all-record 筛选清单
python3 "$SKILL/scripts/screen.py"   --work "$W"          # 第一次：生成 screening_sheet.csv + 信号
# 逐条读所有记录（标题/摘要/全文）→ 写 $W/screening_decisions.json（每条都要有 decision）
python3 "$SKILL/scripts/screen.py"   --work "$W"          # 第二次：校验 + 排序
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/lit-selfcheck   # 可选：验证 Skill 自身
```

### Step 0 — 盘点与读契约（`discover.py`）
- 清单（路径/字节/sha256/类型）+ `case_id` + `output_contract` 原始结构/字段；读 `task.md` 明确：研究问题、检索范围、筛选标准、必须输出的字段/格式、是否提供全文/是否含 fixture 说明。
- 若 `task.md` 说某案例含“合成重复导出/冲突意见 fixture”，**照抄为标准**：fixture 不是真值，必须原样标 `input_fixture` 且保持 unresolved。

### Step 1 — 抽取（`ingest.py`）
从 case.json 与同目录其他 JSON/CSV 自动抽取：
- `questions.json`：研究问题（若 case 有 facets/pico 一并保留）；
- `queries.json`：**实际执行过的查询**（query/database/filters/date_run/n_results/notes），保留原文；容器里推导出的查询标 `derived_from_records`；
- `records_raw.json`：所有命中记录（`record_id=R001…`），每条带 `provenance`（文件/JSON 路径/数据库/查询/rank）+ 规范化字段（title/abstract/authors/year/venue/doi/pmid/arxiv/url/type/language/fulltext，缺的字段不补）；
- `opinions.json`：输入附带的意见/评价（`input_fixture` 自动识别 fixture/synthetic 标记或字样）；
- `criteria_from_case.json`（如 case 提供标准/词表）；
- 论文材料：`paper_*.pdf/txt/md` 或其他含 “paper/article/fulltext” 的文本 → 作为 `provided_paper` 记录；PDF 依次尝试 `pdftotext` → `pypdf` → `pymupdf` → `work/fulltext/<stem>.txt`（**若提取失败**：`ingest_report.json.notes` 会提示；用 harness 的 PDF 工具把全文保存为 `work/fulltext/<stem>.txt` 后重跑 `ingest.py`；仍失败就在结果里记 `extraction_failed`，不得编造全文内容）；
- **读 `ingest_report.json`**：questions/queries/records/opinions 数量、缺字段统计、databases_seen、notes。数量不对或 questions 为空 → 检查 case 结构；必要时手工把问题/查询补进 `work/questions.json`、`work/queries.json`（保留来源），或先写 `work/records_raw.json`（结构见 `reference/data_model.md`）再跑 dedupe。

### Step 2 — 去重（`dedupe.py`，规则可解释）
1. 同一 DOI（小写归一）/PMID/arXiv id → 合并；
2. 归一标题 + 同年 → 合并；
3. 归一标题 + 同第一作者姓 + 年份差 ≤1 → 合并（年份冲突入账）；
4. 归一标题相同但第一作者不同 → **不合并**，两边标 `same_title_different_first_author` 待人工裁决；
5. 合并后字段不一致（doi/year/venue/authors/title）→ `field_conflicts` 记录每个值与来源 record_id；涉及身份字段 → `needs_human_arbitration=true`。
输出 `records_deduped.json`（簇 `C001…`，含 `members`、`provenance`、`canonical`、`field_conflicts`、`evidence_text`）与 `dedup_report.json`（raw→簇 数量、合并数、`record_to_cluster` 映射）。**不丢弃任何原始记录**：每个 `R###` 必须映射到恰好一个簇。

### Step 3 — 先写标准（`$W/criteria.json`），再全记录筛选
**筛选标准必须在看决策结果之前写定**（先标准后筛选）。模板：
```json
{
  "question_id": "Q1",
  "facets": {
    "population": {"description": "研究对象", "terms": ["term", "同义/缩写"]},
    "intervention": {"description": "干预/暴露", "terms": ["..."]},
    "outcome": {"description": "结局", "terms": ["..."]},
    "study_design": {"description": "研究设计", "terms": ["..."]}
  },
  "year_min": 2015,
  "preferred_designs": ["experiment", "trial", "cohort"],
  "weights": {"facet_coverage": 0.40, "evidence_strength": 0.25, "metadata_completeness": 0.15, "design_match": 0.10, "recency": 0.10},
  "inclusion_criteria": ["..."], "exclusion_criteria": ["..."]
}
```
- facets 从研究问题与 task.md 拆出（对象/暴露或干预/结局/设计/时间/语言等），`terms` 写同义词、缩写、拼写变体（中文题名可写中英词）。
- 标准写好后不再看结果改动；如必须改，在 `work/criteria_changes.json` 记「改了什么/为什么/何时」并保留旧版。

### Step 4 — 逐条筛选与决策（`screen.py`）
第一次运行 `screen.py` 生成：
- `screening_sheet.csv`：**每个簇一行**（标题/年份/作者/期刊/DOI/数据库/成员数/是否有全文/待裁决/摘要片段 + 每个 facet 的 `signal_*` 词命中数 + 待填列）；
- `screening_signals.json`：词命中信号（**仅辅助，绝不代替判断**——语义相近但用词不同的记录不能被信号漏掉）。

Agent 按 `screening_sheet.csv` + `records_deduped.json` 的 `evidence_text`（标题/摘要/全文）逐条判断，写 `$W/screening_decisions.json`：
```json
{
  "C001": {
    "decision": "include | maybe | exclude",
    "facets_matched": ["population", "outcome"],
    "design": "experiment | trial | cohort | review | dataset | opinion | other",
    "confidence": 0.8,
    "evidence": [{"quote": "<逐字原文片段>", "locator": "title | abstract | fulltext"}],
    "reason_codes": ["<exclude 必填>"],
    "notes": "判断依据/边界"
  }
}
```
硬规则（`screen.py` 会校验，失败退出 1）：
- **全部簇都要有且只有一条 decision**（缺一个即失败；多余/未知簇 id 失败）；
- `include` / `maybe`：`evidence` 至少 1 条逐字引用（长度 ≥12 字符，规范化空白/标点后必须能在该簇的标题/摘要/全文中找到；找不到即 `quote_not_found_in_record`）、`facets_matched` 至少 1 个、且必须是已定义 facet；`locator` 与实际所在位置不符会被警告并自动按实际位置计强度；
- `exclude`：`reason_codes` 至少 1 个，取值仅限：
  `out_of_scope` / `wrong_population` / `wrong_intervention_or_method` / `wrong_outcome` / `wrong_study_design` / `opinion_or_nonresearch` / `insufficient_metadata` / `no_access` / `duplicate_version` / `off_topic` / `other`；
- 判断看**研究问题与证据**，不看标题关键词；每条的 `notes` 写清为什么（尤其 maybe/exclude）；拿不准 → `maybe`（不要硬塞 include 或 exclude）；
- 输入附带的 opinion（若为 fixture）**不得作为筛选依据或真值**；在 `notes` 里可注明“存在 fixture 意见，未采信，见 conflicts”。

### Step 5 — 排序（`screen.py` 自动，可解释）
仅对 `include`（以及单独的 `maybe`）排序，分数为加权和：
`score = facet_coverage*w1 + evidence_strength*w2 + metadata_completeness*w3 + design_match*w4 + recency*w5`
- facet_coverage = 命中 facet 数 / 总 facet 数；
- evidence_strength：`fulltext` 引用 → strong(1.0)，`abstract` → medium(0.6)，仅 title → weak(0.3)；Agent 自报更高会被降回并警告；
- metadata_completeness = {title, authors, year, venue, doi, abstract} 中非空比例；
- design_match：有 `preferred_designs` 时命中=1.0、给出但不在=0.3、未给=0.5；无则=0.5；
- recency：`year >= year_min` → 1.0；否则每年线性降 0.1（最低 0）；无 year → 0.25。
权重来自 `criteria.json.weights`（默认见上）。同分按证据条数、年份、cluster_id 稳定排序。`ranking.json` 记录公式、权重、每条的分项与证据。

### Step 6 — 冲突、遗漏、报告与组装（`finalize.py`）
- `conflicts.json`：字段冲突（每个值与来源 record_id）、同题不同作者碰撞（未合并）、输入意见/冲突意见（按簇归组；标 `input_fixture`、`label`、`status: unresolved`；目标无法匹配 → `supplied_opinion_unresolved_target`）。**全部 unresolved，脚本不裁决**；
- `omissions.json`：范围限制（有限快照/无实时库/无全局召回/无虚构人工复核）、零命中查询、有查询无记录的数据库、元数据缺口统计、无全文仅摘要筛选的记录、因元数据/权限/非研究被排除者、待人工裁决簇、未被任何纳入记录覆盖的 facet 及**未执行**的下一轮查询建议；
- `evidence_log.json`：ingest→dedupe→screening→ranking→conflicts 的审计链（输入、映射、引用验证、权重）；
- `report.md`：问题与标准、实际查询表、记录流计数、排序表（逐字证据）、排除原因、冲突、遗漏与复现说明。若 Agent 写了 `work/report.md`，`finalize.py` 优先采用它（请保持同样结构并数字一致）；
- `result.json`：`case_id`、`status`、**全部 `output_contract` 字段**（可自动填充的从产物取：`research_questions`/`search_plan`/`queries`/`criteria`/`records`/`screening`/`ranking`/`conflicts`/`omissions`/`report`/`evidence_log`/`status` 等；其余从 `work/result_fields.json` 取），外加 `sources`、`uncertainty`、`change_records`、`scope_statement`、`missing_contract_fields`；
- `validation.json`：门禁（case_id、契约字段、`screening_decisions_valid`、`all_raw_records_accounted`、`all_records_screened`、`conflicts_unresolved`、`report_exists`、`scope_statement_present`、`no_orphan_opinions_ignored`）。FAIL 时退出 1；修 `screening_decisions.json` / `result_fields.json` 后重跑，不要用 `--allow-missing` 绕过。

## 3. 异常处理

| 情况 | 处理 |
|---|---|
| 输入没有显式 `research_questions` / `queries` | `questions.json` 可能为空：从 `task.md` 抄问题，并在 `result.json.uncertainty` 说明来源；没有查询记录 → 报告写「未提供执行查询」，不要把导出记录反推成没执行过的查询（派生查询标 `derived_from_records`） |
| 导出结构嵌套/非标准 | `ingest.py` 递归找 title+abstract/doi 等记录字典与 results/hits/records 容器；仍抽不到 → 手工写 `work/records_raw.json`（模板 `templates/records_raw.template.json`）再跑 dedupe |
| PDF 提取失败 | `ingest_report.json.notes` 提示；用 harness PDF 工具提取 → 存 `work/fulltext/<stem>.txt` → 重跑 ingest；仍失败：该记录 `fulltext_extraction=failed`，仅按已给标题/摘要筛选并记入 omissions |
| 记录只有标题/年份 | 不补造摘要；按现有证据判断（通常 `exclude: insufficient_metadata` 或 `maybe`），`notes` 写明 |
| 重复导出字段冲突 | 全部保留在 `field_conflicts`，canonical 选多数/最早但**不宣称冲突已解决**；需要身份判断时标 `needs_human_arbitration` |
| 同题不同第一作者 | 不合并；各自独立筛选；冲突登记 `title_collision_not_merged` |
| 输入意见/冲突 fixture | 不采信、不裁决；`conflicts.json` 标 `input_fixture_not_ground_truth`；`notes` 说明已忽略 |
| 某查询 0 命中 | 保留在 `queries.json` 与 `omissions.zero_hit_queries`；给下一轮建议（标未执行） |
| 无全文 / 只有摘要 | 可 include/maybe 但证据强度按 abstract 计（medium），`omissions.included_without_fulltext` 列出 |
| 决策缺证据 / 引用找不到 / 缺原因码 / 缺决策 | `screen.py` 报错并退出 1；逐条修复后重跑；不要删掉记录来“让校验通过” |
| 时间不够 | 先为所有簇写最快可辩护的 decision（include 至少 1 条逐字引用；exclude 至少 1 个原因码），跑 `screen.py` + `finalize.py` 保存 partial，再改进排序/报告 |

## 4. 最小调用示例（合成示例，非正式案例）

`examples/synthetic_case/input/`：1 个研究问题、3 条实际查询（含 1 条零命中 Crossref 查询）、3 个数据库导出（其中重复记录元数据冲突）、1 篇 `provided_paper` 全文、2 条 fixture 标记的冲突意见、1 条元数据不全记录；`examples/example_output/` 是对应真实运行产物（**示例，不是正式案例答案**）。

```bash
python3 scripts/selfcheck.py --work /tmp/lit-selfcheck
```
自检真实执行 `discover → ingest → dedupe → screen → finalize`，59 条断言覆盖：10 条原始记录 → 8 个唯一簇（DOI 合并 2、同题不同作者不合并）；`a1` 簇 year/venue 冲突 + 仲裁标记；全文按 DOI 合并；所有簇均有决策（include 3 / maybe 1 / exclude 4）；逐字引用校验（伪造引用被拒）、exclude 缺原因码被拒、缺决策被拒；排序分数 0.9（全文）/0.8/0.8；冲突含 field conflict + title collision + fixture 意见（unresolved、label 正确）；omissions 含零命中查询、无记录数据库、元数据缺口、范围声明；result.json 8 个契约字段全自动填充且 gate PASS；重跑 deterministic；缺契约字段 finalize FAIL。

## 5. 限制与边界
- 不做实时数据库检索/联网补文献/抓全文；不生成任何输入之外的文献；
- 相关性判断由 Agent 基于提供的标题/摘要/全文做出并留逐字证据；本 Skill 不自动判断语义相关性（信号只做辅助），也不做系统综述的质量评价/偏倚风险分级（若任务要求，只在结果里说明未做）；
- 不裁决冲突意见/重复导出冲突/同题冲突；不合并同题不同作者记录；
- 排序公式是**透明启发式**，不是评审委员会结论；权重可在 `criteria.json` 调整并留原因；
- 若输入含 PDF 且环境无任何 PDF 工具，全文提取会失败并如实记录（需 harness PDF 工具介入）；
- 未在平台固定隐藏案例上运行，无平台分数；不做“基础 Agent vs Skill Agent”本地对照。

参考：`reference/screening_rules.md`（标准/证据/原因码/强度/排序）、`reference/data_model.md`（输入/中间/输出 JSON 结构）、`reference/quality_checklist.md`（交付清单）。
