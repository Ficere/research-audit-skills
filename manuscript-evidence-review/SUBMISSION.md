# SUBMISSION — 论文质量审查：发现问题，也给出证据

## 好任务

**真实问题**：投稿前审查要同时看引用是否支持主张、数字是否前后一致、统计报告是否完整、方法/随机化/盲法/样本量是否交代、披露是否齐全、结论是否超出证据。人工审查慢且易漏，自动工具又常把“不确定”写成“确定错误”、把启发式提示当结论、或引文对不上原文。本题（`challenge-398dc732`，Scientific Manuscript and Evidence Review Skill）公开范围说明：用完整论文全文替代旧的短摘录，每个案例有自己的具体审查 facet、typed findings 与 evidence/revision 要求，**不预设或强加缺陷结论**。做成 Skill 后平台会在 3 个固定案例上比较加载前后的结果。

**为什么值得做**：可复核的审查必须做到「问题 → 原文块/字符位置 → 逐字引文 → 为何算问题 → 怎么改」，并明确区分 `fact_error / citation_mismatch / statistics_issue / method_gap / insufficient_evidence / logical_gap / norm_issue / suggestion / needs_review`。本 Skill 把它固化为 `extract（块锚定）→ checks（可复算预检信号）→ validate（逐字引文/类型/facet 覆盖硬门禁）→ finalize（证据+修订计划+报告+result.json）` 的流程，而不是让模型自由发挥。

**边界**：只审提供的稿件文本；不联网核验被引文献是否真的支持主张、无原始数据/图片/补充材料时不做重算或图像取证；预检信号只是提示、必须回原文核实；不自动判定学术不端；不预设必须有问题（0 条 findings 合法，未查的 facet 诚实标 `checked:false`）。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、运行契约、Step 0–6、type/severity/证据/修订规则、预检信号用法、异常表、限制）。资源：34 个 UTF-8 文本文件，约 310 KB。

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 主流程、每步命令、块锚定/引文规则、typed findings、coverage/状态、异常处理、限制 |
| `scripts/common.py` | 契约字段展开、case_id、JSON/哈希、空白/大小写/标点归一化的逐字引文校验 |
| `scripts/discover.py` | 输入清单 + sha256 + `output_contract` 字段 + 任务提示（只读） |
| `scripts/extract.py` | 稿件定位（case 内嵌/PDF/DOCX/HTML/TeX/MD/TXT）；PDF 依次尝试 pdftotext→pypdf→pymupdf→预提取；章节识别、段落块切分（超长按句切 ≤1000 字符）、字符偏移/行号、参考条目解析；**审查 facet 与 requirements 抽取**（每个案例不同）；输出 `manuscript.json` / `manuscript_blocks.txt` / `facets.json` |
| `scripts/checks.py` | 确定性预检：摘要数字/n 未在正文、p 值无检验/统计量/CI、引用标记无参考、作者-年份与标记不符、参考从未被引、图表引用无 caption、披露缺失、未报告随机化/盲法、重复长句；给出 `numbers` 汇总；**只产信号，不产 findings** |
| `scripts/validate.py` | 硬门禁：facet 合法、type/severity 枚举、block 存在、引文≥6 字符逐字子串、issue/evidence、非 needs_review 必须有可执行 revision、needs_review 必须有 question、related_blocks 存在、confidence 范围、coverage 全 facet 且 checked 布尔、有 findings 的 facet 必须 checked；计算字符偏移、facet 状态、`result_status` 与 summary |
| `scripts/finalize.py` | 生成 `evidence.json`（逐条块/引文/绝对偏移/verified）、`revisions.json`（按严重度排序的修订计划）、`facet_status.json`、`review_report.md`（或采用 Agent 写的版本）、`result.json`（契约字段自动填充 + sources/uncertainty/change_records）与 `validation.json` 门禁 |
| `scripts/selfcheck.py` | 合成稿件端到端自检（65 条断言，含 7 个负例 + 确定性） |
| `reference/review_rules.md` | 块/引文规则、facet/状态、type/severity 定义、预检信号表、输出规则 |
| `reference/data_model.md` | 输入别名、中间/输出结构、契约字段自动映射、evidence/revisions 条目 |
| `reference/quality_checklist.md` | 交付前清单 |
| `templates/*.json` | findings / coverage 模板 |
| `examples/synthetic_case/` | 合成稿件 + case（7 facets、契约 8 字段） |
| `examples/example_output/` | 真实运行产物（示例，非正式答案） |

**关键设计（逐条对应评分点）**：
- **任务完成度**：facet 来自 case（每题不同），每个 facet 必有 coverage；`finalize.py` 自动填充 `review_report/findings/evidence/revisions/coverage/needs_review/result_status/summary` 等契约字段，缺字段 FAIL；`case_id` 必有；`status`/`result_status`/`run_status` 语义分明。
- **结果正确性**：finding 必须锚定真实块并含逐字引文（空白/大小写/标点归一后子串校验，≥6 字符）；type/severity/facet 枚举；绝对字符偏移自动计算并写入 evidence；`status_consistent` 由 findings 与 checked 重新推导；`needs_review` 不得当成错误；`fact_error` 等必须有 evidence + 可执行 revision。
- **结果完整性**：typed findings 覆盖事实/引用/统计/方法/证据不足/逻辑/规范/建议/待复核；预检信号覆盖数字一致性、引用-参考匹配、统计报告、图表引用、披露、随机化/盲法、重复句；`unchecked_facets` 与 `limitations` 让未查/未验证项显式可见。
- **可核验性**：稿件 sha256、块 id/字符范围/行号、每条的 `quote + char_start + char_end + verified`、预检 `numbers`（百分比/n/p 值/引用标记/参考 id/图表提及与 caption）、`auto_checks.signals` 全部在产物；重跑 deterministic；报告数字与 JSON 一致。
- **使用增益**：把「读契约 → 抽块 → 预检 → 逐块审查+覆盖 → 硬门禁 → 证据/修订/报告/结果」固化为固定命令；预检先给出可复算线索，减少漏查；门禁防止引文错位、facet 漏查、把不确定写成错误。
- **创新增益**：块锚定+字符偏移+逐字引文三重定位；把「预检信号」与「findings」严格分层并强制在 coverage notes 说明未采纳信号；`status` 按 findings/checked 重新推导而非自填；支持每案例自定义 facet；处理 case 内嵌/Pdf/DOCX/HTML/TeX 多来源且不编造。
- **可靠体验**：PDF/DOCX/HTML 多级回退并在失败时明确提示用 harness 工具补文本；缺稿件/缺 coverage/引文错位都有可操作报错；脚本仅标准库、路径参数化、幂等；`--allow-missing` 不隐藏缺失。
- **生态贡献**：规则/模板/示例/自检/数据模型齐全；换稿件/换 facet 只需改 `findings.json`/`coverage.json`；无案例硬编码。

**最小调用示例**（合成，非正式案例）：
```bash
SKILL=/skills/weekly-skill; I=/input; W=/app/work; O=/app/output
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/discover.py" --input "$I" --output "$O"
python3 "$SKILL/scripts/extract.py"  --input "$I" --work "$W"
python3 "$SKILL/scripts/checks.py"   --work "$W"
# 逐块阅读 $W/manuscript_blocks.txt + $W/auto_checks.json + $W/facets.json
# 写 $W/findings.json 与 $W/coverage.json（模板见 templates/）
python3 "$SKILL/scripts/validate.py" --work "$W"
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```
示例在 `examples/`（`SELF-MSR-01`，自造稿件）。

**适用条件**：输入提供论文/稿件文本（PDF/DOCX/HTML/TeX/MD/TXT 或 case 内嵌）与审查要求（facet/checklist/requirements）；要求逐条问题+位置+证据+严重度+修改建议、区分类型与待复核；Python 3.9+ 仅标准库（PDF 可选依赖 pdftotext/pypdf/pymupdf）。

## 好效果

**本地真实执行证据（合成自备案例，非隐藏/正式案例）**：
`python3 outputs/scripts/selfcheck.py --work work/selfcheck` → **`RESULT: PASS (65/65 checks)`**：
1. **抽取**：1.5k 字符稿件 → 7 块/7 sections（标题+Abstract/Intro/Methods/Results/Discussion/References），
   参考 [1]/[2] 解析，7 个 case facets 全部识别（`case.json#review_facets`），标题行不入块；
2. **预检**：14 条信号——`abstract_number_not_in_body`(25% vs 18%)、`abstract_sample_size_not_in_body`
   (120 vs 110)、`p_value_without_test`、`p_value_without_test_statistic`、`p_value_without_uncertainty`、
   `citation_marker_without_reference`([3])、`citation_marker_author_year_mismatch`(Smith 2019 vs [2] Jones 2020)、
   `figure_or_table_ref_without_caption`(Figure 1)、4 条 `missing_disclosure`、`allocation_blinding_not_reported`；
   `numbers` 汇总含百分比 {18:1, 25:1}、n、p 值、引用标记/参考 id、图表提及/caption；
3. **findings 门禁**：8 条（major 6 / minor 1 / info 1；statistics_issue 3、citation_mismatch 2、method_gap 1、
   norm_issue 1、needs_review 1），全部逐字引文通过、块存在、字符偏移落在对应块内（如 F001 B0001 188–252）；
4. **覆盖/状态**：7 facet → numeric_consistency/citation_support/statistics_reporting/methodology/reporting_norms = issues，
   logical_consistency = needs_review，data_integrity = pass；`result_status=issues_found`、needs_review=[F008]、
   unchecked=[]；
5. **组装**：`evidence.json` 8 条全 verified + 绝对偏移；`revisions.json` 8 条（1 条 `requires_human_review`）；
   `review_report.md` 含 facet 表、逐条位置/引文/issue/evidence/修订、needs_review、信号说明；`result.json`
   8 个契约字段自动填充、`status=complete`、`result_status=issues_found`、`run_status=complete`、sources/limitations 齐全；
6. **负例与确定性**：伪造引文→`quote_not_in_block`、未知块→`unknown_block_id`、未知 facet→`unknown_facet`、
   fact_error 缺 revision→`suggested_revision_missing`、needs_review 缺 question→`needs_review_question_missing`、
   coverage 缺 facet→`facet_missing_in_coverage`、facet 标未查→`result_status=partial` 且 gate 仍 PASS、
   契约含不可产出字段→finalize FAIL；重跑 manuscript/auto_checks/review 字节一致。

**尚未验证 / 限制**：
- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；未做本地「基础 Agent vs Skill Agent」对照（由平台产生）；
- 隐藏案例的 facet 名称/字段要求/稿件格式未公开：`extract.py` 从 `review_facets|facets|checklist|review_requirements|requirements`
  抽取 facet，并为常见契约字段提供自动映射；若字段名或 facet 形态特殊，Agent 需按 `facets.json`/`discover.py`
  的 `contract` 在 `findings.json`/`coverage.json`/`result_fields.json` 中组织；facet 名不在 facets 中会被 validate 拒绝；
- 只审提供文本：不联网核验外部文献/原始数据/图片；预检信号是启发式（摘要数字未在正文可能是四舍五入/不同计算），
  必须回原文核实；本机无 pdftotext/pypdf/pymupdf，自检用 MD 稿件；真实 PDF 场景若工具缺失，按 SKILL 用 harness
  PDF 工具补 `work/extracted/<stem>.txt`，否则如实标提取失败/部分未审。

## GitHub

`GITHUB_URL.txt` → `https://github.com/Ficere/research-audit-skills/tree/main/manuscript-evidence-review`（团队公开仓库新目录；未登录 200 复核；入口 `SKILL.md`）。
