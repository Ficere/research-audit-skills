---
name: citation-claim-verification
description: 对科研论文/材料做引用与事实核验审查：把主张拆成可核实条目，逐条对照原文具体块、引文、表格与声明，判定完全支持/部分支持/不支持/矛盾/无法判定，按六类（事实核验、引用支持、方法设计、统计报告、论证链、学术规范）给出定位串、逐字引文、严重度与可执行修改建议，并把证据不足的项标为待复核。适用于「核对引用是否支持结论/事实核查/论文质量审查/参考文献与版本是否可靠/摘要与结果数字是否一致/伦理与数据声明是否齐全」等请求；输出 audit_report.md、findings.json、claims.json、evidence.json、run_notes.md 与含 case_id 及 output_contract 字段的 result.json。
---

# 引用与事实核验：发现问题，也给出证据

把论文里的**主张**变成**可复核的审查条目**：每条结论都能指回原文的页码/块、附逐字引文与判断依据；
「引用存在」与「引用支持结论」分开判；材料没写的不算满足，材料外的信息不补造；
无法确认的明确标 `needs_review` 而不是猜。

## 何时使用

- 「这句话的引用真的支持结论吗」「帮我核对这篇论文的数字/样本量/统计报告」「查一查预印本与
  正式版、更正、撤稿」「审查方法设计、论证链、伦理与数据声明」「出一份逐条问题清单」。
- 输入：`/input/case.json` + `/input/task.md` + 材料（PDF/DOCX/TXT/MD/HTML/JSON/CSV、可能的
  图片/表格）；`case.json` 里可能有 `task_instruction`、`output_contract`、审查范围/六类要求。
- 输出：`/app/output/audit_report.md`、`findings.json`、`claims.json`、`evidence.json`、
  `run_notes.md`、`result.json`（必含 `case_id` 与 `output_contract` 每个字段）。

**不适用**：论文润色/翻译/综述写作、重新做数据分析、替作者或期刊下最终学术裁定。遇到这些需求，
在 `uncertainties`/`limits` 说明，不硬凑 finding。

## 不可违反的规则

1. **只认输入**：数字、引文、作者、期刊、DOI、版本、撤稿信息只能来自输入材料；没有的写
   「未报告」或 `needs_review`，不凭记忆补全，不编造 DOI/URL。
2. **逐字定位**：每条 finding 的 `claim_location.quote` 与每条 evidence 的 `quote` 必须在对应
   定位块中逐字出现（校验会忽略空白/大小写变体但不接受改词）。定位串 `S<源>:p<页>:b<块>` 必须
   能解析（用 `locate.py` 预检）。
3. **区分「引用存在」与「引用支持」**：引用条目能解析只算引用存在；支持结论要对照原文内容/摘要/
   转述范围判支持度，出问题必须写 `support_gap`。
4. **六类全覆盖留痕**：事实核验、引用支持、方法设计、统计报告、论证链、学术规范每类都在
   `category_coverage` 给出 `covered` / `no_issue_found` / `not_applicable` + 说明；
   `covered` 必须有同类别 finding。
5. **判定与状态一致**：`issue`（部分支持/不支持/矛盾，严重度 critical/major/minor）、
   `no_issue`（支持/未发现缺陷，severity=none）、`needs_review`（无法判定，severity=none）。
6. **证据不足不升级**：只有摘要/没有原文/撤稿状态查不到 → `needs_review` + `unverifiable`；
   「没找到」不等于「不存在」；外部证据不能单独支撑 `issue`。
7. **具体可执行**：`why` 写清哪句话/哪个数字/哪一步推理；`suggestion` 写清改哪句、补什么证据、
   改什么设计/统计/声明；禁止「完善/加强」类空话。
8. **数值问题给对照**：`statistical_reporting` 的 issue 必填 `quantities[]`（指标、原报告值、
   另处/重算值、说明）。
9. **诚实状态**：缺页、扫描 PDF 抽不出字、材料冲突、输入不全，都写进 `limits`/`uncertainties`，
   状态只能调低不能调高；`result.json.status` 按 `output_contract.status` 枚举（如
   `answered|partial|insufficient_evidence|input_error`）。
10. **不预置答案**：3 个固定案例各自从真实输入运行；不把示例内容/数字当答案。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下材料 |
| 工作目录 | `/app/work`（中间文件：`environment.json`、`inventory.json`、`sources.json`、`materials.txt`、`audit.json`） |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅 Python 3 标准库（PDF 优先 `pdftotext`/`pypdf`/`pdfplumber`/`fitz`，缺失时内置回退；DOCX 用 zip+XML） |
| 输出文件 | `audit_report.md`、`findings.json`、`claims.json`、`evidence.json`、`run_notes.md`、`result.json`；按契约映射文件 |
| 状态 | `answered`（材料可读且已产出审查）｜`partial`（有发现但材料/覆盖不完整）｜`insufficient_evidence`（无可用文本）｜`input_error` |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

记下 `ROUTE pdf_text=…`、`CASE_ID`、`CASE_KEYS`、`CONTRACT_FIELDS`、`STATUS_ENUM`、
`INSTRUCTION` 与文件清单。完整读 `$I/task.md`：审查重点、必查章节、输出字段常写在这里。

### Step 1 — 抽取全部材料为分块文本

```bash
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
```

- `$W/sources.json`：`sources[]`（`source_id`/路径/哈希/页/块）+ `block_index`（`b0001…`→文本）。
- `$W/materials.txt`：带 `[S2:p3:b0014]` 锚点的全文，适合通读。
- 看 `SOURCES / BLOCKS / ERRORS`。PDF 失败按「异常与降级」处理；图片只登记哈希。
- 后续所有引文都从 `materials.txt` / `sources.json` 的块里摘，不要凭印象写。

### Step 2 — 通读材料，列核验清单

逐章读（摘要、方法、结果、讨论、声明、参考文献、表/图注）。先列清单再写 finding：

- 被审查对象：`review_targets`（哪篇/哪个版本/是否预印本/DOI）。
- 待核验主张：引用了某个工作的句子、给出关键数字/比例的句子、方法学关键描述、
  统计报告、论证跳跃处、规范声明处。
- 每类至少各看一遍（`reference/facets.md` 有逐类检查点）。

找位置与预检引文：

```bash
python3 "$SKILL/scripts/locate.py" --sources "$W/sources.json" --search "exact phrase"
python3 "$SKILL/scripts/locate.py" --sources "$W/sources.json" --grep "p\s*=\s*0\.0[0-9]" --limit 30
python3 "$SKILL/scripts/locate.py" --sources "$W/sources.json" --locator S2:p1:b0005 --quote "…"
```

### Step 3 — 写 `$W/audit.json`

按 `reference/audit_schema.md`（模板 `templates/audit.template.json`）写。要点：

- 每条 finding 一个明确判断；`claim_location` 指向主张句所在块并附逐字引文；
  `evidence` 至少一条本地证据（`issue` 必须有），每条附定位 + 逐字引文 + `note`。
- 用 `why` 写判定依据（谁和谁矛盾、引文支持到哪一步、缺什么前提）；
  `suggestion` 写可执行修改。
- 六类 `category_coverage` 与 `review_scope.sections`/`limits` 全部填上；不确定的进
  `uncertainties`，需外部核验的进 `needs_review`。
- 数值类问题填 `quantities`；引用问题填 `cited_work`（+ issue 的 `support_gap`）。
- 契约里本 Skill 标准字段之外的键放 `contract_fields`。

### Step 4 — 校验（硬门禁）

```bash
python3 "$SKILL/scripts/validate_audit.py" --audit "$W/audit.json" \
  --sources "$W/sources.json" --case "$I/case.json"
```

`RESULT: PASS` 才继续。报错按提示修：引文不在块里→用 `locate.py` 重摘；定位错→查
`sources.json`；缺字段/类别→补；状态与判定不匹配→改状态或判定。不要绕过校验手写输出。

### Step 5 — 组装交付物

```bash
python3 "$SKILL/scripts/build_audit.py" --work "$W" --out "$O" --input "$I"
```

生成 `audit_report.md`（摘要/范围/六类覆盖/问题/已核查/待复核/不确定性/运行记录）、
`findings.json`、`claims.json`、`evidence.json`、`run_notes.md`、`result.json`。
`result.json` 始终含 `case_id`、`status`、`result`、`claims`、`uncertainties` 与契约其余字段。

### Step 6 — 交付自检

- `audit_report.md` 有六个类别、所有 finding 的定位/引文/判定/严重度/建议；
- `result.json[case_id]` 与输入一致；`output_contract` 的每个字段都在；
- `run_notes.md` 记了抽取异常与校验警告；状态不高于实际完成度；
- 重跑 `validate_audit.py` 仍 PASS；没有把示例/合成内容写进正式输出。

## 输出契约（result.json）

```json
{
  "case_id": "原样保留",
  "status": "answered|partial|insufficient_evidence|input_error",
  "result": {"review_targets": [], "summary": {}, "findings": [], "report": "audit_report.md"},
  "claims": [{"claim_id": "F01", "category": "...", "claim": "...", "location": "S2:p1:b0005",
              "quote": "...", "verdict": "...", "status": "issue|no_issue|needs_review",
              "severity": "...", "support_basis": [], "suggestion": "..."}],
  "uncertainties": [],
  "findings": [],
  "artifacts": {"report": "audit_report.md", "findings": "findings.json",
                "claims": "claims.json", "evidence": "evidence.json", "run_notes": "run_notes.md"}
}
```

契约里的 `result` / `claims` / `uncertainties` 按上表填；其它键按 `reference/audit_schema.md`
的映射或 `contract_fields` 提供。

## 异常与降级

| 情况 | 处置 |
|---|---|
| PDF 无文字（扫描件） | 用运行时 OCR/PDF 渲染工具转文本另存，`extract_sources.py --only <file>` 重抽；`limits` 注明 OCR 误差；读不到则 `needs_review` |
| 材料只有摘要/缺页 | 只审已有部分，`limits`/`uncertainties` 列缺口；不编造缺失章节 |
| 两个来源冲突 | 各自定位，`verdict=contradicted` 或 `needs_review`；不静默选一个 |
| 只有引文条目没有原文 | 核对条目可解析性与转述范围；数值/版本核验放 `needs_review` |
| 撤稿/更正/版本差异 | 离线一律 `needs_review`，`suggestion` 写查哪个库/标识；有网络工具时填 `external_source` 并留快照 |
| 输入为空/全不可解析 | `status=input_error` 或 `insufficient_evidence`；报告说明原因 |
| 输入超长 | 先审摘要/方法/结果/讨论/声明/表图注；`review_scope` 记未读范围 |
| 图片/表格截图 | 用运行时图像工具读，`why` 写依据；读不到 → `needs_review` |
| 重复运行 | 确定性脚本；不缓存旧 `audit.json` 的结论；同输入同输出 |

更多防误判/防编造规则见 `reference/guardrails.md`；六类检查点见 `reference/facets.md`；
判定/严重度规则见 `reference/verdict_severity.md`；定位与引文核对见 `reference/evidence_locator.md`。

## 自查与示例

- 合成示例：`examples/synthetic_case/`（虚构手稿）+ `examples/example_output/`（完整产物，
  明确标为示例，**不是**任何正式案例答案）。
- 一键自检（跑完整流程 + 16 个负例 + PDF/DOCX 回退测试）：

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /app/work
```

脚本只读 `$I`、只写 `$W` 与 `$O`；不联网、不调用模型、不依赖第三方包。
