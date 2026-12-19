---
name: research-topic-novelty-assessment
description: 科研选题与创新性评估：把模糊研究设想拆成可检验问题，用给定文献记录做纳排筛选与逐字段比较矩阵，识别最近邻工作，逐条判定创新点（方法/数据/场景迁移/结论修正/问题定义）被已有工作覆盖还是仅在所给记录内未覆盖，对照数据/算力/时间/人员等约束给出带条件的可行性结论，并登记冲突证据、研究空白、六类覆盖、不确定性与边界；输出 novelty_assessment_report.md、question_definition.json、screening.json、comparison_matrix.json、novelty_claims.json、feasibility.json、conflicts.json、gaps.json、evidence_matrix.json 与符合 output_contract 的 result.json。适用于「这个选题值不值得做/创新点在哪/别人做到哪一步/能不能做成/帮我评估研究设想与新颖性」等请求。
---

# 科研选题与创新性评估：把设想推到可决策的结论

对一份研究设想和一组给定文献记录，回答四件连在一起的事：**问题能不能被检验、别人
已做到哪一步、自己的增量到底在哪、现有条件能不能做成**。每条判断都回到具体记录的
具体字段；没有证据的写「不确定」；「在所给记录里没找到」绝不写成「全球首创」。

## 何时使用

- 「帮我评估这个研究选题 / 我的创新点是什么、和最近的工作差在哪 / 这个方向还有没有
  空白 / 这个想法以我的数据和算力能不能做成 / 把研究问题改成可检验的」。
- 输入：`/input/case.json`（研究问题、研究设想/创新声明、文献记录、前瞻性检索/筛选协议、
  资源约束、`output_contract` 等）与 `/input/task.md`，以及 `/input` 下的源文献节选/
  协议/约束说明。
- 组织方固定 3 个案例；本 Skill 不预置答案，不编造文献、实验或完成状态。

**不适用**：替用户做完整系统综述或元分析、联网做全库检索并声称穷尽（本 Skill 只在提供
的记录范围内做可复核评估；需要联网时由运行时工具另行检索并记录检索式/日期）、运行实验
或训练模型、撰写论文正文。

## 不可违反的规则

1. **只认给定记录**：文献存在性、结论、方法、数据、评价指标必须来自 `/input` 的记录或
   源文件并带 `locator`；不得凭记忆补文献或把未提供的相关工作当成已核实。
2. **筛选覆盖每一条记录**：每条记录都有 `include|exclude|maybe|unclear`、理由和定位；
   理由要对应给定协议的纳入/排除规则，不能只写「相关/不相关」。
3. **比较矩阵逐字段**：任务、方法、数据、评价方式、结论五个字段缺一写 `not_reported`；
   不可直接比较要写 `why_not`（不同任务、不同指标、不同数据等）。
4. **创新点四类 + 四态**：类型 `method|data|application_transfer|conclusion_correction|
   problem_definition|other`；判定 `covered|partially_covered|not_covered_in_scope|unclear`。
   `covered/partially_covered` 必须给出覆盖它的 `covered_by` 记录；`not_covered_in_scope`
   必须在陈述/理由里写明范围（如 "within the provided records"），且检索覆盖有证据。
5. **禁止绝对新颖性措辞**：`first to / first-ever / no prior work / globally novel / 首创 /
   全球首次 / 尚无人研究 / 填补空白 / 国际领先` 等表述，如果出现在创新点陈述里又没有
   明确范围限定，门禁直接拒绝；把设想里的「first」改写成「在给定记录范围内未发现……，
   仍需全库检索核实」。
6. **可行性三态 + 前提四态**：前提 `supported|assumed|missing|blocked`；结论 `feasible|
   conditionally_feasible|infeasible|undetermined`。`supported` 必须有可解析证据；
   `assumed` 必须写说明并进入条件；有 assumed/missing/blocked 不得判 `feasible`；
   `conditionally_feasible` 必须有条件；`infeasible` 必须有阻断；`undetermined` 必须写
   不确定性。至少覆盖数据、算力、时间、人员等 3 类前提，且 `case.json` 声明的每条约束
   都要被前提/条件/阻断处理到。
7. **冲突与反例不隐藏**：输入声明对立/冲突证据时必须登记 `conflicts`（涉及记录、冲突点、
   处置 `kept_as_conflict|source_preferred|insufficient`、理由、定位）；不得只报告支持性
   证据或用一句「存在争议」带过。
8. **六类覆盖**：`question_definition`、`search_coverage`、`evidence_backlink`、
   `conflict_evidence`、`synthesis`、`research_gap` 每类给出 `covered|partial|missing`
   与证据。研究空白写 `gaps[]`，注明是「所给记录范围内」的空白和仍需的检索/实验。
9. **不确定性与限制**：`uncertainties[]` 与 `limitations[]` 非空；区分材料事实、合理推断
   与无法确定；不把规划写成已完成、不编造平台分数或对照结果。
10. **只交输出**：最终结果写 `/app/output`，中间件写 `/app/work`；不提交预制答案。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md` 与源文献/协议/约束材料 |
| 工作目录 | `/app/work` |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先落可交付结果再完善 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅用 Python 3 标准库 |
| 输出 | `novelty_assessment_report.md`、`question_definition.json`、`screening.json`、`comparison_matrix.json`、`novelty_claims.json`、`feasibility.json`、`conflicts.json`、`gaps.json`、`coverage.json`、`evidence_matrix.json`、`result.json`；按 `output_contract` 映射文件名 |
| result.json | 必含 `case_id` + `output_contract` 每个字段（相对路径）；另含 `status`、`summary`、`feasibility`、`uncertainties`、`limitations`、`sources`、`outputs` |
| 状态 | `ok`（六类覆盖全 covered、可行性有结论、无 unclear 创新点）｜`partial`（有缺口/待定）｜`failed`（缺评估/记录）——由脚本计算 |

## 工作流（命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W" --input "$I"
python3 "$SKILL/scripts/discover_input.py" --work "$W" --input "$I"
```

看输出里的 `found_sections`、`records_count`、`output_contract`、`task_hits`；读
`$I/task.md` 全文（每案的评估重点/输出契约通常写在这里）。

### Step 1 — 抽取记录、协议、约束与冲突线索

```bash
python3 "$SKILL/scripts/extract_sources.py" --work "$W" --input "$I"
```

产物：`materials.txt`（`[bNNNN]` 块锚定全文）、`materials.json`、`facts.json`、
`tables.json`、`records.json`（规范化记录 + 源文件 + 协议 + 约束 + 冲突线索 + 研究问题 +
设想）、`hints.json`。记录带 `record_id/source_id/title/year/venue/locator/raw` 与
`candidate_locators`（按标题词在块中匹配的候选定位）。如果记录字段名不同，读 `raw` 与
`materials.txt` 对照；PDF/DOCX 先用运行时工具提取为文本再纳入。

### Step 2 — 读材料并写 `assessment.json`

读 `$I/task.md`、`$W/records.json`、`$W/materials.txt`（长文分块读），按
`$SKILL/reference/assessment_schema.md` 写 `$W/assessment.json`（模板
`$SKILL/templates/assessment.template.json`）：

- `research_question`：`original` + `source_locator`（研究问题原文位置）；
- `question_decomposition`：`object`、`variables`、`comparator`、`expected_outcome`、
  `falsification_condition`、`scope`、`testable_statement`——每条都要具体、可检验；
- `screening`：`protocol_source`、`criteria{include,exclude}`、`decisions[]`（每条记录
  一个，原因对应协议条款，带 locator）；
- `comparison_matrix[]` 与 `nearest_works[]`（最近邻标 `closest|adjacent|background`，
  写清 overlap 与 difference）；
- `novelty_claims[]`：把设想拆成可单独判定的声明（`claim_id`、`statement`、`type`、
  `status`、`covered_by`、`rationale`、`locator`）；不要照抄带「first」的原句；
- `feasibility`：`verdict`、`prerequisites[]`（`name/category/status/evidence_ref/note`）、
  `conditions[]`、`blockers[]`；
- `conflicts[]`、`gaps[]`、`coverage{}`（六类）、`uncertainties[]`、`limitations[]`。
- 引用格式：`文件#bNNNN`（`materials.txt` 的块号）、`文件#L12`、`case.json#records[0].title`。
  没把握的定位先跑 `extract_sources.py` 看映射，不要编块号。

### Step 3 — 门禁校验

```bash
python3 "$SKILL/scripts/validate_assessment.py" --work "$W" --input "$I"
```

必须 `RESULT: PASS`。常见拒绝原因与修法：

| 错误 | 修法 |
|---|---|
| `records without a decision` | 给每条记录补筛选决定（看 `records.json` 的 `record_ids`） |
| `field 'X' missing` | 比较矩阵补字段；确实未报告写 `not_reported` |
| `absolute novelty wording ...` | 把创新点陈述改为范围内表述（"within the provided records ..."） |
| `not_covered_in_scope must state the scope` | 陈述/理由写明所给记录范围，并给 `search_coverage` 证据 |
| `supported requires evidence_ref` | 给前提找可解析证据；找不到就降为 `assumed` 并写说明/条件 |
| `contradicts assumed/missing/blocked` | 把结论改为 `conditionally_feasible` 并写条件（或按实际改 blocked） |
| `case constraint '...' is not addressed` | 在前提/条件/阻断里处理该约束（名称要能对上） |
| `input declares competing/opposing evidence but ... empty` | 补 `conflicts[]`（记录、冲突点、处置、理由、定位） |
| `locator does not resolve` | 用 `materials.txt`/`records.json` 中真实存在的块号/路径 |

### Step 4 — 组装输出

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --work "$W" --input "$I" --output "$O"
```

生成报告与全部 JSON；`result.json.contract_fields` 把 `output_contract` 每个字段映射到实际
文件（缺的为 `null`，需要补）。`status` 由覆盖/可行性/待定项计算。最后读 `result.json`
与报告核对：四类交付（问题定义、已有工作比较、创新点识别、可行性）齐全且相互一致。

### Step 5 — 自查

对照 `$SKILL/reference/quality_checklist.md`：每条判断是否有证据定位；反例是否登记；
「未找到」是否写成范围结论；可行性每个前提的状态是否诚实；六类覆盖是否都有证据；限制里
是否写明仅评估所给记录、未联网全库检索、未运行新实验。

## 判定口径

**创新点类型**：`method`（新方法/改进）｜`data`（新数据集/标注/资源）｜
`application_transfer`（把已有方法用于新场景/新领域）｜`conclusion_correction`
（修正已有结论/发现反例）｜`problem_definition`（新问题表述/评测口径）｜`other`。

**创新点判定**：

- `covered`：已有记录已明确做过同一件事（给出 `covered_by` 与相同任务/数据/评价的对照）。
- `partially_covered`：某些要素被覆盖（例如组件分别被覆盖），但组合/新边界未被直接评估。
- `not_covered_in_scope`：在给定记录范围内未发现覆盖；必须写范围与检索覆盖证据；不等于
  全球首创，仍需全库检索核实。
- `unclear`：证据不足/记录不可比较；写入不确定性，并说明需补什么。

**可行性**：

- `feasible`：所有前提 supported，无 assumed/missing/blocked。
- `conditionally_feasible`：有 assumed 前提或需人工确认的条件；`conditions[]` 写清谁/何时/
  确认什么；缺失/阻断项若会阻止核心比较则不得判可行。
- `infeasible`：存在明确阻断（数据不可得、算力/时间窗口不够、关键资源 missing/blocked）；
  `blockers[]` 逐条写。
- `undetermined`：信息不足以判断；`uncertainties[]` 写清缺什么、如何补。

**冲突处置**：`kept_as_conflict`（并列保留，不裁决）｜`source_preferred`（因来源/数据/
方法质量择优，必须写理由）｜`insufficient`（证据不足，留给后续核实）。

## 六类覆盖（评分点的自检锚）

| 类别 | 必须落点 |
|---|---|
| `question_definition` | `question_decomposition` 七要素 + 原问题定位 |
| `search_coverage` | `screening` 协议来源、纳排规则、每条记录决定及理由 |
| `evidence_backlink` | 每条记录/判断带可解析 locator；`evidence_matrix.json` |
| `conflict_evidence` | `conflicts[]`（若有对立证据必须登记）+ 取舍理由 |
| `synthesis` | 比较矩阵 + 最近邻 + 创新点覆盖关系形成结论 |
| `research_gap` | `gaps[]`（带证据）+ 范围说明（不是全球空白声明） |

## 异常与降级

| 情形 | 处置 |
|---|---|
| 记录很少或检索为空 | 如实写记录数/覆盖范围；不把「检索为空」当「无前人工作」；`search_coverage` 标 `partial`，`gaps` 与 `limitations` 写清 |
| 记录字段不齐（缺 year/venue/指标） | 比较矩阵对应字段写 `not_reported`，不要补造；在限制中列缺失字段 |
| 文献互相冲突 | 登记 `conflicts`，说明指标/数据/任务不可比之处；不静默采信一方 |
| 约束未说明状态 | 前提记 `assumed` 或 `missing` 并给条件；不得默认「已满足」 |
| `case.json` 结构不同/字段名不同 | 读 `records.json` 的 `raw` 与 `materials.txt`，按 schema 手工映射并保留原路径作 locator |
| 记录含 PDF/DOCX | 运行时工具提取文本；提取失败记 `limitations`，不要凭标题猜内容 |
| 输入里有绝对新颖性原句 | 在 `novelty_claims[].statement` 改写为范围陈述；原句放 `original_claim` 或 rationale 仅作引用 |
| 输出契约含未列出的文件名 | `assemble_outputs.py` 按字段语义映射并写 `result.json.contract_fields`；缺失项留 `null` 并在报告中说明 |

## 资源说明

- `scripts/probe_env.py`：环境快照（Python/平台/工具/关键包）。
- `scripts/discover_input.py`：输入文件清单、case 结构（问题/设想/记录/协议/约束/冲突/
  输出契约）、task.md 关键句线索。
- `scripts/extract_sources.py`：块锚定材料、case 叶子/表、规范化记录/来源/协议/约束/
  冲突线索/问题/设想，记录候选块定位。
- `scripts/validate_assessment.py`：证据定位、筛选全覆盖、矩阵字段、创新点范围与绝对措辞、
  可行性一致性、约束处理、冲突/空白/六类覆盖/不确定性、`supported` 证据的硬门禁。
- `scripts/assemble_outputs.py`：报告与 JSON 组装、output_contract 映射、`status` 计算。
- `scripts/assesslib.py`：读写/哈希/JSON 叶子/引用解析工具。
- `scripts/selfcheck.py`：合成案例端到端自检（含 9 个负例门禁）。
- `reference/`：`assessment_schema.md`、`judgement_rules.md`、`quality_checklist.md`。
- `templates/assessment.template.json`：可复制模板（占位）。
- `examples/synthetic_case/` 与 `examples/example_output/`：**合成示例**，不是任何正式
  案例的答案；`examples/README.md` 说明复跑。

脚本仅依赖 Python 3 标准库。
