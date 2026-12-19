---
name: claim-evidence-verification
description: 把科研论断/待核验问题（claims-to-verify.json 中的问题，不是事实）拆成可独立核验的事实/比较/因果/关联/范围子判断，保留比较方向、否定、显著性与条件，逐条在给定论文/材料中定位最小充分证据（句/段级，带页码、块号、字符区间与逐字引文），给出四级判定 supported / partially_supported / contradicted / insufficient_evidence 与可复核理由；区分“主题相关”与“真正支持”，不把未支持的推断写成“被实验证否”；来源冲突并列双方原话与位置并给限定性判定；输出证据卡片、核验报告、冲突/不确定项与含 case_id 及全部 output_contract 字段的 result.json。适用于「这句话/这个结论有没有文献支持」「帮我核验这些论断」「文献证据溯源与事实核验」「引用是否支持结论」「不同文献对同一效果的说法是否冲突」等请求。
---

# 文献证据核验：拆得开、找得到、判得准、说得清

把待核验的论断变成**可复核的证据卡片**：每条子判断都落到原文的具体句/块，保留比较、否定、
显著性与条件；判定只用四级；理由写清“哪句话支持/反对/不足”。**主题相关不是支持**，
**没有证据不是被证否**，**冲突要并列双方位置并给限定性判定**。

## 何时使用

- 「这句话有文献支持吗」「帮我核验这些论断/问题（claims-to-verify.json）」
- 「这个结论是支持、部分支持、矛盾还是不充分」「不同文献说法冲突时怎么判」
- 「给每条结论找出处（页码/段落/句子），写成证据卡片」「引用核验/事实核查/证据溯源」

**不适用**：替用户写综述/论文/翻译；重新做实验或统计分析；检索新文献（只核验给定材料）；
不联网找“支持自己的文献”。收到这类请求时说明不在范围，不硬做。

## 不可违反的规则

1. **论断是问题，不是事实**：`claims-to-verify.json` 里的每条 claim 只是待核验陈述/问题；
   不以它为前提补全来源；不因论断写得肯定就倾向 supported。
2. **先拆再判**：复合论断（多个子句、比较+因果、并列结果、转折、条件）拆成可独立核验的
   子判断；每条记录类型（factual/comparison/causal/association/numeric/scope）、比较方向、
   否定、显著性、数量、范围/人群/时长、条件。组织方若已给 subclaims 则沿用。
3. **保留约束**：`comparator`、`direction`、`negation`、`significance`、`quantities`、`scope`、
   `conditions`、`causal_vs_associative` 必须在 assessment 中原样保留（校验器会拒绝被改掉的）。
   例如「did not reduce」「higher than」「p=0.004」「older adults」「after 12 months」不能丢。
4. **最小充分证据**：每条非 insufficient 的子判断至少一条证据，引文是原文**逐字**片段（句或
   相邻两句/一段内的最小窗口），带 `locator`（`S<源>:p<页>:b<块>@<起>-<止>`）、`quote`、
   `relation`（supports/contradicts/context/limits）。不要只给篇名/作者，不要给整页。
5. **四级判定，不发明等级**：
   - `supported`：证据明确陈述了该子判断的全部关键内容（数量、方向、人群/条件、显著性）；
   - `partially_supported`：只支持部分（如数量/方向对但范围不同、因果只到关联、只支持部分子句）；
   - `contradicted`：来源**明确**给出相反方向/相反结果/相反否定（如有相反方向或明确 null 结果
     否定所断言的效应）；必须写清矛盾依据；
   - `insufficient_evidence`：没有足够证据、只是主题相关、结果未测量、推断超出原文或无法由原文
     确定。**未支持的推断不是被实验证否**——不要把 insufficient 写成 contradicted。
6. **主题相关 ≠ 支持**：检索候选按词面/数字重叠打分，只是候选；判 supported 时必须确认引文
   陈述了同一结果（同样的 outcome、比较方向、数量/显著性、范围），而不是同一主题的另一句话。
7. **正反证据都要留**：有支持也有反对时写 `conflicts[]`（双方 locator+quote），并给限定性
   判定（通常 partially_supported + `verdict_qualified`），不要把双方平均成 supported；
   冲突双方各自的位置与原话都要保留。
8. **说得清**：每条 insufficient/partial 的 `rationale` 与 `limitations`/`unverified_aspects`
   写清“哪里没有”“为什么不能判断”（样本、人群、时长、指标未测量、因果未检验…）；不掩盖冲突。
9. **结论与子判断一致**：claim 级 verdict 由子判断推导（全部 supported→supported；有 supported
   且有其他→partially_supported；无 supported 有 contradicted→contradicted；否则
   insufficient_evidence）；校验器会核对。
10. **不编造、不预置**：引文必须逐字出现在锚定块；不编造 locator/数字/文献；不把示例当答案；
    不联网检索；只交 `/app/output`，`result.json` 含 `case_id` 与 `output_contract` 每个字段。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/claims-to-verify.json`（可能含 `case_id`、`claims` 列表/映射，每项可能是字符串或含 `id`/`claim`/`text`/`question`/`subclaims` 的对象）；`/input/case.json`；`/input/task.md`；`/input` 下论文/材料（PDF/HTML/TXT/DOCX/JSON/CSV） |
| 工作目录 | `/app/work`（`brief.json`、`claims.json`、`atoms.json`、`sources.json`、`materials.txt`、`candidates.json`、`assessment_skeleton.json`、`assessments.json`、`validation.json`、`environment.json`） |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅 Python 3 标准库（PDF 优先 `pdftotext`/`pypdf`/`fitz`/`pdfplumber`，缺失时内置回退；DOCX 用 zip+XML） |
| 输出 | `result.json`、`evidence_cards.json`、`claims.json`、`atoms.json`、`assessments.json`、`evidence.json`、`conflicts.json`、`uncertainties.json`、`search_log.json`、`verification_report.md`、`run_notes.json`、`validation.json` |
| 状态 | `ok`（全部论断/子判断已判定且门禁 PASS）｜`partial`（门禁/覆盖不全但仍交付）｜`failed`（无论断或无可读来源，未编造）。若 `output_contract.status` 声明枚举，自动映射 |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境 / 输入 / 论断发现

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

- 记下 `CASE_ID`、`CLAIMS`（条数/来源）、`FILES`（来源数）、`CONTRACT_KEYS`。
- **完整读 `$I/task.md`**：本题的核验重点、输出字段与特殊要求（是否要证据卡片/报告/冲突列表/
  具体字段名）写在这里；若 task.md 里的要求不在 `output_contract` 里，也按要求输出。
- 检查 `$W/claims.json`：是否把所有 claim 都解析出来？有没有 `subclaims`/`atoms`/`source` 约束？
  如果 claim 是问题句（"Does X reduce Y?"），后续仍按它要验证的命题拆解；口径以 task.md 为准。

### Step 1 — 抽取来源到页/块锚定文本

```bash
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
```

- `$W/sources.json`：每个来源的 `source_id`、`sha256`、路由（pdftotext/pypdf/内置…）、页/块
  `[bNNNN]`、`section`（Abstract/Introduction/Methods/Results/Discussion…）；`materials.txt` 可读全文。
- `ERRORS`（扫描件/加密/空文本）要写进限制；用运行时 PDF/OCR 工具可重抽，不要编造文本。
- 若 `FILES` 显示多篇论文：每条 claim 可跨来源核验；`retrieve_evidence.py` 会在所有来源中检索。

### Step 2 — 论断拆解

```bash
python3 "$SKILL/scripts/split_claims.py" --work "$W"
```

读 `$W/atoms.json`，检查每个 claim 的 `atoms`：

- 复合句是否拆成独立子判断（并列结果、转折、比较+因果、分号/and 连接的可核验部分）；
  是否**没有拆过细**（把同一结果的不同表述拆成重复原子）或**漏拆**（一个原子仍含两个结论）。
- 类型是否对：比较/因果/关联/数量/事实/范围；**关联（associated/correlated）不能当因果**
  （caused/led to）核验。
- `preserved`：comparator、direction、negation、significance、quantities、scope、conditions 是否齐全。
- 如拆解不理想，**可在 `$W/atoms.json` 中修正**（保持 `atom_id`/`claim_id` 与 `preserved` 字段），
  再重跑 Step 3；或在 `assessments.json` 中按同一原子结构写。

### Step 3 — 检索最小充分证据候选

```bash
python3 "$SKILL/scripts/retrieve_evidence.py" --work "$W"
```

读 `$W/candidates.json`：每个原子有 top 候选（句或相邻两句窗口），带：

- `locator`、`quote`、`source_id`、`page`、`block_id`、`source_heading`、`score`；
- 信号：`quantity_match`、`all_quantities_present`、`direction_in_quote`、
  `negation_in_quote`、`significance_match`、`scope_hits`、`causal_markers_in_quote`、
  `term_coverage`、`mixed_polarity_in_quote`。
- **分数只是词面/数字重叠，不是判定**：top 候选可能是同一主题的另一结果。务必打开
  `$W/materials.txt` 读候选所在块的前后文（PDF 用页号定位），确认它是否真的陈述该子判断。

### Step 4 — 审阅候选并写最终判定 `assessments.json`

先生成草稿（可选，帮助起头）：

```bash
python3 "$SKILL/scripts/suggest_verdicts.py" --work "$W" --write
```

`--write` 会写 `$W/assessments.json`，但它是**启发式草稿**（草稿里有 `"draft": true` 与
`hint`）。**不要原样交付**：逐条审阅，按 `$SKILL/templates/assessment.template.json` 与
`$SKILL/reference/verdict_rubric.md` 修正：

| 字段 | 要求 |
|---|---|
| `claims[]` | 每条 input claim 一项；`claim_id` 原样；`verdict` 由子判断推导 |
| `atoms[]` | 每个原子一项；`verdict` ∈ 四级；`rationale` ≥ 25 字，写清依据与缺失 |
| `preserved` | 原样保留 `atoms.json` 里的 `preserved`（可补齐但不可删/改） |
| `evidence[]` | 每项 `{relation: supports|contradicts|context|limits, locator, quote}`；quote 逐字；`relation` 表示它对结论的作用 |
| `conflicts[]` | 与主判定相反的证据（双方 locator+quote）；有冲突时 claim 必须 `verdict_qualified` 且不能是 supported |
| `limitations[]` / `unverified_aspects[]` | 范围/样本/时长/未测量/因果未检验/原文没写的内容 |
| `contradiction_basis` | contradicted 时可补充明确的相反句（可选，校验会核对） |

**常见错误（校验会拦或应自查）**：

- 把“没有显著差异/未测量/没有研究”写成 contradicted → 应为 insufficient_evidence（除非来源明确
  报告了相反结果或明确否定该效应，如 “did not differ” 否定“increased total sleep time”）。
- 把主题相关句当 supported（outcome/比较/数量不符）→ 降为 insufficient 或 partial。
- 把因果 claim 用关联句 supported → 降为 partial（`causal_vs_associative` 会被核对）。
- 丢掉 negation/comparator/scope/p 值 → 修改原句含义，校验报错。
- 冲突只写一方或写成 supported → 必须双方 + 限定性判定。
- 引文不是原文逐字（改写/省略/拼接跨块）→ 校验报错。

保存 `$W/assessments.json`（UTF-8 JSON；可保存中间稿但最终须覆盖）。

### Step 5 — 硬门禁（逐字引文 / 定位器 / 判定一致性）

```bash
python3 "$SKILL/scripts/validate_assessment.py" --work "$W"
```

- 必须 `PASS` 才能交付；违规按 `violations` 的 `check` 修正 `assessments.json` 或重跑检索。
- 校验内容：每条 claim/atom 都被评估；四级枚举；非 insufficient 必有证据；引文逐字在锚块中；
  locator 可解析且页/块存在；supported 不丢数量/不反向/不违反否定/因果/范围；contradicted 需要
  明确相反信号；冲突双方 locator+quote 齐全且 claim 级已限定；约束保留；claim 级 verdict 一致。
- 若校验提示 `scope not evidenced`：补上包含该人群/时长的 context 证据，或诚实降为 partially_supported。
- 若校验提示 `quantities ... not in supporting quote`：换含全部数量的引文，或降为 partially_supported。

### Step 6 — 组装交付物

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

- 生成 `result.json`（含 `case_id`、`status`、每个 `output_contract` 字段与 `contract_field_map`）、
  `evidence_cards.json`、`conflicts.json`、`uncertainties.json`、`evidence.json`、
  `verification_report.md`、`search_log.json`、`run_notes.json`、`validation.json`，并复制
  `claims.json`/`atoms.json`/`assessments.json`。
- 读 `$O/verification_report.md` 与 `$O/run_notes.json` 自查：状态不拔高、限制/冲突/未覆盖项写清、
  每张卡有理由与引文。

## 输出契约（关键字段）

`result.json`：

| 字段 | 含义 |
|---|---|
| `case_id`、`status`、`summary` | 输入标识、诚实状态、计数与判定分布 |
| `claims[]` | 每条 claim：`verdict`、`verdict_qualified`、`atoms[{atom_id, verdict, text}]`、`n_conflicts`、`limitations` |
| `cards` / `evidence_cards.json` | 证据卡片：`card_id`、`claim_id`、`atom_id`、`atom_type`、`preserved`、`verdict`、`confidence`、`rationale`、`evidence[]`、`conflicts[]`、`limitations`、`unverified_aspects`、`searched` |
| `conflicts` / `conflicts.json` | 冲突：支持方/反对方 locator+quote、原子/论断判定、`verdict_qualified` |
| `uncertainties` / `uncertainties.json` | insufficient/partial/contradicted 的细节、限制、无法确定项 |
| `evidence` / `evidence.json` | 所有证据项扁平清单（`relation`、`locator`、`quote`、`source_id`、`page`、`section`） |
| `search_log.json` | 来源清单、每原子检索词、候选数与 top 候选 |
| `validation` | 门禁结果（`status`、`violations`、`n_passed`） |
| `files`/`deliverables` | 产物清单与说明 |
| `output_contract`/`contract_field_map` | 原契约与每个字段的落点 |

**状态判定**：有 claims、有可读来源、全部原子已评估且门禁 PASS → `ok`；门禁未过/覆盖不全 → `partial`；
无 claims 或无可读来源 → `failed`（不编造）。

## 异常与边界

| 情况 | 处置 |
|---|---|
| `claims-to-verify.json` 缺失/格式不同 | 自动在 `case.json` 的 `claims/questions` 或任意含 claim 的 json 中查找；schema 支持 list/映射/对象；都没有则 `failed` |
| claim 是问句 | 保留问题并拆成待核验命题；判定针对其蕴含的陈述；不把问句当事实 |
| 来源是扫描 PDF/无文本层 | 记录 `route=failed` + 限制；用运行时 OCR/PDF 工具；无文本时相关原子 `insufficient_evidence`，不编造 |
| 长论文/多篇文献 | 全部来源分块检索；按页/块定位；候选 top-8；必要时增加 task.md 指定目标 |
| 证据跨页/跨块 | 优先单块内最小窗口；跨页证据写两条（每块一条）并在 rationale 说明衔接；不把两块拼成一条假 quote |
| 来源冲突 | `conflicts[]` 双方 locator+quote；claim 级 `partially_supported` + `verdict_qualified`；不平均 |
| 论断含多子判断只找到部分证据 | 找到的给 supported，其余 insufficient；claim 级 `partially_supported`；写明缺哪部分 |
| 原文无法访问/缺材料 | 相关原子 `insufficient_evidence`；`limitations` 写清；状态 `partial/failed` |
| 材料与论断主题不同 | `insufficient_evidence`（可能给 context 证据但不支撑）；不要硬判 supported/contradicted |
| 外推超出研究范围（人群/时长/因果） | `partially_supported` 或 `insufficient_evidence`；绝不写成 contradicted，除非来源明确相反 |
| 重复运行 | 确定性脚本 + 同输入产出相同候选/结构；`assessments.json` 可复用 |

## 限制（诚实边界）

- 检索是词面/数字信号，不保证候选覆盖同义改写；top 候选必须由 Agent 读上下文判断，必要时读
  `materials.txt` 全文找更贴切的句子并手动写 locator。
- 判定依赖给定材料；不联网查 retraction/补充材料/外部复现；也不重新分析数据。
- 最小充分证据是句或相邻两句；极长跨段论证需多条证据并在 rationale 说明。
- 不产生加载/不加载 Skill 的对照分数（由平台在隐藏案例上运行）。
- 非英文材料可处理，但拆分/比较词表以英文为主；中文按标点/连接词拆分，必要时在 `assessments.json`
  手动补原子与理由。

## 参考与示例

- `reference/verdict_rubric.md`（四级判定、比较/否定/范围/因果/冲突规则与示例）
- `reference/claim_decomposition.md`、`reference/evidence_locator.md`、`reference/search_and_retrieval.md`
- `templates/assessment.template.json`、`templates/result.template.json`、`templates/evidence_card.template.json`
- 合成示例：`examples/synthetic_case/`（2 篇合成来源 + 8 条论断 + `claims-to-verify.json`），
  `examples/example_output/`（**仅示例**，由 selfcheck 真实运行生成）
- 自检：`python3 scripts/selfcheck.py --work /tmp/claims-selfcheck`（31 项，含 7 组负例与空输入）
