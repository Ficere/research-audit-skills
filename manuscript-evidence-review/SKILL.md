---
name: manuscript-evidence-review
description: 学术审稿式的论文质量与证据审查工作流。用于给定完整论文/科研材料文本与审查 facet，做块锚定抽取、确定性预检信号（数字一致性、引用/参考匹配、统计报告、披露项、图文引用）、逐条 typed findings（含逐字原文、位置、证据、可执行修订）、facet 覆盖状态与 needs_review/unchecked 诚实标注，并交付含全部 output_contract 字段的 result.json。当任务要求“审查论文/稿件、发现问题也给证据、区分事实错误/证据不足/规范问题/建议、标注待复核”时使用；不适用于无稿件文本的纯写作或文献检索。
---

# manuscript-evidence-review — 论文质量审查：发现问题，也给出证据

版本 **1.0.0**。运行环境：Python 3.9+ 标准库（PDF 依次尝试 `pdftotext`→`pypdf`→`pymupdf`；DOCX/HTML/MD/TXT 无依赖）。
入口：本文件；脚本 `scripts/`；规则 `reference/`；模板 `templates/`；合成示例 `examples/`。

## 0. 何时触发 / 不触发

**触发**：
- 输入 `/input/case.json` + `/input/task.md` + 论文全文（PDF/DOCX/HTML/MD/TXT 或 case 内嵌文本），要求按 facet 逐条审查并给出位置、证据、严重度和修改建议；
- 用户说「审这篇稿子」「检查引用是否支持主张」「统计/方法/披露有什么问题」「标出待复核」；
- 任务评分含「逐条问题+位置+严重度+修改建议」「区分错误/证据不足/规范问题/建议」「不凭空补结论」「覆盖检查项」。

**不触发**：没有稿件文本的写作/润色/翻译；文献检索/排序；仅需格式排版。若输入没有全文本（只有短摘要），说明只能按现有文本审查并在限制中写明。

## 1. 运行契约（先读，后动手）

| 项 | 约定 |
|---|---|
| 原始输入 | `/input/case.json`、`/input/task.md`、稿件文件（或内嵌文本）；**只读** |
| 工作区 | `/app/work`（稿块、预检信号、决策、校验） |
| 最终产物 | `/app/output`（`result.json` + `review_report.md` + `evidence.json` + `revisions.json` + `coverage` 等；**含 `case_id` 与 `output_contract` 全部字段**） |
| 预算 | 64 次模型请求、900 秒；先保存最小成果再增量完善 |
| 事实纪律 | 每个 finding 必须锚定到实际稿块的**逐字引文**；不编造问题、不编造引文/数据/文献；“没写”只能写成证据不足/规范缺失/待复核，不能写成事实错误；不确定就 `needs_review` |
| 范围纪律 | 只审提供的文本；不联网核验外部文献/原始数据；不把“未提供”当成“没做”；facet 没查就标 `checked: false` |

**契约优先**：`case.json` 的 `output_contract` 是字段权威；`review_facets`/`facets`/`checklist`/`requirements` 是本题的**具体审查维度与字段要求**（每题的 facet 不同，必须逐条覆盖）。`finalize.py` 自动从产物填充常见字段；其余写到 `work/result_fields.json`。

## 2. 工作流（Step 0–6）

```bash
SKILL=/skills/weekly-skill; I=/input; W=/app/work; O=/app/output
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/discover.py" --input "$I" --output "$O"
python3 "$SKILL/scripts/extract.py"  --input "$I" --work "$W"
python3 "$SKILL/scripts/checks.py"   --work "$W"
# 逐块阅读 $W/manuscript_blocks.txt，对照 $W/auto_checks.json 的信号与 $W/facets.json 的 facet
# 写 $W/findings.json 与 $W/coverage.json（每个 facet 都要有覆盖记录）
python3 "$SKILL/scripts/validate.py" --work "$W"
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/msreview-selfcheck   # 可选：验证 Skill 自身
```

### Step 0 — 盘点与读契约（`discover.py`）
- 输入文件清单 + sha256、`case_id`、`output_contract` 字段、`task.md`；
- **重点**：从 `task.md` 与 `case.json` 找出本题的 `review_facets`/检查项/typed finding 要求/必须给的字段（`extract.py` 会把 `review_facets|facets|checklist|review_requirements|requirements` 提取到 `facets.json`；没有则用 7 个默认 facet，并在报告写明）。

### Step 1 — 块锚定抽取（`extract.py`）
- 稿件来源：case.json 中 `manuscript`/`manuscript_text`/`fulltext`/`paper`/`text`（字符串 → 内嵌文本；文件名 → 读取该文件）；否则自动选 input 下最像稿件的 PDF/DOCX/HTML/MD/TXT；
- 输出 `manuscript.json`：归一化文本 + `sections[]`（Abstract/Introduction/Methods/Results/Discussion/References…）+ `blocks[]`（`block_id=B0001…`，每个块有 `section`、`start/end` 字符偏移、`line_start/line_end`、`text`、`is_abstract`、`is_reference`）+ `references[]`（`[1]`/`1.` 编号解析）；
- `manuscript_blocks.txt`：`[B0001|Abstract] …` 一行一块，**逐块阅读用**；
- `facets.json`：facet 列表（name/description/checklist）+ `requirements`（case 中的 required_*、finding/evidence/revision 字段要求、output_contract）；
- `task_requirements.json`：同上（独立文件）。
- PDF 提取失败：`extract.py` 提示把 harness PDF 工具提取的文本保存为 `work/extracted/<stem>.txt` 后重跑；仍然失败 → 如实说明无法审查全文（不要凭文件名/标题猜内容）。DOCX 用 zip XML；HTML 去标签；LaTeX 保留正文并把 `\cite{...}` 转为 `[key]`。

### Step 2 — 确定性预检（`checks.py`，只产生 **信号**，不是 findings）
`auto_checks.json` 列出以下可复算信号（每条带 block_id 与匹配文本）：
- `abstract_number_not_in_body` / `abstract_sample_size_not_in_body`：摘要中的百分比或 `n=` 在正文找不到（→ 核对是否口径不一致）；
- `p_value_without_test` / `p_value_without_test_statistic` / `p_value_without_uncertainty` / `significance_without_uncertainty`：有 p 值/显著性表述但缺检验名、检验统计量、CI/效应量；
- `citation_marker_without_reference`（`[n]` 无对应参考条目）、`reference_never_cited`、`citation_marker_author_year_mismatch`（正文“Name (Year) … [n]”与参考条目 [n] 不符）；
- `figure_or_table_ref_without_caption` / `caption_never_referenced`；
- `missing_disclosure`：data availability / funding / competing interests / ethics_consent / limitations 缺失；
- `allocation_blinding_not_reported`：有分组/分配描述但全篇未提随机化/盲法；
- `duplicate_sentence`：长句重复。
**使用方法**：逐条回原文验证——真实且属于本题 facet 要求 → 写成 finding（引文必须逐字、与该信号一致）；已核实为误报/不在本题范围 → 不要写 finding，在对应 facet 的 `coverage.notes` 记一句「已核对 S0xx：…（未采纳原因）」。**禁止**把一个信号未经核对直接转成 finding 或写成“事实错误”。

### Step 3 — 写 findings（`$W/findings.json`）与 coverage（`$W/coverage.json`）
```json
{
  "findings": [
    {
      "finding_id": "F001",
      "facet": "numeric_consistency",
      "type": "statistics_issue",
      "severity": "major",
      "location": {"block_id": "B0001", "quote": "compound Z increased shoot biomass by 25% compared with controls", "char_start": 188},
      "issue": "Abstract reports 25% while Results report 18% for the same comparison.",
      "evidence": "Results block (B0004) states 18% ...",
      "related_blocks": ["B0004"],
      "suggested_revision": "Align the abstract with the Results (18%) or correct the Results and explain the recalculation.",
      "confidence": 0.95
    }
  ]
}
```
`coverage.json`（**每个 facet 一条**，含未查的）：
```json
{
  "numeric_consistency": {"checked": true, "notes": "compared abstract vs methods/results numbers; verified signals S001, S002"},
  "methodology": {"checked": true, "notes": "..."},
  "data_integrity": {"checked": false, "notes": "not checked (no time / no data)"}
}
```
**硬规则（`validate.py` 会拒）**：
- `finding_id` 唯一；`facet` 必须在 `facets.json` 中；`type` ∈ `fact_error | citation_mismatch | statistics_issue | method_gap | insufficient_evidence | logical_gap | norm_issue | suggestion | needs_review`；`severity` ∈ `critical | major | minor | info`；
- `location.block_id` 必须是真实块；`location.quote` ≥6 字符且是该块文本的**逐字子串**（规范化空白/大小写/标点后校验；建议直接复制原句，长度 10–200 字符更稳）；
- `issue` 与 `evidence` 必填；**除 `needs_review` 外，`suggested_revision` 必填且可执行**（改哪句/补什么/怎么表述）；`needs_review` 必须写 `question`（需要人/作者确认什么），`suggested_revision` 可选；
- 每个 facet 必须有 `coverage` 记录且 `checked` 为布尔；有 findings 的 facet 不能 `checked:false`；`notes` 写查了什么、结果；
- `related_blocks` 若给出必须存在；`confidence` 如有必须在 [0,1]；
- **不要硬造问题**：全部 facet 查完没发现 → `findings: []` 合法，状态 `pass`；不能确认 → `needs_review`；没查 → `checked:false` 并计入 `unchecked_facets`。
- 类型选择：可被原文/参考列表直接证伪的事实/数字不一致 → `fact_error` 或 `statistics_issue`；引用与参考不符 → `citation_mismatch`；设计/报告缺项 → `method_gap`/`insufficient_evidence`；结论超出证据 → `logical_gap`；规范/披露缺失 → `norm_issue`；纯改进建议 → `suggestion`；需要人判断 → `needs_review`。严重度：`critical`（结论可能无效/学术不端风险）、`major`（需实质修改）、`minor`（小修）、`info`（提示/待确认）。
- 禁止：编造未在稿中出现的引文/数字/参考文献；把“没提到”写成“做了假数据”；把 `needs_review` 写成确定错误；把预检信号当结论。

### Step 4 — 校验（`validate.py`）
- 输出 `review.json`：逐条 finding（含实际 `char_start/char_end` 绝对偏移、`verified`）、facet 状态（`pass/issues/needs_review/not_checked`）、`result_status`（有未查 facet → `partial`；否则有非 needs_review findings → `issues_found`；否则仅 needs_review → `needs_review`；否则 `pass`）、`needs_review`、`unchecked_facets`、`summary`；
- 失败退出 1，按错误逐条修 `findings.json`/`coverage.json` 后重跑。

### Step 5 — 组装（`finalize.py`）
- `evidence.json`：每条 finding 的块/引文/绝对字符偏移/校验结果；
- `revisions.json`：按严重度排序的修改计划（`requires_human_review` 标 needs_review）；
- `facet_status.json`：各 facet 状态、unchecked、needs_review；
- `review_report.md`：若 Agent 写了 `work/review_report.md` 则采用（保持结构、数字与 JSON 一致）；否则自动生成（facet 覆盖表、按严重度排序的 findings：位置+引文+issue+evidence+修订、needs_review、未查/限制、预检信号说明、可复现）；
- `result.json`：`case_id`、`status`/`result_status`/`run_status`、**全部 `output_contract` 字段**自动填充（`review_report`/`findings`/`evidence`/`revisions`/`coverage`/`needs_review`/`result_status`/`summary`/`limitations`/`manuscript`/`auto_checks` 等；其余从 `work/result_fields.json`），外加 `sources`、`uncertainty`、`change_records`、`missing_contract_fields`；
  - 若契约字段里叫 `status`：其值=审查状态（pass/issues_found/needs_review/partial）；否则 `status`=`complete|partial`（运行状态），审查状态在 `result_status`。两者都在结果里；
- `validation.json` 门禁：`case_id`、契约字段齐全、`review_hard_gates_pass`、`every_finding_verified`、`status_consistent`、`needs_review` 带 question、报告存在、覆盖一致、各产物齐全。FAIL 退出 1。

### Step 6 — 交付前自检（30 秒）
1. 每个 facet 都有 `coverage`（checked + notes）；未查的列在 `unchecked_facets` 且 `result_status=partial`；
2. 每条 finding 有块号、逐字引文、issue、evidence、可执行 revision（needs_review 有 question）；
3. `findings.json == result.json.findings` 数字/位置一致；`review_report.md` 与 JSON 一致；
4. 没有把预检信号直接当 finding；没采纳的信号在 notes 有说明；
5. `result.json` 有 case_id、全部契约字段、sources、uncertainty/limitations、change_records；`validation.json.gate == PASS`。

## 3. 异常处理

| 情况 | 处理 |
|---|---|
| 没有稿件文本/PDF 提取失败 | 先按提示用 harness PDF 工具补 `work/extracted/<stem>.txt`；仍失败 → 不编造内容，用已有文本（如有）审查并在 limitations/uncertainty 写明部分未审；`result_status=partial` |
| `case.json` 没有 facets/checklist | 用默认 7 facet（citation_support/numeric_consistency/statistics_reporting/methodology/logical_consistency/reporting_norms/data_integrity），在报告写明来源为 default；仍要逐条给 coverage |
| facet 定义抽象/题目有自定义要求 | 从 `facets.json` 的 `description`/`checklist` 与 `requirements` 取具体检查项；每个 facet 的 notes 写清实际检查了什么；必要时在 `work/result_fields.json` 里加对应字段 |
| 引文找不到 | 回原文复制完整句；不要“凭记忆”写引文；脚本会报 `quote_not_in_block` |
| 参考条目缺失/格式特殊 | `references[]` 可能为空或不全：以稿件 References 段原文为准核对；不确定是否缺失 → `needs_review` 并在 coverage notes 说明 |
| 信号与原文不符（误报） | 不写 finding；在对应 facet `coverage.notes` 写「已核对 S0xx：误报/不在范围」 |
| 无法确认是否为错误 | 用 `needs_review` + `question` + 现有证据；不要升级为 fact_error |
| 时间不够 | 先把所有 facet 写 coverage（未查的 checked:false 并写原因）；为已确认问题写 findings；跑 validate+finalize 保存 `partial`，再补充；不要漏掉 coverage |

## 4. 最小调用示例（合成示例，非正式案例）

`examples/synthetic_case/input/`：`manuscript.md`（约 1.5k 字符、7 块、6 个 section、2 条参考）与 `case.json`（6+1 个 facet、契约 8 字段、`required_finding_fields`）；`examples/example_output/`：完整运行产物（8 条 findings：6 major / 1 minor / 1 info；needs_review 1；unchecked 0；gate PASS）。**示例，不是正式案例答案**。

```bash
python3 scripts/selfcheck.py --work /tmp/msreview-selfcheck
```
自检真实执行 `discover → extract → checks → validate → finalize`，65 条断言覆盖：块切分/章节/参考解析/facet 提取；10 类预检信号（25% vs 18%、n=120 vs 110、p 值无检验/统计量/CI、[3] 无参考、作者-年份—标记不匹配、Figure 1 无 caption、4 个披露缺失、未报告随机化/盲法）；8 条 finding 逐字引文+块号+绝对字符偏移校验；facet 状态（5 issues / 1 needs_review / 1 pass）；evidence/revisions/facet_status/report/result 8 契约字段全自动填；确定性重跑字节一致；7 个负例（伪造引文、未知块、未知 facet、缺 revision、needs_review 无 question、coverage 缺 facet、unchecked facet → partial）与缺契约字段 finalize FAIL。

## 5. 限制与边界
- 只审提供的稿件文本：不联网核验被引文献是否真实支持主张（只能核对稿件自身参考列表与正文标记/作者-年份是否一致）；无原始数据/图片/补充材料时不做数据重算或图像取证；相关判断写入 limitations；
- 预检信号是启发式文本检查（例如“摘要数字未在正文出现”不等于一定错，可能是不同计算/四舍五入），必须人工/Agent 逐条回原文核实；
- 不自动判定学术不端；`critical` 只用于文本内可证实的严重问题（如关键数字矛盾导致结论不成立）；
- 不做期刊格式排版检查（除非 facet 明确要求）；不做查重（只报长句重复信号）；
- facet 抽查笔记依赖 Agent 的 coverage 记录；对未提供的 facet 不会假装检查过（`checked:false`）；
- 未在平台固定隐藏案例上运行，无平台分数；不做“基础 Agent vs Skill Agent”本地对照。

参考：`reference/review_rules.md`（facet/type/severity/证据与修订规则、预检信号清单）、`reference/data_model.md`（稿块/findings/coverage/review/result 结构）、`reference/quality_checklist.md`（交付清单）。
