# SUBMISSION — 多文档比较与整合：共同字段矩阵 + 可比性门控（Comparing and Synthesizing Multiple Research Papers）

## 好任务

**真实问题**：多篇论文研究同一问题，并不意味着它们的数字能放进同一列。去除效率（percent）与
吸附容量（mg/g）不是同一个指标；罗丹明 B 与亚甲基蓝不是同一种污染物；TiO2 与 ZnO 不是同一种
材料；不同数据集、不同预算口径、不同单位（mg/L 与 percent）——任何一个门控不同，把数字合并
得到的“平均值”都没有意义。而现有 AI 做多文档比较时常见三类失败：**只总结单篇**、**填表时
不标来源/段落**、**把不可比的数字悄悄平均**；差异原因（来自样本、方法、条件还是指标）常常
不带原文证据。

**为什么值得做**：科研综述、方法矩阵、证据卡片、meta 分析前置筛选都需要四件事落地：**对得齐**
（同一套字段定义，逐格可对照）、**填得准**（每格来自它标注的那篇论文的明确段落，单位/口径随值
记录）、**说得清**（可比/不可比/未报告判定有理由，冲突归因到具体门控差异）、**查得回**
（每个取值和判定能回到 `source_document_id#paragraph_id` 并逐字复核）。本 Skill 把“workorder
建模 → 语料精确段落抽取 → 共同字段矩阵 → 逐门控可比性 → 仅可比组内统计 → 问题回答/报告 →
校验门禁”固化为可重复流程，未报告与不可比条件始终保留。平台在 3 个固定案例上比较基础 Agent
与加载本 Skill 的 Agent（3 次重复）；本地不可复现该评分。

**边界**：不做数值单位换算（除非 workorder 明确给别名/等价）；不做加权 meta 分析/异质性检验；
不解释领域结论正确性；不联网。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、运行契约、不可违反的
规则、Step 0–8 可复制工作流、异常处理、自检与限制）。

**流程**：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input; mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/corpus_extract.py" --input "$I" --work "$W"   # corpus.json(精确 id) + corpus.txt + workorder_summary.json
# Agent 读 corpus.txt 与 workorder 原文，写 work/extractions.json（每篇 × 每个字段一个单元格）
python3 "$SKILL/scripts/build_matrix.py" --work "$W"                  # 矩阵 + 逐格段落/引文/状态校验
python3 "$SKILL/scripts/check_comparability.py" --work "$W"           # 门控判定 + 仅可比组统计
# Agent 写 work/answers.json（workorder 问题/目标）与 work/overview.json（状态/摘要/局限）
python3 "$SKILL/scripts/validate_outputs.py" --work "$W"              # 硬门禁
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

**关键设计（对照评分点）**：

- **对得齐**：字段名与维度直接从 `comparison-workorder.json` 解析（`workorder.py`，原文保留在
  `workorder_summary.raw_by_path`；未给时用默认字段并标记 `defaulted_fields`），维度自动补入字段
  以保证每格可引用；全文档 × 全字段矩阵强制无遗漏。
- **填得准 · 精确 ID**：`corpus_extract.py` 保留 XML 元素 `id` 与结构化 JSON 的 `paragraph_id`/id
  作为原始段落 id，纯文本/PDF 才分配稳定 `pNNN`；`corpus.json`/`corpus.txt` 中 `anchor` 统一为
  `source_document_id#paragraph_id`。每个 `reported`/`unclear` 单元格必须带该 `paragraph_id` 与
  **逐字引文**（规范化空白后匹配；`...` 分段每段都要出现）；`not_reported` 必须有 `note` 且
  **不能写 0**；占位符被拒。
- **说得清 · 可比性先于整合**：`check_comparability.py` 对 workorder 的每个维度（默认
  task/metric/units/material/pollutant/budget，外加 dataset 等）逐对判定：
  `comparable`（全部已报告且归一化后相等）/`noncomparable`（列出差异维度）/
  `not_comparable_unreported`（列出未报告门控）；按全签名分组输出 `comparable_groups`、
  `unreported_groups`、`noncomparable_singletons`（含差异原因）。归一化只做小写/空白/标点与
  workorder `equivalence`/`aliases`，**不擅自做单位换算**（保守、可解释）。
- **不跨组合并**：`synthesis.py` 逻辑只在 `comparable_groups` 内计算同一数值字段的
  n/min/max/mean/SD(pop)；组内单位不一致/缺失则不合并并说明；文本字段只并列；所有未合并文档
  进入 `excluded`，两两不可比原因进入 `pairwise_noncomparable`。校验器**重算**可比性与整合，
  与 `comparability.json`/`synthesis.json` 逐项比较：手改、错标可比、把不可比文档塞进组都会
  报错。
- **多文档底线**：至少 2 篇文档有 `reported` 单元格，否则 `single-paper summary` 错误；
  workorder 列出但未提供的文档记为 `file_not_supplied` 并在 `limitations` 保留，矩阵自动
  `not_reported`（不编造）。
- **问题回答可回溯**：`answers.json` 每条答案必须带证据（`source_document_id#paragraph_id`），
  跨文档结论标 `cross_document` 且证据覆盖 ≥2 篇；证据不存在/引文不符/单来源跨文档结论都报错。
- **体验与异常**：标准库实现；PDF/DOCX/XML/JSON/CSV 多格式抽取与状态记录；workorder schema
  不固定时的启发式与原文兜底；缺字段、缺文档、解析失败、冲突、未报告都有处置表；输出目录
  拒绝二进制；所有报告由 `assemble_outputs.py` 自动生成（不让 Agent 手写数字表）。
- **生态与复用**：`reference/`（输入契约、schema、可比性规则与误判防护）、`templates/`
  （extractions/answers/overview 模板）、`examples/`（合成 4 篇语料 + 完整示例输出，明确标注
  非正式案例）、`selfcheck.py`（51 项断言，含 12 个负例）。

**文件清单**（28 个文本文件，约 272 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/skillkit.py` | JSON/文本、PDF/DOCX/XML 抽取、输入发现、契约映射 |
| `scripts/probe_env.py` / `discover_input.py` | 环境探测 / 输入发现 |
| `scripts/workorder.py` | workorder/case 归一化（字段、维度、文档、targets、等价规则） |
| `scripts/corpus_extract.py` | 语料 → `corpus.json`（精确 doc/paragraph id + anchor）+ `corpus.txt` |
| `scripts/build_matrix.py` | 抽取 → 共同字段矩阵 + 逐格校验（段落/引文/状态/占位符） |
| `scripts/check_comparability.py` | 门控归一化、两两判定、可比组、仅可比组内统计 |
| `scripts/validate_outputs.py` | 矩阵完整性、引文、多文档要求、可比性/整合重算一致、不跨组合并、answers 证据、状态 |
| `scripts/assemble_outputs.py` | 生成矩阵三件套、证据卡、answers、report、`result.json`、契约映射、二进制检查 |
| `scripts/selfcheck.py` | 合成 4 篇语料端到端自检（正例 + 12 负例） |
| `reference/*.md` | 输入契约、schema 与校验、可比性规则与误判防护 |
| `templates/*.json` | extractions / answers / overview 模板 |
| `examples/` | 合成输入与示例输出（标注示例，非正式答案） |

**最小调用示例（合成，非正式案例）**：`examples/synthetic_case/` 是 4 篇虚构染料去除论文
（D1/D2 罗丹明 B+TiO2+dataset A+去除效率 percent+500 USD；D3 亚甲基蓝+ZnO+mg/g+dataset B；
D4 dataset C+mg/L+预算未报告），`examples/example_output/` 是在其上运行脚本的完整输出
（`case_id=SELF-CMP-01`）。复现：

```bash
python3 scripts/selfcheck.py --work /tmp/cmp-selfcheck --examples-dir /tmp/cmp-examples
```

## 好效果

**本地可验证的证据（真实执行，合成语料）**：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work
# RESULT: PASS (51/51 checks)
```

- 正例：4 篇 × 10 字段 = 40 格，39 reported + 1 not_reported（D4 预算，带 note）；D1/D2 门控全等 →
  `comparable_groups=[G1: D1,D2]`，数值字段 `value` 的 **mean=93.5、min=92、max=95、SD=1.5 percent**；
  D3 与所有人 task/metric/units/material/pollutant/budget/dataset 不同 → 非可比单例；D4 的
  dataset/metric/units 不同且 budget 未报告 → 不合并（差异与未报告门控都写入报告）；整合
  `pooled_documents=["D1","D2"]`，`excluded` 保留 D3/D4 及原因；`answers.json` 的 Q1 跨文档结论
  引用 D1#p004 与 D2#p004 两句逐字原文；组装 `status=ok`，`result.json` 含 `case_id` 与全部
  `output_contract` 字段，输出全为文本。
- 负例（均被门禁/重算拒绝）：把 D3 塞进可比组并改写 pooled_documents；把 D1-D3 标成 comparable；
  单元格 `paragraph_id` 改坏；伪造引文（99.9 percent）；预算未报告写成 0；删除一个矩阵单元格；
  只保留 1 篇 reported（单篇总结）；答案证据用不存在的段落；跨文档结论只引 1 篇；reported 缺
  逐字引文；not_reported 缺 note；`paragraph_id` 在抽取阶段写错。
- 边界：workorder 列出但未提供的文档会被记为 `file_not_supplied` 并警告，不会编造其单元格。

**与基础 Agent 的对比**：平台在 3 个固定案例 × 3 次重复上生成基础 Agent 与加载本 Skill 的
对照结果；本提交**不预置分数**，也无平台运行记录。可验证的增益来自确定性门禁：不标来源/段落、
引文不逐字、未报告写 0、漏格、单篇总结、跨组合并、答案无证据都会让校验失败，必须补齐才能产出
`status=ok`；可比性与整合由脚本重算，不依赖模型自述。

**可复用的效率提升**：新增一篇论文只需在 `extractions.json` 增加一个文档块（同字段同格式），
重跑 4 条命令即可更新矩阵、可比组与整合；`corpus_extract` 保留原始段落 id，避免手工抄页码/行号；
`build_matrix` 的报错直接定位到具体单元格的段落或引文问题，减少逐格返工。
