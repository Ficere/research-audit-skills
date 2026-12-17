# SUBMISSION — 论文逻辑与论证审查：发现问题，也给出证据

## 好任务

**真实问题**：论文审查里最难的从来不是错别字，而是**主张与证据之间的断裂**——结论强度超出
数据、引用不支持所引的那句话、研究设计回答不了研究问题、统计口径与结论相反、引言承诺的
分析在结果里没有交付、讨论用因果表述描述只能说明相关性的设计。现有 AI 审查常见六种失败：
写成摘要复述/通读感想、只定位到章节、把对照/假设/转述误报成作者矛盾、严重度一律“中”、
建议不可执行（“建议补充论证”）、长文截断后仍宣称全文审查、没有可复核记录。

**为什么值得做**：这类审查是审稿、编辑、科研管理者每篇稿件都要做的判断，判断标准是
「问题真实存在 + 能回到原句 + 建议可直接执行」。本 Skill 把「抽取带锚点全文 → 建主张-证据
矩阵 → 六类检查 + 跨章节一致性 → 逐字引文/定位/建议门禁 → 结构化交付」固化成可重复、
可核验的流程；同题 3 个固定案例、平台用基础 Agent 与加载 Skill 的 Agent 对照评测，
增益来自真实运行而非自述。

**边界**：不做文字润色/查重/参考文献格式/数据重算/投稿策略；找不到、读不到的内容标
待复核或未检查，不编造。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、运行契约、Step 0–7
工作流、字段/严重度/误报规则、异常处理与限制，读取后可独立照做）。

**文件清单**（29 个文本文件，约 312 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/probe_env.py` | 环境探测：PDF 路线（pdftotext → PyMuPDF/pdfplumber/pypdf/pdfminer → 内置解析器）、OCR 路线 |
| `scripts/discover_input.py` | 扫描 `/input`：`case_id`、`output_contract` 字段→文件名映射、材料文件 |
| `scripts/extract_paper.py` | PDF/DOCX/HTML/文本/`case.json` 长文本 → 带 `[bNNNN]` 块锚点的全文 + 章节 + 参考文献；识别扫描件/乱码/无稿件 |
| `scripts/scan_signals.py` | 句级锚点 + 候选线索（因果语言×非因果设计、承诺未交付、引用缺失、摘要数字不在正文、p 值缺检验/n、“significant”与 p 矛盾、n 不一致、缩写、缺失章节等） |
| `scripts/validate_findings.py` | 引文逐字匹配、`block_id` 存在、字段枚举、建议可执行性、去重、严重度分布/类别覆盖警告（硬门禁） |
| `scripts/assemble_outputs.py` | 生成 `review_report.md`/`findings.json`/`evidence.json`/`checklist.json`/`claims.json`/`audit_log.md`/`result.json`，按 `output_contract` 映射文件名，做交付门禁 |
| `scripts/auditlib.py` | 文本规范化（NFKC/引号/连字符/空白）、句子切分（缩写/小数保护）、JSON 读写 |
| `scripts/selfcheck.py` | 自造合成案例端到端自检（4 种输入格式 + 负例 + 异常路径） |
| `reference/*.md` | 审查清单（六类+一致性）、严重度三问与五类问题类型、数据 schema、误报防护与范围、报告模板 |
| `templates/*.json` | findings / claims / checklist / run_notes 模板 |
| `examples/` | 合成输入与示例输出（明确标注为合成示例，非正式案例答案） |

**关键设计（针对评分点）**：

- **精确定位**：每个段落有稳定 `block_id`，每条 finding 带 章节 + 页 + 块 + 句序号/句柄；
  `quote` 必须逐字存在于规范化全文（`validate_findings.py` 硬校验），杜绝“章节级”定位。
- **主张—证据对齐**：`claims.json` 区分 `author_claim` / `cited_claim` / `hypothesis`，
  标注 `causal/associative/descriptive` 强度与 `supported/partially_supported/challenged/
  not_assessable`；跨章节承诺（引言/摘要）对照结果/讨论/结论交付。
- **可解释严重度**：critical/major/minor 由三问决定（是否影响主结论 / 是否无需新实验可修 /
  是否影响可复现性），并写 `severity_basis`；脚本检测“严重度扎堆”并提示校准。
- **类型区分**：`error` / `insufficient_evidence` / `norm` / `suggestion` / `unverifiable`；
  待复核条目不会伪装成确定错误。
- **可执行建议**：硬校验拒绝空话（“加强逻辑/补充论证/improve the logic”），要求具体动作
  （改哪句、怎么改、补什么证据/报告、如何降低强度）。
- **误报防护**：专节列出有意对照、明确假设、转述他人、已声明局限、如实报告的不显著结果、
  亚组 n、通用缩写、图表数字等不该报的情形。
- **诚实状态与异常处理**：`ok/partial/blocked/failed`；扫描件尝试 OCR 否则 blocked；
  长文没读全记录 `blocks_read/blocks_total` 与未检查章节；无法获取的引用标 `unverifiable`；
  缺输出契约时自动映射并在 `result.json` 填契约字段。
- **可复用**：所有内容来自运行输入，无案例硬编码；换论文/学科只重跑同一流程；
  脚本仅用 Python 3 标准库。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_paper.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/scan_signals.py" --work "$W"
# 读 paper.txt 全文 → 写 work/findings.json、claims.json、checklist.json、run_notes.json
python3 "$SKILL/scripts/validate_findings.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/`（虚构论文 + `case.json`），示例输出
`examples/example_output/`（`review_report.md` 等；`case_id=SELF-01`，**仅为示例**）。
可直接复现：`python3 scripts/selfcheck.py --work /tmp/audit-selfcheck`。

**适用条件**：有可读文本层或可用 PDF 工具的论文/稿件（PDF/DOCX/TXT/MD，或 `case.json` 内长
文本）；单篇；学科不限（英文/中文模式均覆盖常用线索）。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 outputs/scripts/selfcheck.py --work work` → **`RESULT: PASS (36/36 checks)`**：
   - 抽取：TXT、DOCX（zip+XML）、未压缩 PDF、FlateDecode PDF、`case.json` 内联文本 5 条路线均
     得到 `parse_status=ok` 且文字正确；空 PDF 被识别为不可读（不进入审查）；无稿件时输出
     `status=failed` 的诚实包（仍生成 `result.json` 与列出“未检查项”的报告）。
   - 线索扫描：合成稿上命中 12 条候选，包括 因果语言×横断面设计、承诺未交付、[7] 引用缺失、
     摘要 63% 不在正文、“significant”与 p=0.11 矛盾、p 值缺检验/n。
   - 校验门禁：正例 8 条 findings 通过；负例（伪造引文、泛泛建议“加强逻辑”、不存在的
     `block_id`）分别被拒绝并给出错误原因；重复条目/严重度扎堆/缺类别覆盖会给出警告。
   - 组装门禁：`result.json` 含 `case_id`、全部 `output_contract` 字段、`status`、
     `finding_items`（8 条）、覆盖表、待复核、未检查项；`review_report.md` 含逐条 quote/定位/
     依据/建议；示例输出在 `examples/example_output/`。
2. **确定性**：同一合成输入重复运行，脚本输出一致（无随机/时间因素进入正文，除生成时间戳）；
   引文匹配为规范化后的逐字子串校验，不靠模糊匹配“放行”。
3. **覆盖与防误报设计**：报告显式区分 `not_recorded`（未检查）与 `checked_no_issue`；
   `candidates.json` 的每条线索都带 `verify` 指引，要求人工确认/丢弃，不做“有候选即报错”。

**尚未验证 / 限制（如实说明）**：

- 未在平台的 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数；
- 未在目标评估容器中实跑：本地用 macOS Python 3.14 标准库测试；PDF 用 `pdftotext`/库优先，
  缺失时用内置解析器（已测简单文本 PDF；复杂字体/扫描件需 OCR 或 harness 自带 PDF 工具）；
- 未做“加载 Skill vs 基础 Agent”的本地对照实验——该对照由平台固定案例、3 次重复提供；
  本 Skill 的增益证据来自流程设计（逐字引文门禁、主张-证据矩阵、跨章节承诺检查、
  严重度判据、候选线索扫描）与本地可复核运行，而非自述对比分数；
- 启发式候选线索覆盖英文与常见中文表述，可能漏报语义层面的问题，依赖 Agent 通读全文补齐；
- 图表中的数值/图片不提取；引用无法联网获取全文时只能核对“引用存在与断言类型是否匹配”。
