# SUBMISSION — 学位论文与长文档写作｜可控改稿工作台

## 好任务

**面向的场景**：学位论文、基金申请书、长篇报告在导师/评审返修阶段的高频工作：
给定一份分节可编辑原稿和一份写明「这次只改哪几段、要留下什么回执」的工作单，
作者需要在**不破坏原文**的前提下，为目标段落补上有依据的编辑批注，逐条决定接受/
拒绝，能对比版本、能回退并重放，最后交出可继续编辑的稿件、来源映射和改动日志。

**为什么值得做**：长文档改稿最容易出三类事故——改着改着把原文条件/数字/引用弄丢；
不知道哪处改动被接受、哪处被拒；想回退时没有版本记录。靠通用对话改稿既不可控也不可
核验。本 Skill 把「块级原文模型 → 精确引文门禁 → 逐条裁决 → 版本快照 → 交付门禁」
固化成可复跑流程：原文零改动、批注可逐条回溯、非法操作不脏状态、旧版本永久保留。

**明确不处理**：不代写整篇论文/综述，不新增实验或补造数据，不做文献检索/格式转换，
不处理无法 OCR 的扫描件（如实报告，不猜内容）。

## 好作品

- **入口** `SKILL.md`：frontmatter 含 `name`/`description` 与中英文触发词；正文给出
  7 条不变量、运行契约、Step 0–7 可直接复制的命令、批注写作规则、输出契约、异常表、
  环境与预算、交付前自查和常见坑。
- **脚本分工**（全部 Python 3 标准库；无第三方依赖）：
  - `probe_env.py`：探测 Python/外部工具/模块/字体；
  - `read_case.py`：发现 case、稿件与工作单，生成 `case_facts.json`、`source_index.json`、
    `target_scan.json`（含每个 target id 在材料中的出现位置）；
  - `mslib.py`：Markdown/TXT/HTML/LaTeX/DOCX/PDF 抽取、块模型（显式 ID 标记、标题/
    表格/公式/代码/列表）、引文/图表引用/数字提取、术语变体与近似重复扫描；
  - `revision.py`：`import / propose / accept / reject / reapply / compare / rollback /
    status / verify / fault-demo`；每次成功操作落一个 `vNNN` 快照；校验失败 exit 2、
    JSON 错误、**不写任何状态**；`fault-demo` 自动演练 5 类非法操作并记录前后 state 哈希；
  - `audit.py`：目标段落的原文/邻居/相关块/数字/引用/图表编号证据包 + 跨章节候选问题
    （拼写/复合词变体、重复定义、近似重复段、引用编号缺口、跨引用目录、数值冲突候选）；
  - `finalize.py`：交付门禁（原文哈希不变、引文仍可验证、target 覆盖）→ 写原稿/修订稿/
    证据映射/改动日志/保真记录/版本差异/HTML 预览/清单/`result.json`（`case_id` + 每个
    `output_contract` 键）；
  - `selfcheck.py`：合成案例端到端 64 项断言，包括非法操作状态不变、回滚/重放、确定性。
- **单一事实源**：块模型 + change 记录 + 版本快照。批注只能追加为显著标记的
  `Editorial annotation` 块，原文块文字永不改写；`preserved_facts.json` 记录每个块的
  sha256 与 `blocks_mutated=0`。
- **可复用**：无案例硬编码；换稿件只需改输入/目标映射；示例输入、示例输出、参考文档
  与自检脚本都在公开目录；`reference/` 给出输入输出契约、状态模型、批注政策与质量清单。

## 好效果

**实际做过的验证**（全部本地、合成自备案例，不涉及平台隐藏案例）：

1. `PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work` →
   **`RESULT: PASS (64/64 checks)`**。合成稿件 15 块（含标题/段落/表格/引用/公式风格
   内容），工作单目标 `C01-P002`（结果段：41.2 vs 33.8 MPa，固定 210 °C/0.2 mm，单批次）
   与 `C01-P057`（限制段：n=6、未测蠕变/吸湿、手动填充）。
2. 全链路：`read_case` 找到 case/2 个 target/稿件 → `import` v001（2/2 target 解析）→
   `audit` 检出拼写变体与复合词变体 → propose 坏引文/未知目标/过短文本均 exit 2 且
   `state.json` 哈希不变 → propose `CHG-001`/`CHG-002` → accept `CHG-001`、reject
   `CHG-002`（带理由）→ `compare v001→v005`：`blocks_modified=[]`、
   `annotations_added=["CHG-001"]` → `fault-demo` 5 类非法操作全部 `state_unchanged` →
   `rollback v003`（两 change 回到 proposed）→ `reapply CHG-001` → 重新 reject `CHG-002` →
   propose/accept `CHG-003`（目标 2 的新限制批注）→ `verify ok` → `finalize --strict`
   `status=ok`（2/2 target 覆盖）。
3. 交付断言：修订稿保留所有目标原文并只出现 `CHG-001`/`CHG-003` 的显著批注块；
   被拒的 `CHG-002` 不进修订稿但完整留在 `change_log.json`；`preserved_facts.blocks_mutated=0`；
   `evidence_map.all_quotes_verified=true`（2 条批注、4 条精确引文）；`version_diff`
   无原块文本修改；HTML 预览含目标块 ID、批注与证据、不含被拒内容；`result.json` 含
   `case_id` 与 5 个 `output_contract` 键；重复 `finalize` 所有文件字节一致。
4. 真实产物：`examples/example_output/` 是由 selfcheck 生成并复制过来的文本输出
   （修订稿/原稿/证据映射/改动日志/保真/差异/预览/`result.json`），不是手写示意。

**尚未验证 / 限制**：

- 隐藏的 3 个固定案例输入不可见（仅公开 `organizer_edit_workorder` 示例）；本地只在合成
  案例与自造材料上验证。未在平台隐藏案例上运行，**无平台分数**。
- 本地无 `pdftotext`/PyMuPDF/pypdf：PDF 分支只做了“无文本层 → 部分交付”的代码路径与
  运行时 `pdf-text-tool`/OCR 的降级说明，未真实解析 PDF；DOCX 分支实现了 zip+XML
  解析但本机未用真实 DOCX 跑过。
- 术语/引用/数值审计是启发式候选，不是语义判定；最终批注仍需 Agent 读目标章节和
  相关块确认科学条件后再写（SKILL 明确要求）。
- 预览为自包含 HTML（真实可打开）；本机无 pandoc/weasyprint，PDF 导出只在安装后可用。
- 未做基础 Agent 对照打分：由平台在固定案例 × 3 次重复上产生。
