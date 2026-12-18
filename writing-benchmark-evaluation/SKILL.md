---
name: academic-writing-benchmark-evaluation
description: 从给定科研材料构建并执行学术写作 Benchmark 与评测：设计可判定的题集（输入材料/指令/格式/必需要点/可接受变体/不可接受错误/完成判定）、逐题参考答案（多份可接受写法 + 实质错误清单 + 逐字来源引用）、可观察的分档评分锚点、双评独立盲评与分歧裁定（超一档必裁定、锚点缺陷反推锚点修订）、逐题确定性评分/失败类型分析/评测报告与运行复现记录。适用于「出学术写作题/建 writing benchmark/写参考答案与评分锚点/双评一致性与分歧裁定/评稿并给失败类型与改进建议/评测报告与复现」等请求；输出 evaluation_report.md、items.json、reference_answers.json、anchors.json、anchor_revisions.json、ratings.json、agreement.json、scores.json、failure_analysis.json、reproducibility.json 及符合 output_contract 的 result.json。
---

# 学术写作 Benchmark 与评测工具：题能判定、答案站得住、锚点打得齐、跑得可复现、报告说得清

给定科研材料（论文/方法/结果/局限）与评测说明，做一次**可判定、可复算、可改进**的
学术写作评测闭环：**题面 → 参考答案 → 评分锚点 → 逐题评分 → 评测报告**，并实际执行
**双评独立盲评 → 一致性统计 → 超一档分歧裁定 → 锚点修订**，最后留下可复现记录。

本 Skill 直接针对五个问题：
1. **题能判定**：每题给出输入材料定位、明确指令、体裁/受众/格式/字数、必需要点（每条
   带来源逐字证据）、可接受变体与不可接受错误，以及两名评分员不商量也能判的完成判定。
2. **答案站得住**：每题至少一份 primary 参考答案；区分**可接受写法变体**与**实质错误**；
   每个必需要点被覆盖；事实/数字/引用全部来自输入材料（数字守卫拒绝材料外数字）。
3. **锚点打得齐**：每个维度每一档写成**可观察现象**（文本里能看到的事实/引用/小节/局部
   返修），附示例；给出分歧政策与“改锚点不改分数”的修订政策；每个维度每档必填。
4. **跑得可复现**：固定输入（sha256）、评分规则与锚点版本；`score.py` 确定性重算两次
   摘要一致；`reproducibility.json` 记录命令、环境、权限、预算与两次摘要。
5. **报告说得清**：逐题给出得分、证据引文、失败类型（题面/参考答案/锚点/执行/评分员/
   其他）与改进建议，能判断差距出在哪个环节，而不只是一个总分。

平台用官方 DeepSeek Harness 在 3 个固定案例上对比基础 Agent 与加载本 Skill 的 Agent；
**本 Skill 不含预置答案或正式案例结果**；`examples/` 只是自造的合成示例（2 题/4 提交）。
不联网、不调用外部 API、仅 Python 标准库。

## 何时使用

- 「为这个学科/材料设计 N 道可判定的学术写作题，并给出参考答案、评分锚点和评分表」
- 「给这些学生/模型提交双评、计算一致性、裁定分歧、给逐题报告与失败类型」
- 「检查一套写作题/参考答案/锚点能不能稳定判定，哪里需要改锚点」
- 「writing benchmark / 评测工具 / 锚点校准 / 标注一致性 / 复现记录」

**不适用**：替用户写论文正文、做真实远程阅卷/调用外部评分模型、做人类被试实验；
无提交时只做自造**校准提交**（`source=calibration`，明确非正式结果）来检验锚点与流程。

## 不可违反的规则

1. **题集基于给定材料**：每个 `must_include` 点必须有 `evidence: [{locator, quote}]`，quote
   逐字出现在 `SRC:…` 块中；`input_refs` 指向真实材料定位；不能凭领域标签补造材料。
   若输入已给任务（`provided_items`），最终题集必须保留这些 `item_id` 并补全判定要素。
2. **参考答案可接受且有边界**：至少 1 份 primary；每题尽量有 acceptable_variant；每份答案
   覆盖全部 `must_include`；`citations` 给出来源逐字引用；`variation_notes` 写明合法差异；
   `substantive_errors` 写明不可接受的错误及原因；**答案中的数字必须出现在材料中**
   （数字守卫拒绝编造）；答案文本 ≥100 字符。
3. **锚点必须可观察**：`anchors.json` 的维度/刻度与配置一致；每个维度覆盖 `min..max`
   每一档；每档 `observable` 写成文本里能看到的判断（≥25 字符且含可观察线索），
   `example` 具体；`disagreement_policy` 写明 |A−B|≥2 档必裁定；`revision_policy` 写明
   锚点缺陷通过下一版锚点修订、不回溯改本次分数。
4. **双评独立**：`work/rater_a.json` 与 `work/rater_b.json` 必须各自独立评分（先完成 A
   再评 B，B 不参考 A 的分数与理由），`blind_to_other: true`；评审键集必须完全一致
   （每个提交 × 题 × 维度）；每条评分必须附提交中的**逐字引文**证据；
   `level < max` 必须给出 `failure_type`（不能写 none），`level == max` 必须为 none；
   非 none 的失败类型（尤其题面/参考答案/锚点/评分员/其他）必须写 `note`。
5. **超一档分歧必须裁定**：|A−B|≥2 档的分歧逐条写入 `work/adjudication.json`，包含
   `resolution.final_level`（在刻度内）、`rationale`（≥25 字符）、`evidence`（提交逐字
   引文）、`cause`（prompt_ambiguity / reference_gap / anchor_ambiguity / execution_error /
   rater_error / other）；`cause=anchor_ambiguity` 必须给出 `anchor_revision`
   `{dimension, level, issue, revised_observable}`；恰好 1 档差异按平均四舍五入（半入）
   处理，可一并裁定。未完成裁定不得写 `final_ratings.json`。
6. **锚点修订与分数分离**：`score.py` 生成 `anchor_revisions.json`（下一版
   `anchors-v2-proposed`），不重写本次 `anchors.json`，不回溯修改本次分数（保持复现）。
7. **提交不可篡改**：输入提供的提交必须原样进入 `work/submissions.json`
   （`source=provided`，文本不得改）；无官方提交时每道题至少 2 份自造**校准提交**
   （`source=calibration`），明确标注非正式案例结果。
8. **报告数字必须与计算一致**：`validate.py` 重算一致性统计、最终档位、逐题/逐提交得分
   与失败类型次数，并与 `scores.json`、`agreement.json`、`evaluation_report.md` 比对；
   报告必须含每题每个提交的得分（`xx.x%`）、均分、总体得分、总体精确一致率、主导失败
   类型与改进建议。
9. **诚实状态**：`status.json` 分列 completed / not_completed / limitations；双评是同一
   Agent 两次独立盲评而非独立真人评分员；校准提交不是正式结果；锚点修订只进下一版；
   不写不存在的 benchmark 分数。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（含 `SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`（`case_id`、`task_instruction`、`output_contract`、`config`/`item_count`/`score_scale`/`dimensions` 等）、`/input/task.md`、源材料（TXT/MD/HTML/JSON/PDF/DOCX）、可选已给任务（`tasks`/`items`…）、候选提交（`submissions`/`responses`…）、评分表（`rubric`/`anchors`…） |
| 工作目录 | `/app/work` |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；**仅用 Python 3 标准库** |
| 输出 | `evaluation_report.md`、`items.json`、`reference_answers.json`、`anchors.json`、`anchor_revisions.json`、`submissions.json`、`ratings.json`、`agreement.json`、`scores.json`、`failure_analysis.json`、`evidence_map.json`、`change_log.json`、`reproducibility.json`、`status.json`、`result.json` |
| result.json | **必含 `case_id` + `output_contract` 每个字段**（除 `case_id` 外为相对路径，文件必须存在），另含 `status`、`summary`、`deliverables`、`sources`、`uncertainty`、`limitations` |

## 工作流（Step 0–9，命令可直接复制）

`PY=python3`，`W=/app/work`，`O=/app/output`。

### Step 0 — 探测与导入输入

```bash
python3 scripts/probe_env.py /input
python3 scripts/ingest.py --input /input --work /app/work
cat /app/work/inputs_report.json
```

`ingest.py` 输出 `work/inputs.json`（`config`：`item_count`、`score_scale`、`dimensions`、
`weights`、`repeat_runs`；`provided_items`；`provided_submissions`；`provided_rubric`；
`materials`）、`work/source_blocks.json`（`SRC:<file>#S####` 可引用材料块）与报告。
**核对**：`item_count`/刻度/维度是否与题面一致；提供了哪些任务与提交；材料块数。
任务/提交/评分表未被自动识别时，参考 `reference/design_schema.md` 手工读输入并在下一步
写全（不依赖自动识别的角色）。

### Step 1 — 设计题集 `work/items.json`

若输入给了任务（`provided_items`），保留其 `item_id` 并补齐判定要素；若未给，按
`config.item_count`（或题面要求）出题。每题字段（详见 `reference/design_schema.md`）：

```json
{
  "item_id": "W1", "title": "...", "type": "edit|summarize|critique|draft|extract|...",
  "difficulty": "basic|intermediate|advanced",
  "prompt": "自包含题面：角色/受众/任务/输入材料定位/格式/字数/引用要求/必需要点提示",
  "input_refs": ["SRC:source/paper.txt#S0001"],
  "must_include": [
    {"point": "可观察的必需要点", "evidence": [{"locator": "SRC:...#S0001", "quote": "逐字来源句子"}]}
  ],
  "acceptable_variants": ["合法写法变体 1", "..."],
  "forbidden_errors": ["不可接受的错误 1", "..."],
  "completion_rule": "两名评分员不商量也能判的通过条件（可观察）",
  "source_fidelity": "数字/条件/术语/引用不可凭空改变；冲突不得静默修正"
}
```

- 每题 `must_include` ≥2 条，每条至少一条逐字证据；`acceptable_variants` 与
  `forbidden_errors` 各 ≥1；`completion_rule` ≥20 字符；`input_refs` 非空且定位符有效。
- **题型分层**：按题面方向覆盖不同写作任务（改写/摘要/方法-局限/评述/数据抽取等），
  难度标 basic/intermediate/advanced；每题 `type` 与 `difficulty` 必填。
- 题面要“带够东西”：写明输入材料（定位到 `SRC:` 块）、指令、体裁/受众/格式、字数、
  引用规则、必需要点和完成判定。

### Step 2 — 写参考答案 `work/reference_answers.json`

每题至少 1 份 primary；建议再给至少 1 份 acceptable_variant（展示合法变体）：

```json
{"answers": [{
  "answer_id": "A-W1-P", "item_id": "W1", "kind": "primary",
  "text": "≥100 字符的完整参考稿……",
  "covers_must_include": ["题干 must_include 的 point 原文（全部）"],
  "citations": [{"locator": "SRC:...#S0001", "quote": "逐字来源句子"}],
  "variation_notes": ["写法/顺序/结构上可接受的变化"],
  "substantive_errors": [{"error": "不可接受错误", "why": "为什么是实质错误"}],
  "rationale": "为什么这份答案可接受"
}]}
```

- `covers_must_include` 必须**等于**该题 `must_include` 的全部 point（缺一不可）；
- `citations` 非空且逐字命中；`variation_notes` 与 `substantive_errors` 各 ≥1；
- 答案中的数字必须能在材料（`source_blocks.json` 全文）中找到，否则校验失败
  （题面/参考答案里不得编造数字；材料没说的写成“not stated/未确定”）。

### Step 3 — 写评分锚点 `work/anchors.json`

维度/刻度与 `config` 一致；每个维度每档写出**可观察现象**与示例：

```json
{
  "version": "anchors-v1",
  "score_scale": {"min": 0, "max": 3},
  "disagreement_policy": "|A−B|≥2 档的 pair 必须逐条裁定：final_level + rationale + 提交逐字引文 + cause；正好 1 档按平均四舍五入；相同档位直接采用。",
  "revision_policy": "若裁定归因于 anchor_ambiguity，必须在 anchor_revision 写明该档缺陷与新的可观察现象；锚点缺陷通过下一版锚点（anchors-v2）修订，不通过改本次分数掩盖。",
  "dimensions": [
    {"dimension": "source_fidelity", "weight": 1.0, "definition": "维度定义（≥20 字符）",
     "levels": [
       {"level": 0, "label": "缺失/错误", "observable": "文本里能看到什么（≥25 字符）", "example": "具体例子"},
       {"level": 1, "label": "主要缺口", "observable": "…", "example": "…"},
       {"level": 2, "label": "轻微问题", "observable": "…", "example": "…"},
       {"level": 3, "label": "完全满足", "observable": "…", "example": "…"}
     ]}
  ]
}
```

- 默认维度（可被 `config.dimensions` 覆盖）：`task_fulfillment`、`source_fidelity`、
  `citation_integrity`、`completeness`、`structure_editability`；
- **反例**（会被拒绝或判低分）：`observable` 写“回答很好/准确完整”这种主观评价、缺少
  某档、锚点与题面要求不一致、维度少于配置。

### Step 4 — 准备提交 `work/submissions.json`

- 输入提供提交（`provided_submissions`）时：**原样**写入（`submission_id`、`item_id`、
  `model_or_author`、`text` 完全一致，`source: "provided"`），不得改写或删改；每题提交会
  按 `item_id` 评分。若提供的提交缺 `item_id` 且只有一题，可补该题的 `item_id`（不改文本）。
- 无官方提交时：为每题自造至少 2 份**校准提交**（如一份强、一份弱），`source: "calibration"`，
  在报告中明确标注为非正式结果；校准提交同样必须有文本（≥40 字符）以检验锚点区分度。
- 评分只针对提交中出现的内容；证据引文必须逐字出现在提交文本中。

### Step 5 — 双评独立盲评（两次独立 pass）

**Pass A**：只读题面、锚点、提交文本，写 `work/rater_a.json`（`rater: "A"`,
`blind_to_other: true`, `pass_order: "first"`, `independence_note`）：

**Pass B**：**从头**按锚点重新评一次（不复制 A 的分数/理由；若环境支持可用新的子会话/
另一个模型作为 B），写 `work/rater_b.json`（`rater: "B"`, `pass_order: "second"`）。

每条评分：

```json
{"submission_id": "S1", "item_id": "W1", "dimension": "source_fidelity", "level": 3,
 "evidence": [{"locator": "SUB:S1", "quote": "提交中的逐字句子"}],
 "failure_type": "none", "note": ""}
```

- `locator` 用 `SUB:<submission_id>` 或 `SUB:<submission_id>#P###`（段落块）；`quote` 必须
  逐字出现在提交中；每个提交 × 所属题 × 全部维度都要有评分（键集一致）。
- `failure_type`：`level < max` 必须有非 none 类型（`prompt_ambiguity` / `reference_gap` /
  `anchor_ambiguity` / `execution_error` / `rater_error` / `other`），`level == max` 必须
  `none`；非 execution 类型（题面/参考答案/锚点/评分员/其他）要在 `note` 写具体原因。
  这直接决定后续“差距出在题面、答案、锚点还是执行”的判断与建议。

### Step 6 — 一致性统计与超一档分歧裁定

```bash
python3 scripts/compare_ratings.py --work /app/work
```

第一次运行会输出 `agreement.json`（各维度/总体：精确一致、相邻一致、平均绝对差、二次
加权 kappa；主要分歧 |A−B|≥2；轻微分歧 =1），并列出所有**未裁定的主要分歧**（退出码 2，
不写 `final_ratings.json`）。

然后写 `work/adjudication.json`（每条主要分歧 + 可选轻微分歧）：

```json
{"pairs": [{
  "submission_id": "S1", "item_id": "W1", "dimension": "source_fidelity", "rater_a": 3, "rater_b": 1,
  "resolution": {"final_level": 2,
                 "rationale": "≥25 字符：依据提交原文与锚点该档现象说明为什么落在此档",
                 "evidence": [{"locator": "SUB:S1", "quote": "提交逐字引文"}]},
  "cause": "anchor_ambiguity",
  "anchor_revision": {"dimension": "source_fidelity", "level": 1,
                      "issue": "该档把 A 现象与 B 现象混在一起",
                      "revised_observable": "≥30 字符的新可观察现象（下一版锚点用）"}
}]}
```

`cause` 选 `anchor_ambiguity` 则必须给 `anchor_revision`（`prompt_ambiguity` / `reference_gap`
/ `execution_error` / `rater_error` / `other` 则不需要，但要靠 rationale 说清）。
**原则**：锚点缺陷改锚点（下一版），不改本次分数；题面缺陷改题面；参考答案缺陷补变体/
错误清单；执行问题归到候选稿并给出反馈。

再跑：

```bash
python3 scripts/compare_ratings.py --work /app/work
```

通过后写 `work/agreement.json` 与 `work/final_ratings.json`（裁定的 final_level 优先；
其余 A/B 相同取原值，正好 1 档按平均四舍五入）。

### Step 7 — 确定性评分、失败分析与锚点修订

```bash
python3 scripts/score.py --work /app/work
```

输出：
- `work/scores.json`：逐题 × 提交的维度档位、raw_sum、score_percent（= Σ weight·(level−min) /
  Σ weight·(max−min) × 100）、每题均分、每个提交总体均分、各维度平均档位、确定性摘要；
- `work/failure_analysis.json`：失败类型次数（双评合计）、逐题主导失败类型与改进建议、
  总体建议（题面/参考答案/锚点/执行/评分员）；
- `work/anchor_revisions.json`：由 `anchor_ambiguity` 裁定生成的下一版锚点修订
  （旧现象来自本次 `anchors.json`，新现象来自 `anchor_revision.revised_observable`）。

### Step 8 — 生成评测报告与全部交付物（自动过门禁）

```bash
python3 scripts/build_report.py --work /app/work --outputs /app/output
python3 scripts/validate.py --work /app/work --outputs /app/output
```

`build_report.py` 先过设计门禁（`check_design`）、再运行两次 `score.py` 取得一致摘要
（复现性），然后生成：`evaluation_report.md`、`items.json`、`reference_answers.json`、
`anchors.json`、`anchor_revisions.json`、`submissions.json`、`ratings.json`（A/B/final）、
`agreement.json`、`scores.json`、`failure_analysis.json`、`evidence_map.json`、
`change_log.json`、`reproducibility.json`、`status.json`、`result.json`（`case_id` + 全部
`output_contract` 字段；未知字段写到 `contract_extra/<key>.json`），并自动跑输出校验。

### Step 9 — 交付前人工复核

复核 `evaluation_report.md`：题集要素齐全（输入材料/指令/格式/必需要点/变体/错误/完成
判定）；参考答案覆盖与变体/错误清单；锚点每档可观察；一致性表与裁定；**逐题每个提交的
得分（`xx.x%`）、证据引文、失败类型、改进建议**；锚点修订；复现记录（输入哈希、文件哈希、
命令、环境、两次摘要）；限制（双评是同 Agent 两次盲评；校准提交非正式结果）。确认
`result.json.status`、`uncertainty`、`limitations` 与事实一致，不编造平台分数。

## 输入映射与容错

| 情况 | 处理 |
|---|---|
| 输入给了任务（`tasks`/`items`/`prompts`） | `ingest` 提取为 `provided_items`；最终题集必须保留这些 `item_id` 并补齐判定要素 |
| 输入未给任务 | 按 `config.item_count`（或题面）从材料出题；至少 2 题；题型/难度分层 |
| 输入给了提交（`submissions`/`responses`/`drafts`/文件） | 提取为 `provided_submissions`；原样写入 `work/submissions.json`（`source=provided`），文本不得改 |
| 输入无提交 | 每题≥2 份自造**校准提交**（`source=calibration`），报告中标注非正式结果 |
| 输入给了 rubric/anchors | `ingest` 存 `provided_rubric`；可沿用其维度/刻度，但 `work/anchors.json` 必须给出每档可观察现象与示例 |
| 材料为 PDF/DOCX/HTML/JSON | 标准库提取为 `SRC:` 块（PDF 为 FlateDecode 文本回退；DOCX 走 `document.xml`）；失败时在限制中说明，不编造内容 |
| 多题/多提交 | 评分键 = 提交 × 所属题 × 全部维度；`scores.json` 按题汇总、按提交汇总；提交的 `item_id` 必填 |
| 评分分歧 | 超一档必须裁定；`anchor_ambiguity` 必带 `anchor_revision`；未裁定不生成最终评分 |
| 题面/参考答案/锚点缺陷 | 修订题面/参考答案/锚点版本；`change_log.json` 记录变化；不回溯改本次分数 |
| 校准/评分证据不足 | 评分必须有提交逐字引文；禁止无证据打档；`failure_type` 必须与档位一致 |
| `output_contract` 字段名不固定 | 按关键词映射（deliverable/reference/anchors/scores/report/evidence/change/reproducibility…）；未知字段生成索引文件 |

## 脚本清单

| 脚本 | 作用 |
|---|---|
| `probe_env.py` | 环境与输入盘点 |
| `bmlib.py` | 材料/提交块切分、逐字 quote 匹配、评分汇总、一致性统计（精确/相邻/平均差/二次加权 kappa）、最终档位、逐题/提交得分、失败类型与建议 |
| `ingest.py` | 发现并归一化材料/已给任务/提交/评分表/配置 → `inputs.json`、`source_blocks.json` |
| `check_design.py` | 设计门禁：题集要素与必需要点逐字证据、参考答案覆盖/变体/错误/数字守卫、锚点可观察性与档位、提供提交保真、校准提交要求 |
| `compare_ratings.py` | 双评校验、一致性统计、主要分歧列表、裁定校验（证据/原因/锚点修订）、最终档位 |
| `score.py` | 确定性评分、失败类型分析、锚点修订生成、确定性摘要 |
| `build_report.py` | 生成全部交付物、评测报告、证据映射、复现记录与 `result.json`，自动跑输出门禁 |
| `validate.py` | 重算一致性/最终档位/得分/失败次数/锚点修订，核对报告数字、输出哈希与契约字段 |
| `selfcheck.py` | 自造合成案例端到端自检（76 项断言，12 组负例） |

## 最小调用示例（合成，非正式案例）

`examples/synthetic_case/`：自造 1 篇合成论文、2 道已给写作任务（W1 编辑注释 / W2 方法
与局限摘要）、4 份已给提交（S1–S4，2 强 2 弱）、5 维度 × 4 档锚点、双评（20 对评分，2 处
主要分歧 + 3 处轻微分歧）、2 条裁定（含 1 条锚点修订）。`examples/example_output/` 是
运行后的完整输出。复现：

```bash
cd /skills/weekly-skill
python3 scripts/selfcheck.py --work /tmp/writing-bench-selfcheck
# → RESULT: PASS (76/76 checks)
```

合成结果：W1 均分 70.0%（S1 93.3% / S2 46.7%），W2 均分 73.3%（S3 93.3% / S4 53.3%）；
20 对评分精确一致 75.0%、相邻一致 90.0%、二次加权 kappa 0.6497；锚点修订 1 条
（`source_fidelity` 第 1 档）；失败类型 execution 19 / prompt 3 / anchor 1 / reference 1。

本地环境：Python 3.9+（标准库即可；无需联网或第三方包）。
