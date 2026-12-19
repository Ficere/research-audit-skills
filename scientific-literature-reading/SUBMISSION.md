# SUBMISSION — 科研文献阅读 Skill（`scientific-literature-reading`）

## 好任务：这道题解决什么真实问题，为什么值得做

文献阅读是科研里最高频、也最容易「看起来对但无法回查」的任务：回答问题、抽取字段、翻译段落、
跨文核验、做个小计算。通用 Agent 的典型问题不是答不出，而是：结论没有页码/段落定位、
数值没有出处、把材料没写的东西补猜出来、翻译改数字/术语不一致、把「单点试验无显著变化」
说成「没有影响」。用户要回查原文时成本很高，遇到「材料里没有」时也分不清是**没报告**还是**没搜到**。
本 Skill 把阅读做成**证据先行**的流程：先切块并给每块文件+定位，再按阅读计划逐题作答，
每条结论必须回链到逐字引文与定位，数值必须来自引文或写清推导，不可回答必须说明已核查范围。

## 好作品：方案或 Skill 怎么用，关键流程、输入输出和适用条件

**流程**（详见 `SKILL.md`；纯 Python 3 标准库、无网络）：

1. `probe_env.py` / `discover_input.py`：探测 PDF/DOCX 路线；解析 `case_id`、`output_contract` 映射、
   材料清单；自动识别 case.json 里声明的 `questions`（写入 `questions.json`）。
2. `extract_docs.py`：把材料切成 `[bNNNN]` 块（PDF 优先 `pdftotext`，缺则 PyMuPDF/pdfplumber/pypdf/
   内置流回退；DOCX zip+XML；CSV 按行；TXT/MD 带行号），同时把 case.json 展开成 `case_facts.txt`、
   `case.pretty.json`、`doc_index.json`。
3. `find_evidence.py`：按关键词（字面+BM25）、正则、页码、`--show` 检索/查看块，返回
   `[bNNNN] 文件 | 定位` 与上下文；引文从块中逐字复制。
4. Agent 写 `reading_plan.json`（任务清单、类型、来源、术语表）与 `answers.json`（每题答案、状态、
   逐字证据、定位、推导、边界、不可回答范围）。
5. `verify_answers.py`：门禁——块存在性、引文逐字、`file`/`locator`/`page` 一致、ok/partial 必须有证据、
   unanswerable 必须有 `searched_scope`+`why_unanswerable`、答案数字必须可追溯到引文/问题/推导
   （容许四舍五入与百分数换算）、推导输入必须有出处、翻译数字必须与原句逐一相同且术语表译名出现、
   计划覆盖 case.json 全部问题、不许重复/遗漏答案。
6. `assemble_outputs.py`：渲染八节 `reading_report.md` 与 `reading_plan.json`、`answers.json`、
   `evidence.json`、`source_locations.json`、`uncertainties.json`、`translations.json`、
   `extractions.json`、`result.json`（含 `case_id` + 全部 `output_contract` 字段）；`status` 由门禁填
   （ok/partial/failed）。

**输入输出**：`/input/case.json`、`/input/task.md`、`/input` 材料 → `/app/output`；每个案例从真实
输入运行，不预置答案。**适用**：论文问答、字段抽取、段落翻译、跨文核验、材料是否报告的判断、
小计算与带定位的证据整理。**不适用**：补全材料未报告的数据、领域外推断、替作者裁决真实效应、
给录用结论。

## 好效果：有无对比、效果如何

- **本地端到端自检（可复现）**：`python3 scripts/selfcheck.py --work /tmp/read-selfcheck` →
  `RESULT: PASS (65/65 checks)`。合成案例：2 篇虚构论文 + CSV + 动态生成的最小 PDF 附录，6 个任务
  （QA 处理与结果、结构化抽取、材料未报告的费用题、带术语表的翻译、跨文结论核验、Shannon 前后差值计算）。
  跑通 抽取→检索→门禁→组装；18 个负例分别触发预期拦截（引文非原文、无证据、数字无出处、坏块号、
  无页码却填 page、不可回答无范围、计划漏问题、类型非法、缺摘要、翻译改数字、术语表缺译名、漏答案、
  重复答案、推导输入无出处、case_id 不符、未知问题、partial 无限制、定位不符）；缺计划/答案时输出
  `status=partial` 的诚实包并报 `E_PLAN_MISSING`/`E_ANSWERS_MISSING`。示例见 `examples/`
  （`case_id=SELF-READ-01`，非正式案例；PDF 为二进制，故示例目录只放文本材料，PDF 由自检临时生成）。
- **相对基础 Agent 的设计增益（待平台对照验证，非自评分）**：把「凭印象作答」改成硬约束：
  ① 引文必须逐字且定位一致（含页码校验）；② 答案数字必须有出处或显式推导（`E_UNGROUNDED_NUMBER`）；
  ③ 不可回答必须给出已核查文件/检索词，区分「未报告」与「不存在」；④ 翻译数字不变+术语表一致；
  ⑤ 计划必须覆盖 case.json 全部问题。命令留痕、`validation.json`、`evidence.json` 可逐条复核。
  **未在平台隐藏案例上运行、未提交评测，本文不声称平台分数或已完成的 A/B 对照**；平台对照由组织方
  用固定案例生成，可通过 trace 中每案例的命令与门禁结果复核实际行为。
- **生态**：脚本无案例硬编码；schema/规则/模板/合成示例在 `reference/`、`templates/`、`examples/`；
  `GITHUB_URL.txt` 指向公开仓库目录，未登录可打开；其他团队可复用块提取、证据检索与门禁做自己的阅读任务。

## 资源与限制

- 文件：`SKILL.md`、`SUBMISSION.md`、`GITHUB_URL.txt`、`scripts/`（8 个 py）、`reference/`（3 个 md）、
  `templates/`（2 个 json）、`examples/`（合成案例+示例输出）；全部文本文件（示例不含 PDF），无符号链接；
  ≤50 文件、单文件 ≤500KB、总计 ≤2MB。
- 依赖：Python 3.8+ 标准库；PDF 文本优先 `pdftotext`，缺失时回退 PyMuPDF/pdfplumber/pypdf/PyPDF2/内置流
  （内置流不解析复杂排版/表格/公式、无页码，定位记为 `stream`）；扫描件需环境提供的 OCR 工具，读不出
  如实写限制。不联网。
- 数字追溯是保守规则：改写/换算/推导必须通过引文或 `derivation` 显式给出；不替代领域专家判断。
