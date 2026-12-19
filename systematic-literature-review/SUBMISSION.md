# SUBMISSION — 系统性文献综述：综合证据，也说明边界

## 好任务

**真实问题**：系统性文献综述不是“一次检索加一段总结”，而是一条别人可以沿着走一遍的流程：
先把研究问题拆成可检索的结构，写出检索式并说明数据库/字段/时间/语言限制；用事先定好的纳排
标准逐条筛选，留下题录与全文两轮筛选记录与每条排除理由；对纳入研究做质量评价；再从证据表
综合出结论，指出冲突证据和研究空白。现有 Agent 在这条流程上反复出现同类问题：检索式退化成
关键词串，纳排标准在筛选途中被悄悄放宽，排除理由缺失或前后矛盾，质量评价只剩一句“质量较高”，
综述里的论断找不到回链的原文位置，任务中断后无法定位哪一步出的错。结果是文档看起来像综述，
却进不了真实科研流程。

**为什么值得做**：判断综述是否做对，不看字数或引文数量，而看三件事——纳入与排除的每一篇是否
都有可查的理由；每条论断是否能回链到具体证据；换一个人拿着同样输入与记录能否复跑出基本一致
的纳入集与结论。这个题同时覆盖检索式、纳排、筛选记录、质量评价与可复核流程，还包含“在给定
约束/场景下给有界建议”（如只有有限快照、限时、无第二评审时是否值得做 meta 分析）。把这套
流程做成 Agent 能稳定调用、每一步都留痕的 Skill，能直接进入真实综述/证据综合工作流。

**边界**：本作品聚焦检索式、纳排标准、两轮筛选记录、质量评价、证据矩阵与回链综合；不接在线
数据库，不做单篇精读/翻译/写作润色，不替代学术审查做事实与方法核验；不编造检索命中、效应量
合并或人工双筛。平台固定 3 个案例、基础 Agent 与加载 Skill 的 Agent 的对照由平台完成。

## 好作品

**入口**：`SKILL.md`（合法 YAML `name`/`description` frontmatter；触发条件、运行契约、不可
违反的规则、默认原因码与 6 维质量量表、Step 0–6 可直接复制的命令、异常处理、质量自检、限制）。
Agent 读取后可独立完成从输入到 `result.json` 的全流程。

**文件清单**（41 个文本文件，<500KB，无二进制/符号链接，脚本仅 Python 3 标准库）：

| 路径 | 作用 |
|---|---|
| `SKILL.md` | 主流程、规则、量表、工作流、异常处理、自检 |
| `scripts/discover_input.py` | 递归发现记录数组、输入查询、标准、约束/场景/建议请求、`output_contract`；规范化全量记录（含容器与来源定位） |
| `scripts/extract_sources.py` | 抽取 `/input` 全部文件文本为 `文件#bNNNN` 块（PDF/DOCX/JSON/CSV/MD…），链接记录↔来源 |
| `scripts/make_analysis.py` | 生成逐条 record card 与**空** `analysis.json` 模板（含默认 6 维量表、每条 screening/appraisal 占位） |
| `scripts/build_slr.py` | **硬门禁 + 确定性构建**：条款/子问题/检索式、全量两轮筛选、逐字引文定位、纳入研究的评价/证据、论断回链、冲突两侧、空白、约束逐条回应；PRISMA 计数、去重/版本合并、质量分计算 |
| `scripts/assemble_outputs.py` | 再门禁后写全部规范产物 + `synthesis.md`/`report.md` + `result.json`；`output_contract` 字段→真实文件（CSV/MD/JSON 适配；未知字段生成指针） |
| `scripts/selfcheck.py` | 合成案例端到端 + 7 个负例（34 项检查） |
| `scripts/probe_env.py`、`scripts/litlib.py` | 可选环境探测；共享规范化/引文匹配/契约解析/约束发现库 |
| `reference/*.md` | 方案与检索、筛选与质量评价、综合/冲突/空白/约束建议、schema、交付检查 |
| `templates/*.json` | `analysis` 与 `protocol` 空白模板 |
| `examples/` | 合成 SLR 输入与完整示例输出（明确标注，非正式案例答案） |

**关键流程**：`discover_input` → `extract_sources` → `make_analysis` → Agent 填写
`analysis.json`（问题拆解、条款、检索/限制、逐条两轮筛选、质量维度、证据、论断、冲突、空白、
约束建议、局限）→ `build_slr` 门禁并构建 → `assemble_outputs` → 交付自检。

**针对评分点的设计**：

- **走完整条链路**：问题拆解（facets+subquestions）→ 检索式（保留输入 `source=input`、自补标
  `source=proposed` 并写意图/库/字段/限制）→ 先写定 include/exclude 条款（id/可判定规则/优先级/
  硬约束/冲突策略）→ 两轮筛选与逐条理由 → 维度化质量评价 → 证据矩阵 → 按子问题的回链综合 →
  冲突并列 → 空白落点 → 约束下有界建议。
- **检索式可执行且不造假**：布尔/同义词/缩写/拼写变体/字段/时间/语言写清；概念覆盖检查自动
  标出未被检索式覆盖的 facet；`execution.live_search_executed=false`，不编造命中或检索日期。
- **纳排一致、留痕可算**：排除必须命中条款 id 或词表原因码；PRISMA 风计数（识别/合并/题录排除/
  进全文/全文排除/纳入/maybe/works）由脚本计算，重复预印本合并但所有记录逐条筛选；`analysis.json`
  保存全部判断，同输入可复跑。
- **质量评价可解释**：输入有量表则采用；默认 6 维适配清单（问题/设计/抽样/测量/偏倚/局限），逐维
  `yes/partial/no/unclear` + rationale + 逐字引文（yes/partial 必填）；加权总体分与高/中/低等级
  自动计算并带入证据矩阵/论断，不写“质量较高”。
- **证据回链与措辞强度**：每条论断（除 unknown+insufficient）≥1 条纳入记录+逐字引文+定位；
  `fact/inference/unknown` 与 `strong/moderate/weak/insufficient` 分离；weak/insufficient 使用
  proves/demonstrates/证明/证实 等强词会被门禁拒绝；反证必须建 conflict。
- **冲突与空白**：冲突至少两方、各带立场+逐字引文，并列呈现不取平均；未解决写解释/所需数据；
  空白 ≥1 条且落到子问题与证据缺口（kind + what_would_fill），拒绝套话。
- **约束下的有界建议**：输入约束/场景/建议请求逐条进 `constraints_addressed`（satisfied/partial/
  not_feasible/unknown + rationale）；做不到的如实写，并给假设/备选/不可达成项；不编造合并效应量。
- **异常处理**：空记录、无摘要、无全文、条款冲突、术语歧义、检索为空/不能在线检索、结论冲突、
  权限/PDF 异常均有明确处置；`status` 和 `uncertainty` 诚实；输入 fixture 冲突不擅自裁定。
- **生态与复用**：无案例硬编码；schema 不固定也由 discovery 规范化并保留未识别字段；模板、schema、
  细则与示例齐全，可复用到其他综述/证据综合问题。

## 好效果

**已做的本地真实执行（合成案例，非平台分数）**：

- `python3 scripts/selfcheck.py --work /tmp/slr_selfcheck` → **PASS (34/34 checks)**：
  7 条记录全量两轮筛选（题录排除 2、全文排除 1、纳入 3 条记录/2 篇独立工作、maybe 1）、
  预印本与正式版合并为 1 篇工作、2 篇纳入研究逐维度质量评价并自动算等级、
  2 条证据行、3 条带逐字引文的论断（含 1 条反证）、1 个并列冲突（两侧引文）、2 条空白、
  3 条输入约束逐条回应、输入查询原样保留（source=input）、新增提案查询覆盖 5/5 概念要素、
  14 个 contract 字段全部映射到非空文件、未知字段指针、重跑构建确定性一致；
  7 个负例（漏筛记录、伪造引文、无证据论断、有反证却无冲突条目、有约束未回应、弱证据用强词、
  非法评价等级）全部被门禁拒绝。
- 合成案例上的**流程对照**：如果只凭题录关键词，`review-1`（叙述综述）与 `animal-1`（大鼠模型）
  都含 “remote ischaemic conditioning”“stroke” 等词，容易混入；本流程按条款先在题录排除并写明
  原因（E1/not_primary、E1/wrong_population），`case-1` 在题录保留、全文阶段以 E1/wrong_design
  排除（无对照的 5 例病例系列），`noabs-1` 无摘要留 maybe 而不是硬判。综合阶段把两试验相反结果
  并列成 X1 冲突，不强行给“有效/无效”的平滑结论，并把“是否值得做 meta 分析”的有界建议落到
  数据需求与约束上。这只是**合成示例**，不是平台评测结果，也不代表正式案例得分。

**真正由平台产生的证据**：平台在 3 个固定案例上用官方 DeepSeek Harness 分别运行基础 Agent 与
加载本 Skill 的 Agent（3 次重复），按实际效果/使用增益/创新增益/可靠体验/生态贡献评分。本包
不预置、不冒充任何平台分数或未发生的对照；未写任何凭证/API Key。

**可独立复现**：仅标准库、无网络；`python3 scripts/selfcheck.py --work /tmp/slr_selfcheck`；
合成输入/输出在 `examples/`；正式案例按 `SKILL.md` Step 0–6 执行即可得到 `/app/output`。
