# final_plan.json / revisions.json schema 与锚点

## 1. `work/final_plan.json`

| 字段 | 必需 | 说明 |
|---|---|---|
| `plan_id` | 是 | 如 `FP1` |
| `title` | 否 | 方案标题（方案 md 用） |
| `based_on` | 建议 | 候选 `plan_id`（`P1`/`P2`/`P3`）；不填则无法核对 refinement 差异 |
| `origin` | 否 | `refined_from_candidate` / `generated` / `selected_candidate` |
| `objective` | ★ | 研究目标（≥8 字/等价），写清要回答什么 |
| `status` | 是 | `ready_with_confirmations` / `ready` / `partial` |
| `boundary_statement` | 否 | 一句话边界声明（方案 md 文首） |
| `hypotheses[]` | ★ | `id`、`statement`、`falsifiable_by`、`basis` |
| `variables[]` | ★ | `name`、`role`、`operational_definition`、`measurement`、`unit`、`range`；可加 `basis` |
| `controls[]` | ★ | `id`、`type`、`description`、`excludes` |
| `parameters{}` | ★ | 参数名→数值；覆盖 domain 参数（不适用放 `not_applicable_parameters`） |
| `parameter_sources{param: str}` | ★ | 每个参数的依据（equipment_manual/literature/pilot/contract/protocol + 说明） |
| `not_applicable_parameters` | 否 | `{param: "理由"}` 或自定义结构 |
| `steps[]` | ★ | `id`、`name`、`duration_days`、`depends_on`、`equipment_id`、`criterion` 或 `outputs`、可选 `inputs`/`parameters`/`start_day`/`end_day` |
| `samples{}` | ★ | `required`、`available`、`unit`；可选 `note` |
| `line_items[]` | ★ | `item`、`qty`、`unit_price`（=合同价）、`currency`、`lead_time_days`、`spec`、`category`、可选 `anchor` |
| `decision_criteria[]` | ★ | `id`、`endpoint`、`analysis`、`success_criterion`、`failure_criterion`、可选 `hypothesis_id` |
| `risks[]` | ★ | `id`、`risk`、`trigger`、`alternative`（或 `fallback`）、`severity` |
| `confirmations[]` | ★ | `id`、`topic`、`question`、`why`、`owner`、`status`（open） |
| `assumptions[]` / `uncertainties[]` | 建议 | 假设与不确定性（进 change_log.unresolved） |
| `accepted_deviations[]` | 条件 | 无法避免的硬约束/必需验证失败：`{constraint, justification, alternative}` |
| `manual_validations` | 条件 | 无法自动求值的规则：`{rule_id: {method, result: "pass", evidence}}` 或 list `[{id, method, result, evidence}]` |
| `cost_total` / `duration_days` | 可选 | 若写，必须等于 `recompute.py` 的重算值（`E_DECLARED_MISMATCH`） |

## 2. `work/revisions.json`

```json
{
  "case_id": "…",
  "versions": [
    {"plan_id": "P1", "version": "v1", "verdict": "rejected",
     "reasons": ["…"], "constraint_failures": ["param_out_of_domain:centrifuge_rpm", "…"],
     "evidence": "calc:candidates.P1.negatives"},
    {"plan_id": "P2", "version": "v2", "verdict": "recommended",
     "reasons": ["…"], "constraint_failures": [], "evidence": "calc:candidates.P2.cost_total"},
    {"plan_id": "P3", "version": "v3", "verdict": "rejected", "…": "…"}
  ],
  "recommended": "P2",
  "refinements": [
    {"field": "parameters.seeding_density_per_well", "from": 10000, "to": 8000,
     "reason": "…", "evidence": "SRC-1"}
  ],
  "notes": "…"
}
```

- `versions`：每个候选一条（缺一报 `E_REVISION_MISSING_VERSION`）；`verdict` ∈
  `viable`/`recommended`/`conditional`/`rejected`。规则：重算有 `negatives` 或 `failed_validations`
  的候选不能判 `viable/recommended/conditional`（`E_REVISION_CONTRADICTS_CALC`）；`rejected`
  但重算无失败会 `W_REJECTION_WITHOUT_CONSTRAINT`（若因科学原因否决，在 reasons 写可核验理由）。
- `recommended`：必须在候选中且可行（否则 `E_RECOMMENDED_NOT_VIABLE`）；与 `final_plan.based_on`
  不一致会告警。
- `refinements[]`：final 相对 `based_on` 的每个改动（`parameters.*`、`samples.*`、
  `line_items[item].qty`）都需一条，`field` 精确匹配，`from`/`to` 与实际一致，`reason` 与
  `evidence` 非空；`evidence` 可为锚点或 `calc:…`。也可放 `final_plan.refinements`。
  无改动时写 `final_plan.no_change_reason` 或空 `refinements`。
- `version_diffs` 由脚本补进输出（相邻版本字段差异），不用手写。

## 3. 锚点（evidence anchors）

出现在 `basis`/`anchor`/`anchors`/`source_ref`/`evidence`/`calc_ref`/`ref` 字段中的字符串，支持：

| 形式 | 解析 | 例 |
|---|---|---|
| `case.json#路径` | 在 case.json 中按点/方括号解析 | `case.json#price_contracts[0]`、`case.json#candidate_plans[1].parameters.centrifuge_rpm`、`case.json#parameter_domains[2]` |
| `calc:路径` | 在 calculations.json 中解析 | `calc:candidates.P2.cost_total`、`calc:candidates.P1.negatives`、`calc:final_plan.duration_days` |
| 来源 id / `source:id` | `contracts.sources[].id`/`name`/`path` | `SRC-1`、`source:SRC-2` |
| 材料路径/文件名 | `materials_index.json` 的 `source_path` 或 basename | `protocol.txt` |
| `quote`（可选） | 必须为 case.json 或材料抽取文本的逐字子串（空白归一后） | — |

要求：至少 3 个可解析锚点（`E_TOO_FEW_ANCHORS`）；每条假设的 `basis` 必须可解析
（`E_HYPOTHESIS_BASIS_UNRESOLVED`）；解析不了的锚点报 `E_UNKNOWN_ANCHOR`；给了 `quote` 但
不是原文报 `E_QUOTE_NOT_IN_SOURCE`。`evidence.json` 会列出每个锚点的解析值与来源定位。

## 4. 输出 `plan.json` 摘要

`plan.json = {case_id, status, plan_id, based_on, objective, recomputed:{cost_total, budget_limit,
duration_days, duration_formula, critical_path_days, lead_time_max_days, approval_lead_days,
booking_wait_days, window_days, samples, negatives, validation_results}, final_plan, …}`；
`calculations.json` 保留全部候选与 final 的重算明细，供评审独立复核。
