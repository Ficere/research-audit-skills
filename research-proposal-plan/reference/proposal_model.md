# proposal.json — 开题报告/研究计划书单一事实源（schema）

`render_proposal.py` 只读它；`proposal.md`、`proposal.docx`、`preview*.png`、
`proposal.pdf`、`evidence_map.json`、`changes.md`、`result.json` 都由它派生。改文稿 =
改它再重渲染（手改 md 会与 evidence_map 脱节）。

## 顶层

```json
{
  "case_id": "PROP-01", "title": "…", "subtitle": "…", "version": "v1",
  "language": "zh", "summary": "可选：摘要（不写则自动生成）",
  "constraints": { ... },
  "background": { ... },
  "research_questions": [ ... ],
  "objectives": [ ... ],
  "technical_route": { "work_packages": [ ... ], "notes": "…" },
  "milestones": [ ... ],
  "risks": [ ... ],
  "expected_outcomes": [ ... ],
  "budget": [ ... ],
  "citations": [ ... ],
  "claims": [ ... ],
  "change_log": [ ... ],
  "uncertainties": [ "…" ],
  "provenance": [ ... ]
}
```

## constraints

```json
{"duration_months": 24, "budget_total": 600000, "currency": "CNY",
 "personnel": ["2 名博士生"], "data": ["公开队列 GEO", "12 例临床配对样本"],
 "ethics_required": true, "deadline": "2027-03-31",
 "sources": ["guidelines.md#L4", "guidelines.md#L5", "guidelines.md#L13"]}
```

- `duration_months` 必填（校验会在缺失时 FAIL，防止「排不开」）；来自指南/任务，换算
  「2 年」=24。找不到时先问用户，或在 `constraints` 写有依据的假设并进 `uncertainties`。
- `budget_total` + `currency`：预算项存在时必须给出（否则无法校验是否超支）；
  「60 万元」→ 600000，CNY。不要把设备费上限当总预算。
- `ethics_required`：指南出现伦理审查/知情同意/IRB → true（风险必须含 ethics 类）。
- `sources`：上述数值/条件的来源行；会进 `result.json.sources`。

## background

```json
{"gap": "已知—未知—待验证的缺口陈述（不是文献罗列）",
 "known": ["12 例配对样本 log2FC=1.8 [K1]", "…"],
 "unknown": ["X 是否直接改变免疫细胞杀伤", "…"],
 "claims": ["K1", "K2"]}
```

`gap` 必须非空；`known` 必须非空；`claims` 引用 `claims` 里的 id（正文渲染为 `[K…]`）。

## research_questions（1–3 个）

```json
{"id": "RQ1", "question": "…是否…？",
 "falsifiable": "若校正后 HR<1.2 或 p≥0.05，或每组 64 例无法复现 0.8 效应量，则否定。",
 "claims": ["K1", "K3"]}
```

- 超过 3 个问题校验报错（开题要收敛）。`falsifiable` 必填：写清否定条件（阈值/样本/
  时间口径）；`claims` 可选但建议给出。

## objectives

```json
{"id": "O1", "maps_to": "RQ1", "objective": "建立独立关联并给出效应量",
 "metric": "校正后 HR / C-index", "threshold": "HR≥1.5 且 p<0.05；C-index≥0.65",
 "sample": "公开队列 n=480 + 配对 12 例", "control": "癌旁配对；校正模型",
 "timepoint": "第 12 月", "timepoint_month": 12, "claims": ["K3"]}
```

- `maps_to` 必须是问题 id；`metric`/`threshold`/`sample`/`control`/`timepoint` 五项缺
  一不可（可考核）。`timepoint_month`（可选）若给必须 ≤ `duration_months`。
- 每个问题至少一个目标；每个目标至少被一个 `expected_outcomes` 覆盖。

## technical_route.work_packages

```json
{"id": "WP1", "name": "…", "covers": ["RQ1"],
 "inputs": ["公开队列", "临床样本"], "methods": ["单细胞 QC", "Cox 模型"],
 "outputs": ["关联报告", "候选清单"], "depends_on": []}
```

- `inputs`/`outputs` 非空（每一步都要有输入、有交付给下一步的输出）；`depends_on`
  必须是已有 WP 且无环；`covers` 指向问题 id；每个问题至少被一个 WP 覆盖。
- `technical_route.notes` 可写关键路径/并行说明（渲染为正文）。

## milestones

```json
{"id": "M1", "month": 6, "wp": "WP1", "deliverable": "…", "acceptance": "…"}
```

- `month` 必填且 ≤ 周期；`wp` 必须是工作包 id；每个工作包至少一个里程碑；交付物与
  验收标准必须可判定（指标/阈值/产物）。里程碑月份建议递增；最后一个里程碑早于周期
  80% 会有警告（把剩余时间用起来或说明）。

## risks

```json
{"id": "R1", "category": "data|method|schedule|ethics|compliance|other",
 "risk": "…", "trigger": "触发信号（可观察的阈值/事件）", "impact": "影响范围",
 "fallback": "备选方案", "decision_point": "决策点/例会", "decision_month": 9}
```

- 必须覆盖 `data`、`method`、`schedule` 与 `ethics`（`ethics_required` 时；否则
  `ethics` 或 `compliance`）。每项必须有 `trigger`/`impact`/`fallback`/`decision_point`；
  `decision_month`（可选）必须 ≤ 周期。

## expected_outcomes

```json
{"id": "D1", "outcome": "…", "maps_to": ["O1"], "verification": "…",
 "timeline": "第 12 月", "month": 12}
```

- `maps_to` 非空且指向目标；每个目标至少被一个成果覆盖；`verification` 必填；
  `month`（可选）≤ 周期。

## budget

```json
{"item": "单细胞测序与组学检测", "category": "检测", "amount": 240000,
 "months": 12, "basis": "28 例 × 约 6000 元/样本 + 复核"}
```

- `amount` 为数字且 ≥0；合计必须 ≤ `budget_total`（超过 FAIL）；`months`（可选）≤ 周期；
  `basis` 写清数量/单价/估算依据（缺失会警告）。金额单位与 `currency` 一致。
- 合计低于上限 30% 会警告（资源不足或预算表不全）。

## citations

```json
{"id": "C1", "ref": "Zhang et al., 2023, Nature Cancer. doi:10.1038/…",
 "source": "references.md#L3", "verified": true, "note": ""}
```

- 只列材料里真实出现的引用（DOI/URL/作者年份）；`verified: false` 表示未核验（校验
  警告，且相关论断不应只依赖它）；`source` 指向材料行。

## claims（论断 → 证据）

```json
{"id": "K1", "text": "X 在肿瘤组织中高表达（log2FC=1.8, p=0.004）",
 "evidence": [{"type": "source_data", "ref": "prelim_data.md#L3",
               "quote": "log2FC=1.8（p=0.004）"},
              {"type": "citation", "ref": "C1"}],
 "confidence": "moderate"}
```

`evidence[].type`：

| type | 必填 | 校验 |
|---|---|---|
| `citation` | `ref` = 引用 id | id 必须在 `citations` 里；未核验引用给警告 |
| `source_data` | `ref` = `file#Lx`、`quote` = 原文摘录 | 回读源文件，摘录必须出现（改写/编造 FAIL） |
| `assumption` | `why` | 不校验来源；代表未证实假设（`confidence` 标 low） |
| `judgment` | `why` | 作者/专家判断，写明理由 |

正文根据 `background.claims`、`research_questions[].claims`、`objectives[].claims`
渲染 `[K…]`；未被任何章节引用的 claim 会警告。

## change_log / uncertainties / provenance

- `change_log`：`[{action, reason, manual_confirmation?}]`——修改动作、原因、人工确认项；
  自动追加 4 条系统动作（extract/validate/render/finalize）。
- `uncertainties`：未核验引用、假设（如入组速度）、冲突、缺口；进 `exceptions` 与
  `changes.md`。
- `provenance`：约束/事实/引用抽取与对齐方式。
