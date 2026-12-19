# SUBMISSION — 文献证据核验：拆得开、找得到、判得准、说得清

## 好任务

**真实问题**：科研阅读里最常见的请求是“这句话/这个结论有没有文献支持？”但现有 AI 常停在
“这篇文献主题相关，所以支持”，或者只给篇名与作者而不给段落；遇到复合句（“降低了 A 且增加了 B”）
只核验一半；把“没研究/没测/超出样本范围”说成“被证否”；把“关联”当“因果”；不同文献说法冲突时
只挑一方或折中成“支持”。

**为什么值得做**：进入真实科研流程（审稿、综述、引用核对、证据卡）需要可复核的链：
`论断 → 子判断 → 最小充分证据（逐字+页码/块/字符区间）→ 四级判定 → 理由 → 限制/冲突`。
本 Skill 把这条链固化成可重复流程：拆开复合论断、保留比较/否定/显著性/数量/范围/条件、
检索句级候选并强制逐字定位、用硬门禁阻止“主题相关当支持”“未测量当证否”“冲突折中”“引文改写”。
平台在固定 3 个案例上比较加载/不加载 Skill 的实际结果（supported / partially_supported /
contradicted / insufficient_evidence 四级判定；题面修订明确 `/input/claims-to-verify.json`
是问题不是事实）。

**边界**：不写综述/翻译/论文；不重新做实验或统计；不联网检索外部文献；不把“没有证据”写成“证否”。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；适用/不适用、10 条硬规则、运行契约、
Step 0–6 可复制命令、四级判定与常见错误、输出契约、异常表、限制）。

**文件清单**（文本文件，无二进制；约 125 KB）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则（含“拆→检索→审阅→门禁→组装”和常见误判） |
| `scripts/probe_env.py` | 环境探测（Python/PDF 路由/模块）；不要求浏览器 |
| `scripts/discover_input.py` | 解析 `claims-to-verify.json`（list / `{claims|items|questions|…}` / id→text 映射 / 单对象；`id`/`claim|text|statement|question`；`subclaims` 保留）；case_id 优先级 claims→case→派生；输出契约/文件清单 |
| `scripts/extract_docs.py` | 来源 → 页/块锚定文本（PDF 多级路由 + 内置回退；DOCX/HTML/TXT/JSON/CSV）；章节推断；排除 claims/case/task 元数据 |
| `scripts/split_claims.py` | 子判断拆解（句末/分号/转折/条件并列/条件-and）+ 约束提取（类型、比较方向、否定、显著性、数量、范围、条件、因果 vs 关联）+ 多原子句首条件传播 |
| `scripts/retrieve_evidence.py` | 句级 + 相邻两句窗口检索；IDF 内容词 + 数量/单位/统计量/方向/否定/范围/因果信号；数字词规范化（sixty-four↔64）；输出 top-8 候选与信号 + 精确 locator/quote |
| `scripts/suggest_verdicts.py` | 可审阅的启发式草稿（`--write` 写 `assessments.json`，带 `draft:true`/`hint`；SKILL 要求逐条审阅；支持 null 结果/否定/冲突/未测量/因果/范围信号） |
| `scripts/validate_assessment.py` | 硬门禁：覆盖每条 claim/atom、四级枚举、引文逐字在锚块、locator 页/块可解析、内容重叠、supported 的数量/方向/否定/因果/范围、contradicted 的明确相反信号（未测量/外推拒绝）、冲突双方、保留约束、claim 级一致、rationale 长度 |
| `scripts/assemble_outputs.py` | 证据卡片/冲突/不确定项/证据清单/检索日志/核验报告/result.json 与契约字段映射；状态诚实 |
| `scripts/selfcheck.py` | 合成案例端到端 31 项（含 7 组负例与空输入） |
| `scripts/srclib.py` | JSON/规范化/逐字包含/数字词规范化/范围匹配 |
| `reference/*.md` | 四级判定规则与示例、论断拆解、证据与定位器、检索与草稿局限 |
| `templates/*.json` | assessment / result / evidence-card 模板 |
| `examples/` | 合成两篇来源 + 8 条论断 + 审阅后的示例输出（**仅示例，非隐藏案例答案**） |

**关键设计（对应评分点）**：

- **拆得开**：`split_claims.py` 拆并列结果/转折/条件句；`type` 区分 comparison/causal/association/
  numeric/scope/factual；`preserved` 保存 comparator/direction/negation/significance/quantities/
  scope/conditions；组织方 `subclaims` 优先；门禁要求评估保留这些约束。
- **找得到**：句/两句窗口级候选，带 `S源:p页:b块@起-止` locator 与逐字 quote、section、页号；
  最小充分证据规则写入 SKILL 与 rubric；门禁核对引文逐字、页/块存在、quote 与原子重叠。
- **判得准**：四级判定 + 明确界线（主题相关≠支持、未测量/外推≠证否、关联≠因果、冲突不平均）；
  门禁对 supported 核对全部数量/方向/否定/因果/范围，对 contradicted 要求相反方向/否定/明确
  null 结果信号，拒绝把“not measured”写成 contradicted；claim 级由子判断推导。
- **说得清**：每张卡有 rationale（≥25 字）、limitations、unverified_aspects；冲突双方 locator+quote
  与 `verdict_qualified`；`uncertainties.json` 汇总不足/部分/相反项；报告按卡展示原论断→子判断→
  约束→理由→引文→冲突→限制。
- **可靠体验**：输入 schema 多形态适配；无 claim/无来源→`failed` 不编造；扫描 PDF/解析失败→
  `errors`+限制；草稿明确标 `draft` 不能原样交付；仅标准库、确定性、可重复运行。
- **生态贡献**：`reference/` 4 篇 + 3 模板 + 合成输入/输出 + 31 项自检 + 公开 GitHub 目录；
  证据卡与评估 schema 可直接被他人的核验题集复用。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/split_claims.py" --work "$W"
python3 "$SKILL/scripts/retrieve_evidence.py" --work "$W"
python3 "$SKILL/scripts/suggest_verdicts.py" --work "$W" --write
# 读 candidates.json / materials.txt，逐条审阅并覆盖 work/assessments.json
python3 "$SKILL/scripts/validate_assessment.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/`、示例输出 `examples/example_output/`（`case_id=SELF-CLAIMS-01`，
**仅示例**）；复现自检：`python3 scripts/selfcheck.py --work /tmp/claims-selfcheck`。

## 好效果

**本地真实执行（合成案例，非隐藏/正式案例）**：

- `python3 scripts/selfcheck.py --work /tmp/claims-selfcheck` → **`RESULT: PASS (31/31 checks)`**。
- 合成案例：8 条论断 → 9 个原子（复合句 C5 拆成 2 个；C1 保留 direction=decrease、范围 64 healthy
  adults、7.5 minutes 与 p=0.004；C2 保留 increase；C3 保留 older adults；C4 保留 12 months；
  C7 保留 negation=True；C8 识别为 causal）。检索对每个原子给出句/窗口候选，包含 −7.5 分钟结果句
  （C1/C2/C5/C7）与第二来源 +2.1 分钟句（C6 冲突）。
- 审阅后的真实判定（fixture 内引文全部从合成来源定位）：C1 supported；C2 contradicted（方向相反）；
  C3 partially_supported（数值来自健康成人，范围不支撑老年失眠）；C4 insufficient（记忆未测）；
  C5 复合：A1 supported + A2 contradicted（总睡眠时间 did not differ）→ claim partially_supported；
  C6 partially_supported + conflicts 双方 locator（−7.5 min vs +2.1 min）+ verdict_qualified；
  C7 contradicted（否定被肯定结果否定）；C8 insufficient（长期睡眠质量/因果机制未检验）。
  判定分布：supported 2、partially_supported 2、contradicted 3、insufficient_evidence 2；冲突 1 条
  （双方位置）；uncertainties ≥5。
- 负例（全部被门禁拦截）：伪造引文；supported 但缺少 claim 数量（缺 64）；把“记忆未测”写成
  contradicted（未测量不是证否）；把冲突折成 plain supported；claim 判定与子判断不一致；改写
  `preserved.negation`；rationale 过短；空输入 → `failed` 且不编造 claims。
- 运行环境：macOS，Python 3.14.6（stdlib only；本机无 pypdf/pdftotext/fitz/pdfplumber，PDF 只验证
  内置回退对简单文本 PDF 的提取，本合成案例用 TXT 来源）。

**诚实边界**：隐藏的 3 个固定案例、真实论文与判定标准不可见；未在平台运行，**无平台分数**。
`suggest_verdicts.py` 的自动草稿是词面启发式（可能把同类结果/另一队列的句子误配，SKILL 与
reference 明确要求逐条读上下文后覆盖 `assessments.json`）；语义同义改写可能排在候选后部，需要
Agent 在 `materials.txt` 补找并手写 locator。未做加载/不加载 Skill 的对照分数（由平台产生）。
