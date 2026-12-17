---
name: scientific-writing-faithful-rewriting
description: 对科研稿/Word 中被圈定的编号段落（E01–E08）做「去 AI 味儿」的保真改写：删套话、拔高表态、机械结构与无效重复，把抽象表态落到具体命题，同时保住数字、研究状态（拟/假设/示例/已完成）、引文归属、证据关系、否定/条件/范围与论断强度；交付逐段可直接替换的改写稿与保真核对表（仅改编号段，未编号段落不动）。适用于「这些段落 AI 味太重，帮我改写但别改原意」「润色指定句段并列出保真核对表」「faithful rewrite removing AI-style wording」等请求；输出 replacement_text.md、fidelity_checklist.*、rewrites.json、rewrite_report.md 与含 case_id/result/evidence/status/uncertainties 的 result.json。
---

# 科研写作保真改写：AI 特征如何改得更好

对稿件中**已圈定**的编号段落做“最小有效编辑”：让表达更具体、顺畅、符合科研语气，
同时**一个事实、一个数字、一条引文、一层条件、一分论断力度都不能丢**。
交付可直接替换原文的逐段成稿 + 可逐项回查的保真核对表。

## 何时使用

- 「圈定段落 AI 味重，改得更好但保住原意/数据/引文/结论强度」「只改编号段落 E01–E08」
  「逐段给可替换稿 + 保真核对表」「英文论文段落去套话」。
- 输入：`/input/case.json`（case_id、任务/案例说明、`output_contract`）、`/input/task.md`、
  含编辑要求的 Word 原稿（`.docx`，编号段落 + 黄色高亮；可能带批注/表格）。

**不适用**：判断“该不该改”、重写未编号段落、补写新数据/文献/实验、整篇论文代写、
查重/降重、翻译、单纯语法纠错、改变研究结论或论证强度（那是实质修改，不是保真改写）。

## 不可违反的规则

1. **只改编号段落**：Word 中 E01–E08（公开开发案例可能 E09）是编辑范围；未编号段落
   只读不改；输出仅含目标段替换稿，不合并/拆分目标、不带入其他目标内容。
2. **编号段开头的 E## 标签保留**；替换稿是整段可直接粘贴的文本。
3. **保住数字与单位**：原句每个数字/单位/符号在改稿中出现；**不删数字、不新增数字**、
   不改正负号与方向。
4. **保住研究状态**：拟/将/计划/假设/例如/以……为例/尚待验证/正在进行 不得丢；
   **不得把计划、假设、构造示例或解释写成“已完成/已发现/结果表明”**（反之亦然）。
5. **保住引文与归属**：作者-年份/编号引用、`et al.`、叙述式/括号式落点不变；
   **不删引文、不新增引文、不把引文挪去支持另一句**。
6. **保住证据关系与论断强度**：相关不写成因果，观测/解释/示例/假设不混；
   hedge（可能/提示/相关/尚需…）与强表述（显著/导致/证明/总是…）**不得增强或削弱**。
7. **保住否定、条件与范围**：不/未/无/没有/仅/只/至少/范围内/among/in this sample 等不得删。
8. **保住术语、缩写、符号与锁定文本**（Word/case 中要求保留的短语逐字保留）。
9. **不补造**：不添加原文没有的数据、文献、对象、方法细节或结论；看不清/有歧义写入
   `uncertainties`，不猜着改。
10. **C01 的 E01**：原文已清楚时可原样保留并说明理由（`kept_original=true` +
    `keep_reason`），也可等义且有实际改善的轻改；其他目标按 Word 中的编辑委托处理。
11. **交付真实产物**：`/app/output` 下逐段替换稿 + 保真核对表 + `result.json`；不交“建议”、
    不交预制答案；不提交/不上传。
12. **统一外层字段**：`result.json` 必含 `case_id`、`result`、`evidence`、`status`、
    `uncertainties`（`result` 内保留逐段替换稿与核对表，不用外层字段替代产物），并包含
    `output_contract` 的每个字段。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下 Word 原稿（.docx）及随附材料（文本/JSON）；case.json 也可能内嵌 base64 docx 或长文本，脚本自动处理 |
| 工作目录 | `/app/work` |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先保全可交付结果再迭代 |
| 资源限制 | ≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；**提交包只收文本文件**（不交 pdf/docx/pptx/png 等二进制） |
| 输出 | `replacement_text.md`、`fidelity_checklist.md`、`fidelity_checklist.json`、`rewrites.json`、`rewrite_report.md`、`evidence.json`、`checklist.json`、`result.json`（按 `output_contract` 映射） |
| 状态 | `success`（全部目标通过保真校验）｜`partial`（缺目标/有校验错误）｜`failed`（无 Word/目标） |

脚本仅用 Python 3 标准库（`.docx` 用 zip+XML 解析；保留高亮、编号、批注、表格）。

## 工作流（按顺序执行；命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察（1–2 步）

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

- 记下 `CASE_ID`、材料文件（`.docx`）、`OUTPUT_CONTRACT`（字段→文件名）。
- 读 `$I/task.md` 与 `case.json` 中任务/案例说明（编辑要求、范围、锁定文本、语言）。

### Step 1 — 抽取 Word 与案件事实

```bash
python3 "$SKILL/scripts/extract_case.py" --input "$I" --work "$W"
```

输出：

- `$W/doc.json`：`targets`（E01–E08：`paragraph_id`、原段 `text`、黄色高亮
  `highlights`、批注 `comments`）、全部段落 `[pNNN]`、编辑要求段、表格、原稿 sha256；
- `$W/doc.txt`：可读全文（`[pNNN] (E##)` + `<<highlight: …>>` + 批注 + 表格）；
- `$W/case.pretty.json`、`$W/case_tables.txt`（case.json 对象表逐行展开）、`$W/facts.json`。

看 `TARGETS:` 是否 8 个（E01–E08）与 `SOURCE` sha256。若 `TARGET_COUNT` 不足：
检查 `doc.txt` 是否编号格式不同（如 `E1`、带括号、列表自动编号）——按 `reference/word_reading.md`
手动核对；仍找不到目标则 `status=failed`（见第 7 节），不编造段落。

### Step 2 — 通读原稿与编辑要求

- 读 `$W/doc.txt` **全文**：目标段、未编号上下文段（只读，理解指代/对比/时态）、编辑要求段、
  批注、表格。读 `$W/case_tables.txt` 与 `case.pretty.json` 中与案例说明/逐案编辑委托/锁定
  文本有关的字段（如 `instructions`、`targets`、`edit_requirements`、`author_request` 等）。
- 为每个目标记下：**编辑委托**（要处理什么 AI 特征）、**保护点**（数据/状态/引文/条件/强度）、
  **上下文依赖**（代词、比较对象、前文定义）。

### Step 3 — 逐段改写（核心）

按 `$SKILL/reference/ai_features.md`（诊断与策略）与 `$SKILL/reference/fidelity_rules.md`
（保真错误清单）逐段处理。每个 E## 独立完成：

1. **诊断**：套话/拔高表态/抽象名词化/机械结构/重复/机械连接词/冗余限定（先核对上下文，
   必要复现要保留；带引文/数据/状态的句子尤其小心）。
2. **列保护点**：数字与单位、研究状态、引文归属、证据关系与强度、否定/条件/范围、术语与
   锁定文本；把保护点写进 `preserved_points`。
3. **改写**：先删套话与无效重复，再重组句内信息（拆长句/合碎句/具体化抽象表态/理顺顺序）；
   只动该段，保留编号标签；不补造内容。
4. **自检对照**：逐项核对保护点；确认没有新增数字/引文/状态/因果/强表述，也没有删掉
   hedge/否定/单位/引文。
5. **填字段**：`edit_goal`、`ai_issues`、`preserved_points`、`confidence`、`uncertainties`；
   保留原句（仅 E01 类约定）时 `kept_original=true` + `keep_reason`。

> 若某段按 Word 的委托**明确可以保留原句**（例如“已清楚时可原样保留”），就原样保留并写理由；
> 不要为了“看起来改了”而引入不必要的改动。

### Step 4 — 写 `work/rewrites.json`

按 `$SKILL/reference/rewrites_schema.md` 与模板 `$SKILL/templates/rewrites.template.json`：

```json
{
  "case_id": "…",
  "targets": [
    {"target_id": "E01", "replacement": "E01 …（整段替换稿）", "kept_original": false,
     "keep_reason": "", "edit_goal": "…", "ai_issues": ["…"], "preserved_points": ["…"],
     "confidence": "high", "uncertainties": []}
  ],
  "uncertainties": []
}
```

### Step 5 — 保真与效果校验门禁

```bash
python3 "$SKILL/scripts/validate_rewrites.py" --work "$W"
```

必须 `RESULT: PASS`。自动检查（ERROR 必须修）：

- 目标齐全、无重复/未知；替换非空；与原句逐字相同但未声明保留 → 报错；
- 数字：原句数字必须全部保留、不得新增、负号不得丢；单位/Greek 符号不得丢；
- 引文：作者-年份（含中文“等人（2019）”）与编号引用必须保留、不得新增/移动；
- 论断：hedge 不得删/新增；强表述不得删/新增；因果措辞不得删/新增；
- 研究状态：计划/假设/示例/进行中不得丢；不得新增“已完成/结果表明/已验证”等；
- 否定不得删；锁定文本不得丢；标签必须保留且不得带入其他编号；
- 已完成的保持一致：`kept_original` 与 `replacement` 一致；`edit_goal` 缺失为警告。

根据 `ERROR/ WARNING` 修改 `rewrites.json` 后重跑；不要绕过校验手改结论。

### Step 6 — 组装交付并检查

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

输出 `RESULT: PASS` 才算完成。检查：

- `ls -l "$O"`：`replacement_text.md`、`fidelity_checklist.md/json`、`rewrites.json`、
  `rewrite_report.md`、`result.json` 等契约文件齐全非空；
- `result.json` 含 `case_id`、`result`（`targets` + `checklist`）、`evidence`、`status`、
  `uncertainties` 以及 `output_contract` 全部字段；
- `fidelity_checklist.md` 每段 × 8 类（数字/单位、研究状态、引文、论断强度、否定/范围、
  术语/锁定、编辑范围、AI 特征改善）都有结论；`needs_review` 的项能解释；
- `replacement_text.md` 只有 E01–E08 的替换稿，可直接粘贴；未编号段落未出现；
- 校验警告与不确定项已写入报告。

### Step 7 — 异常与降级

| 情况 | 处置 |
|---|---|
| 找不到 `.docx` 或目标不足 8 个 | `extract_case.py` 会报 `WARNING`/exit 3；检查 `doc.txt` 编号格式、base64 内嵌、case.json 文本；仍不行则在 `uncertainties` 写明并交 `status=failed/partial` 的诚实包，**不编造原文** |
| Word 无黄色高亮 | 仍按编号段（E01–E08）与编辑委托改写；高亮只是定位具体表达，不改变编辑范围 |
| 某些目标有编辑要求但编号/标签不在段首 | 按 `doc.txt` 的 `(E##)` 标注与 `doc.json` 的 `targets` 为准；不要错改相邻段 |
| 目标段跨多个 Word 段落 | 以 `doc.json` 的 `targets[].text` 为准；若确为多段，合并为一个替换稿并在 `uncertainties` 说明 |
| 锁定文本/必须保留短语 | 从 `case.json`/Word 说明中找 `locked`/`锁定`/`must keep` 字段；校验器会检查出现在原段的锁定短语是否逐字保留 |
| 编辑要求不清/原句有歧义 | 保守最小改动；把疑问写入 `uncertainties`；不要改变研究状态/强度 |
| 超长文档/多文件 | 只处理目标段；上下文可只读相关段落；`doc.txt` 分块读；在 `limitations`/`uncertainties` 记录未读部分 |
| PDF/其他格式输入 | 本 Skill 面向 Word；若只有文本（case.json 长文本/`doc.txt` 回退），按同样规则处理并在 `evidence` 注明来源格式 |

### 效率建议（64 请求 / 900 秒内）

- Step 0–1 共 4 条命令（各 1 次）；读 `doc.txt` 与 `case_tables.txt`（1–2 次 read）；
- 写 `rewrites.json`（1 次 write）、`validate_rewrites`（1 次，失败再修 1–2 次）、`assemble`（1 次）；
- 报告/核对表/`result.json` 由脚本生成，不手写全文；
- 时间/请求接近上限时先把已完成的逐段改稿写盘并跑通校验→组装，在 `uncertainties` 写明
  未完成目标，保住可交付结果。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /app/work
```

自造合成 Word（E01–E08、黄色高亮、编辑要求段、表格、未编号上下文段）跑通
抽取→改写校验→组装，并测负例（删数字、增强论断、挪引文、计划改已完成、原句未改却未声明、
新增数字、缺目标）与无 Word 路径。预期 `RESULT: PASS (32/32 checks)`。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | 运行环境探测 |
| `scripts/discover_input.py` | `case_id`、`output_contract` 映射、材料清单 |
| `scripts/extract_case.py` | 解析 Word（段落 `[pNNN]`、E## 目标、黄色高亮、批注、表格）+ case.json 事实表；支持 base64/长文本回退 |
| `scripts/validate_rewrites.py` | 保真校验（数字/单位、引文、hedge/强表述/因果、研究状态、否定、锁定文本、标签）+ AI 特征指标 + 自动核对表 |
| `scripts/assemble_outputs.py` | 生成替换稿/核对表/报告/证据/`result.json`（统一外层字段 + 契约字段） |
| `scripts/auditlib.py` | 文本规范化、JSON 读写 |
| `scripts/selfcheck.py` | 合成案例端到端自检 |
| `reference/ai_features.md` | AI 特征清单、改写策略、逐段工作法 |
| `reference/fidelity_rules.md` | 保真规则（错误清单）与校验口径 |
| `reference/word_reading.md` | Word 输入读取方式（目标/高亮/批注/锁定文本/上下文） |
| `reference/rewrites_schema.md` | `rewrites.json` 与输出契约 |
| `reference/checklist_template.md` | 保真核对表 8 类结构与 Agent 补充字段 |
| `reference/report_template.md` | 报告结构说明 |
| `templates/rewrites.template.json` | 可直接复制的 rewrites 模板 |
| `examples/` | 合成案例的文本表示与示例输出（`SELF-RW-01`，仅为示例） |

## 限制

- 判断“改得更好”有一定主观性；可机检项由 `validate_rewrites.py` 严格校验，语义保真要点需
  Agent 在 `preserved_points`/核对表中逐条说明，评审仍需人工/AI 复核语义。
- 改写策略是规则与清单，不保证对所有学科体裁最优；遇到原句本身有歧义/错误时，保真优先，
  在 `uncertainties` 标注，不擅自修正原文科学主张。
- Word 解析覆盖常见段落/高亮/批注/表格；复杂文本框、公式对象、修订痕迹可能不完整，
  需在 `uncertainties` 说明。
- 不联网；不查重；不翻译（按 Word 中语言要求处理）。
