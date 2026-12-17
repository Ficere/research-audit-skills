# 严重度与问题类型（可行性审查）

## 判定（verdict）

| verdict | 含义 | 规则 |
|---|---|---|
| `feasible` | 可行 | 全部硬约束满足、无未决条件（预算/工期/样本/参数/设备/伦理/验证全部通过） |
| `conditionally_feasible` | 有条件可行 | 无硬阻断，但存在必须满足的前置条件（审批待批、设备需预约/外协、材料在途、缺失信息需确认、风险缓解未定）。条件必须写成可执行/可确认的条目 |
| `infeasible` | 不可行 | 存在至少一个硬阻断：超预算、超工期、样本不足、参数越界、必需设备缺失、必需验证失败、高严重度风险无 fallback、伦理审批不可能在工期内完成 |
| `not_assessable` | 无法评估 | 核心数据缺失（无价格/无工期/无样本信息）导致无法判断，且无硬阻断 |

**判定以 `calc_checks.py` 重算为准**。审查结论与重算不一致时，必须在
`plan_verdicts[].override_reason` 说明哪条输入/契约理解有误并给出证据；否则校验不通过。

## 问题严重度（finding severity）

| 严重度 | 判定规则 | 例子 |
|---|---|---|
| `critical` | 直接阻断开工/使方案在契约下不可行 | 参数越界（18000 rpm > 15000）；样本缺口；预算超限；必需设备缺失；高严重度风险无 fallback；审批不可能赶上 |
| `major` | 使方案只能在条件满足时成立，或明显影响成本/时间/合规；需要返工/确认 | 审批 pending 20 天正好顶满工期；外协设备 4 天等待未预约；材料货期未写进计划；官方文件/契约冲突 |
| `minor` | 不影响可行性的补充/规范项 | 未写采购触发日期；缺失信息不阻断但影响复核；建议补充说明 |

避免所有问题同一档：至少按“是否阻断 / 是否需条件 / 是否仅补充”区分。同档 ≥80% 时在
`run_notes.json` 说明理由。

## 问题类型（finding type）

- `error`：违反契约/协议/参数的确定错误（越界、超限、样本不足、与契约数值矛盾）；
- `insufficient_evidence`：未说明/未确认/状态未知（“方案没写”），或证据不足以支持可行判定；
- `suggestion`：不是错误，而是可执行改进建议（明确标为建议）；
- `unverifiable`：输入不足无法核验（缺日期、缺日历、缺容量），标待确认。

## 计算字段（finding.calculation）

```json
{"formula": "steps_critical_path_days + max(material_lead_days, approval_lead_days) + booking_wait_days",
 "inputs": {"steps_days": 18, "material_lead_days": 7, "approval_lead_days": 20, "booking_wait_days": 4},
 "result": 42, "limit": 42, "unit": "days", "verdict": "pass"}
```
- `result` 必须与 `calc_checks.py` 重算值（实际值/限值/差值之一）一致；
  不一致会被校验拒绝——不要手写“大概”的数字；
- 公式要能让人复算；输入取自契约/方案/协议并在 `evidence.source_ref` 给出位置；
- 没有计算的定性问题（风险缺口、缺声明、待确认）可不填 `calculation`。
