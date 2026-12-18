# SUBMISSION — 开题报告与研究计划书（七要素对齐 + 计划可行性 + 证据映射）

## 好任务

**面向的场景**：研究生/博士后/导师要在基金申请、开题答辩、组会前完成一份开题报告与
研究计划书。输入是课题指南/申报要求（周期、经费、人员/数据条件、伦理要求、截止日期）、
前期数据（效应量、显著性、样本量、平台）、文献与组内讨论；要求产出**研究背景与问题缺口、
研究问题、研究目标、技术路线、阶段计划、风险与备选方案、预期成果**七要素齐全、
彼此一一对应、落在给定周期与资源内、关键论断与引用可追溯的可编辑文稿（Word/Markdown）
与来源映射记录。

**为什么值得做**：真实开题写作最容易出的四类问题：①立不住——把领域综述当背景、研究
问题宽泛不可证伪；②对不上——目标、路线、验证方式与问题各写各的，风险与成果对不上；
③排不开——阶段计划超出周期/经费、里程碑与样本量/入组速度矛盾；④说不清——关键论断与
引用不一一对应、风险没有触发信号与备选方案、材料缺口被含糊掩盖。通用 Agent 能写「像
开题」的长文，却很难稳定做到结构对齐、数值一致、预算可核、引用可查。本 Skill 用
`proposal.json` 单一事实源 + 结构/对齐/可行性/证据门禁 + 可编辑 Word/Markdown/预览输出，
把这些变成可检查、可复跑的流程。

**明确不处理**：不做文献检索/综述整合（只核验材料里的引用）；不做实验方案可行性审查
（相邻 Skill）；不做论文语言润色/格式排版；不替作者做科学新颖性判断（人工确认项写入
change_log）；不编造材料外数据或引用。

## 好作品

- **入口 `SKILL.md`**：frontmatter 含 `name`/`description` 与中英文触发词；正文给硬不变量、
  运行契约、Step 0–7 可复制命令、四步写作口径（立得住/对得上/排得开/说得清）、异常表、
  环境降级、限制与最短落地顺序。
- **单一事实源 `proposal.json`**：`constraints`（周期/预算/人员/数据/伦理/截止 + 来源）
  与七要素、预算项、引用、论断证据、change_log；schema 见 `reference/proposal_model.md`。
  渲染器只读它；改内容 = 改它再重渲染。
- **约束与证据抽取 `extract_proposal.py`**：从指南解析周期（24 个月/2 年）、预算
  （60 万元→600000 CNY）、伦理要求、人员/数据条件、截止日期；从前期数据/文献抽候选
  引用（DOI/URL/作者年份）与带数字的事实行（每条 `file#Lx`）；输出 `extracted_proposal.json`
  与只填了约束的 `proposal.draft.json`，**不替你编科学内容**。
- **结构 + 对齐 + 可行性 + 证据门禁 `validate_proposal.py`**：
  - 七要素必填；问题 1–3 个且必填 `falsifiable`；目标必填 `metric/threshold/sample/
    control/timepoint` 并 `maps_to` 问题；
  - 每个问题有目标、每个目标有成果、每个问题被工作包覆盖、每个工作包有里程碑；
  - 工作包有输入/方法/输出、依赖无环；里程碑月份 ≤ 周期；目标/成果/风险决策月 ≤ 周期；
  - 预算合计 ≤ `budget_total`、金额为数字、月数 ≤ 周期、缺上限报错；预算 <30% 上限警告；
  - 风险覆盖 `data/method/schedule/ethics(或 compliance)` 且每条有 `trigger/impact/
    fallback/decision_point`；
  - 证据：`citation` 必须在引用列表、`source_data` 回读源文件核对 `quote`（改写/编造
    直接拦住）、`assumption/judgment` 必须写 `why`；未核验引用与孤立 claim 警告。
- **可编辑合成 `render_proposal.py`**：
  - `proposal.markdown`：11 个编号章节 + 表格（问题/目标/工作包/里程碑/预算/风险/成果/
    论断证据/引用），`[K…]`/`[C…]` 证据标记；
  - `proposal.docx`：真实 Word（Heading 1/2、List Bullet、Table Grid 表格；Arial Unicode/
    Microsoft YaHei；核心属性），可在 Word 继续改；
  - `preview.png`（+`preview_p2.png`…）：Pillow 按 A4 真实排版的页面预览（标题/章节/
    表格/页脚页码）；
  - `proposal.pdf`：LibreOffice 可用时 docx→pdf（文字可选），否则 Pillow 页面图 PDF；
  - `evidence_map.json`：claim→evidence→citation/source 映射与引用使用表。
- **交付门禁 `finalize.py`**：支持字段→说明与字段→路径两种契约；回填 `deliverable`
  （proposal.md）、`preserved_facts`（有引文/源数据的论断）、`evidence_map`、`change_log`、
  `case_id`/`status`/`sources`/`exceptions`；生成 `changes.md` 与 `change_log.json`；
  核对 md 标题+11 章节、docx 为合法 zip 且有 document.xml/≥15 段落/≥3 表格、preview 非
  空白 ≥600px、PDF `%PDF` 且 ≥1 页、`validation_report.ok`。
- **可复用资源**：`reference/` 4 篇（proposal schema、写作口径、输入输出契约、质量清单）、
  `examples/` 合成材料+proposal+示意输出、`selfcheck.py`（端到端 + 16 个反例门禁 +
  Markdown/证据映射确定性）；公开 GitHub 目录。
- **可靠体验**：每步一条命令可独立重跑；异常表覆盖缺周期/经费、周期过短、指标不可达、
  引用无法获取、学科规范冲突、缺 python-docx/Pillow/LibreOffice、扫描版 PDF、材料矛盾、
  预算超限、时间不够先保交付；每步先落盘。

## 好效果

**实际做过的验证**（全部本地、合成自备样例，不涉及平台隐藏案例）：

1. 一键 `scripts/selfcheck.py`：合成开题案例（指南：24 个月/60 万元/2 博士生+1 博士后/
   12 例配对样本/伦理审查/截止 2027-03-31；前期数据：log2FC=1.8 p=0.004、生存率
   52% vs 71%、每组 64 例功效、约 6000 细胞/样本；3 条合成引用）→
   `read_case → extract_proposal → validate_proposal → render_proposal → finalize`
   全链路 PASS：2 问题 / 3 目标 / 3 工作包 / 4 里程碑 / 4 风险（data/method/schedule/
   ethics）/ 3 成果 / 6 预算项（合计 560,000 ≤ 600,000）/ 8 论断 / 3 引用。
2. **提取**：`extract_proposal.py` 从指南解析出 24 个月、600,000 CNY、ethics_required、
   人员/数据/截止与 3 条引用候选；`proposal.draft.json` 生成。
3. **成稿**：`proposal.md` 11,902 bytes、11 章节齐全；`proposal.docx` 7 个表格、260 段落；
   `preview.png` 1654×2339（3 页预览，运行时生成）；`proposal.pdf` 3 页（运行时生成）；
   `evidence_map.json` 8 条论断映射；`result.json` 回填 `deliverable=proposal.md`、`preserved_facts` 6 条、
   `evidence_map`、`change_log` 7 条、`status=completed`。
4. **确定性**：同 `proposal.json` 两次渲染，`proposal.md` 与 `evidence_map.json` 的
   sha256 一致（`selfcheck.py` 内置断言）。
5. **门禁反例（16 个全部拦住）**：预算超限、里程碑超周期、问题无目标、问题不可证伪、
   目标缺指标、风险缺触发信号、风险缺伦理类、成果未映射目标、引用不在列表、源数据摘录
   与来源行不符、缺七要素、证据类型非法、有预算项但缺预算上限、缺周期、工作包依赖环、
   目标时间点超周期。
6. **人工目视**：打开 `preview.png` 检查标题/摘要/七要素/表格/页码正常；发现预览里
   Markdown 粗体标记 `**` 原样显示，已改为渲染时剥离标记后复验。

**尚未验证 / 限制**：

- 未在平台隐藏案例上运行（只见本题 `task.md`、`example-input.json` 契约形态）；
- 未在目标 Docker 镜像实跑：本地 bundled Python 3.12 + python-docx 1.2.0 + Pillow 12.3；
  无 LibreOffice，所以 `proposal.pdf` 是 Pillow 页面图 PDF（可打开可打印，文字不可选）；
  `proposal.docx` 为真实可编辑 Word；
- 预览 PNG 是排版近似，不同 Word 版本渲染可能略有差异（以 docx 为准）；
- 合成样例引用 C1–C3 为虚构且 `verified=false`（已列入 uncertainties）；
  `examples/example_output/` 仅为**示意输出**，不代表正式案例结果；未提交，无平台分数。
