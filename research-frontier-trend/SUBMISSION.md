# SUBMISSION — 研究前沿与趋势分析 Skill（`research-frontier-trend-analysis`）

## 好任务：这道题解决什么真实问题，为什么值得做

科研人员判断一个方向「现在做到哪、往哪走、哪里还空着」，不能靠一次检索或把前十条结果排成清单：
产出量在哪些年份抬升/回落、主题如何出现/合并/分裂/衰退、各阶段的代表作是谁（尤其长尾里的方法首创）、
哪些问题被反复提出却仍无可靠答案——这些都需要**可复算的时间口径、主题归并证据、分阶段代表作口径和
带排除证据的空白判断**。现有 Agent 的典型失败是：把关键词热度当趋势、把换术语当新兴主题、把总被引
当代表作、把「没检索到」当研究空白、不写年份口径。本 Skill 把这条高频、可检查的任务做成可复跑的
工作流：输入（case.json + task.md + 材料）→ 结构化分析 → 确定性统计/门禁 → 可复核报告与机器可读产物。

## 好作品：方案或 Skill 怎么用，关键流程、输入输出和适用条件

**流程**（详见 `SKILL.md`；纯 Python 3 标准库，无网络依赖）：

1. `probe_env.py` / `discover_input.py`：探测 PDF/DOCX 路线；读 `case_id`、`output_contract` 并映射到
   输出文件；列出材料。
2. `extract_corpus.py`：把 case.json 中文献记录表（title+year+keywords/type/citations…）递归识别并归一化到
   `corpus.json`（无记录表时按文档回退）；把全部材料切成带文件+定位的 `[bNNNN]` 文本块（PDF 优先
   `pdftotext`，缺则 PyMuPDF/pdfplumber/pypdf/内置流回退；DOCX 用 zip+XML）。
3. Agent 按 `reference/analysis_schema.md` 写 `analysis.json`：研究问题/检索范围/纳排、时间口径与 caveats、
   `term_map` 同义归并、阶段划分、分阶段代表作（多口径+非被引口径）、空白（scope+已检查工作+排除理由+
   穷尽性+边界）、冲突、数值 claim、事实/推断/未知、局限。
4. `trend_stats.py`：确定性复算年度/类型/阶段计数、替代年份口径位移、主题首末年/分阶段计数/状态
   （emerging/growing/stable/declining/sparse，规则透明）、共现合并候选、代表作候选（阶段内被引序/首现主题）、
   主题×对象/尺度矩阵、逐条 claim 复算。
5. `validate_analysis.py`：门禁（40+ 规则）：期间覆盖与不间断、代表作≥2 口径且含非被引口径、全篇有长尾/
   首创/方法/边界工作、空白必须有 scope+existing_work_checked+why_not_covered+boundary、禁止全球性空白断言、
   每条引用可解析（`bNNNN`/`bNNNN#逐字引文`/`case.json#路径`）、claim 复算一致、事实/推断/未知三列。
6. `assemble_outputs.py`：渲染十节 `trend_report.md` 与 `year_counts.json`、`topic_evolution.json`、
   `representative_works.json`、`gaps.json`、`claims.json`、`uncertainties.json`、`evidence_matrix.csv`、
   `result.json`（含 `case_id` + 全部 `output_contract` 字段）；`status` 由门禁决定（ok/partial/failed）。

**输入输出**：输入是 `/input/case.json`、`/input/task.md` 与材料；输出在 `/app/output`，每个案例由真实输入
运行得到，不预置答案。**适用**：文献趋势/前沿扫描、主题演化、分阶段代表作、空白评估、选题讨论；
**不适用**：替用户执行真实数据库检索、写论文、因果推断、把检索排序当前沿。

## 好效果：有无对比、效果如何

- **本地端到端自检（可复现）**：`python3 scripts/selfcheck.py --work /tmp/trend-selfcheck` →
  `RESULT: PASS (67/67 checks)`。合成案例（虚构 2016–2024 水稻冷害与根系微生物组 14 条记录：1 条社论被排除、
  1 条 online_year 与 year 不同、3 组同义主题、2 条预印本、1 条综述、1 条缺被引、1 组冲突证据、2 条边界空白）
  完整跑通 抽取→统计→门禁→组装；17 个负例分别触发预期拦截（错误数字、空白无排除证据、空白过度声称、
  代表作仅被引口径、阶段不覆盖、坏引用、术语重复映射、排除未知记录、缺事实/推断/未知、口径 caveats 为空、
  空白 scope 为空、全引文口径、空白引用未知记录、缺阶段、冲突无证据等）；缺失 `analysis.json` 时输出
  `status=partial` 的诚实包并写明原因。示例输出见 `examples/`（`case_id=SELF-TREND-01`，非正式案例）。
- **相对基础 Agent 的设计增益（待平台对照验证，非自评分）**：把易错的四件事变成硬门禁与可复算量——
  ① 年份口径与替代口径位移被量化；② 主题先归并后计数，未归并标签/合并候选可见；③ 代表作禁止被引单口径，
  必须含长尾/首创/方法/边界；④ 空白必须有排除证据与边界，全球性断言直接拒绝。每一步运行留痕（命令输出、
  `validation.json`、`stats.json`、`claims_check`），可逐条复算复核。**未在平台隐藏案例上运行，未提交评测，
  本文不声称任何平台分数或已完成的 A/B 对照**；平台对照由组织方用固定案例生成，可通过 trace 中每个案例的
  命令与门禁结果复核本 Skill 的实际行为。
- **生态**：脚本无案例硬编码；方法/规则/模板/合成示例在 `reference/`、`templates/`、`examples/`，其他团队可
  直接复用脚本与门禁做自己的语料；`GITHUB_URL.txt` 指向公开仓库目录，未登录可打开。

## 资源与限制

- 文件：`SKILL.md`、`SUBMISSION.md`、`GITHUB_URL.txt`、`scripts/`（8 个 py）、`reference/`（4 个 md）、
  `templates/`（1 个 json）、`examples/`（合成案例+示例输出）；全部文本文件，无二进制、无符号链接；
  ≤50 文件、单文件 ≤500KB、总计 ≤2MB。
- 依赖：Python 3.8+ 标准库；PDF 文本优先 `pdftotext`，缺失时依次回退 PyMuPDF/pdfplumber/pypdf/PyPDF2/
  内置流（无页码时定位标 `stream`）；无法解析的文件如实记入 `materials.json` 与报告限制，不编造内容。
- 不联网；不做显著性/因果推断；记录表 schema 极特殊时需在 `record_annotations` 手工映射并给证据块。
