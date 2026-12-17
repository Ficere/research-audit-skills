# SUBMISSION — 实验方案可行性评估：提出方案，也说明依据和风险

## 好任务

**真实问题**：实验方案在纸面上几乎都通得过——技术路线清楚、指标合理、方法有文献。真正
决定能不能开工的是另一组约束：设备是否到位/能不能约到、外协或采购要等多久、耗材规格与
货期、预算够不够、样本来源与数量够不够、参数是否在协议/设备允许范围内、每一步占多少
时间、出问题怎么处置、涉及人体/动物/危险试剂/个人数据要哪级审批、审批要多久。这些约束
分散在方案、设备清单、采购记录、SOP 与审批表单里，需要有人逐条对上；而现有 AI 常只评
“技术是否合理”，把方案没写的内容默认成已满足，时间/成本靠感觉给数，结论停在“建议进一步
确认”，过程不留原文定位与版本。

**为什么值得做**：审查结论要能进入真实科研流程（内部评审、送审前自查），就必须满足三点：
落到方案的具体章节/参数/清单行；结论可执行（“有条件可行”写清是哪些条件）；同一输入换人
按记录复跑能得到可比较结论。本 Skill 把“契约建模 → 确定性重算 → 逐版本判定 → 证据/风险/
确认项 → 校验门禁”固化为可重复流程；平台用固定 3 案例、基础 Agent vs Skill Agent 对照
（3 次重复）评效果与增益。

**边界**：不做实验执行、数据分析、文献综述、论文写作；伦理/安全只指出需要哪级审批与材料，
不作最终合规裁定。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、运行契约、Step 0–7
工作流、七类约束、verdict/严重度规则、异常处理、限制），读取后可独立照做。

**文件清单**（33 个文本文件，约 420 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/probe_env.py` | 环境探测（PDF/OCR 路线） |
| `scripts/discover_input.py` | `case_id`、`output_contract` 字段→文件名映射、材料清单 |
| `scripts/extract_docs.py` | 全部材料（PDF/DOCX/TXT/JSON/CSV）→ `[bNNNN]` 块全文 + `case.json` 对象表/叶子 + `case.pretty.json`/`case_tables.txt` |
| `scripts/calc_checks.py` | 确定性算术：费用 Σ(qty×price) 对预算；步骤 DAG 关键路径 + max(材料货期, 审批周期) + 设备预约等待 对期限；样本可用=available×yield 对需求；参数有限域；设备状态可用/外协/采购/缺失；必需验证规则；风险/伦理缺口；逐版本 verdict + blockers/conditions |
| `scripts/validate_review.py` | 审查门禁：字段枚举、七类覆盖、版本判定与重算一致（不一致需 override_reason+证据）、`source_ref` 可解析、引文逐字、计算 result 与重算一致、建议可执行、风险/确认项齐全 |
| `scripts/assemble_outputs.py` | 生成 `feasibility_report.md`/`findings.json`/`plan.json`/`risks.json`/`calculations.json`/`evidence.json`/`checklist.json`/`result.json`，按契约写文件 |
| `scripts/auditlib.py` | 文本规范化、JSON 读写 |
| `scripts/selfcheck.py` | 合成案例端到端自检（含负例与异常路径） |
| `reference/*.md` | 七类约束清单、verdict/严重度/类型与计算规则、`analysis.json` 与 `feasibility_review.json` schema、误判/编造防护、报告模板 |
| `templates/*.json` | analysis / checklist / risk_register 模板 |
| `examples/` | 合成输入与示例输出（明确标注示例，非正式案例答案） |

**关键设计（针对评分点）**：

- **七类约束逐项审查**：假设与变量、对照、设备与材料、时间与成本、参数范围、风险与异常、
  伦理与安全；`seven_constraints` 七键必填 + `checklist.json` 覆盖记录 + 报告覆盖表。
- **“没写 ≠ 满足”**：设备状态/审批状态/参数域/等待天数缺省即记 `unknown`/待确认；
  `validate_review.py` 对输入中 “not specified” 条件要求在审查中被处理，否则报错。
- **版本全覆盖**：3 个候选版本每个都要判定；推荐版本必须是重算的 `feasible`/
  `conditionally_feasible`；最终 `plan` 明确 `version_basis`，并给拒绝版本的原因。
- **真实算术与可复核**：预算/工期/样本/参数全部由 `calc_checks.py` 用输入契约重算；
  finding 的 `calculation`（公式/输入/结果/限值/判定）与重算值不一致会被校验拒绝；
  `source_ref`（`case.json#路径` 或 `文件#块号`）可解析，`quote` 逐字校验。
- **可执行结论**：`infeasible` 给 `blocking_reasons`；`conditionally_feasible` 给
  `conditions`（谁/何时/确认什么）；风险登记表有 trigger/mitigation/fallback/escalation；
  `confirmations` 列伦理/安全/设备/采购/专家确认项；建议门槛拒绝空话。
- **异常与诚实**：缺页/缺参数/设备不明/伦理未定/方案矛盾直接落入 `unknown`/待确认；
  PDF 提取多级回退；`status` 只有 `ok/partial/failed` 且由脚本按实情填写。
- **可复用**：无案例硬编码；输入 schema 不固定时由 Agent 映射到 `analysis.json` 并标来源；
  脚本仅标准库，换实验类型/方案篇幅即可复用。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
# 读 case_tables.txt / materials.txt → 写 work/analysis.json
python3 "$SKILL/scripts/calc_checks.py" --work "$W"
# 读 calculations.json → 写 work/feasibility_review.json
python3 "$SKILL/scripts/validate_review.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/`、示例输出 `examples/example_output/`（`case_id=SELF-FEAS-01`，
**仅为示例**）；复现：`python3 scripts/selfcheck.py --work /tmp/feas-selfcheck`。

**适用条件**：实验方案（单版本或多版本）+ 可读的资源/价格/排期契约、参数域或必需验证；
材料可为 PDF/DOCX/TXT/MD/JSON/CSV，或 `case.json` 内嵌结构。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 outputs/scripts/selfcheck.py --work work` → **`RESULT: PASS (34/34 checks)`**：
   - 抽取：协议文本成块、`candidate_plans` 表（3 行）与参数域被识别并进入 `materials.json`；
   - 重算：P1 费用 10,880、P2 费用 5,584、P2 工期 42 天（= 42 天上限，18 步 + max(7 d 货期,
     20 d 审批) + 4 d 外协等待）、P1 参数越界（18,000 rpm > 15,000 等）、P3 样本缺口（40 < 48）；
     三个版本 verdict 分别为 infeasible / conditionally_feasible / infeasible；推荐序列首项 P2；
     每个方案 4 条必需验证规则全部求值；
   - 校验门禁：8 条 findings + 7 类覆盖 + 3 条风险/确认项通过；负例分别被拒绝并给出原因：
     把 P2 写成 `feasible`（与未决条件矛盾）、P2 工期 calculation 写 99（与重算不符）、
     不存在的 `source_ref`、泛泛建议“完善方案”、伪造引文、删掉 `controls` 约束类别；
   - 组装门禁：`result.json` 含 `case_id`、`recommended_plan=P2`、7 类覆盖、8 条
     `finding_items`、推荐方案可执行计划；报告含重算费用 5584；`plan.json`/`risks.json`/
     `calculations.json`/`checklist.json` 齐备；
   - 异常路径：缺 `analysis.json` 时 `calc_checks.py` 直接报错退出（不编造数字）。
2. **确定性**：同一 `analysis.json` 重复运行，重算结果一致；所有数字来自输入字段，
   无随机/估算成分（除报告时间戳）。
3. **防“没写=满足”**：P1 伦理状态未写 → 计为条件/待确认而非通过；输入中 “not specified”
   条件若未在任何确认项/缺失信息中体现，校验直接报错。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数；
- 未做本地“基础 Agent vs Skill Agent”对照实验——该对照由平台在固定案例 × 3 次重复上产生；
  本包提供可复跑的流程、合成自检与可复算的公式/证据；
- 隐藏案例的输入 schema 未知：`analysis.json` 的映射由 Agent 按材料完成，如果映射错误，
  重算会随之错误；SKILL.md 要求回原料核对并在 `source_ref` 标来源；
- 工期模型是保守估算（关键路径 + max(货期, 审批) + 设备等待），未覆盖逐日日历级资源冲突
  （可在 `analysis.json` 用步骤/等待表达并写假设）；
- 本地环境无 `pdftotext`/PyMuPDF，PDF 只测了内置回退的简单文本 PDF；真实环境优先使用
  外置提取器（`probe_env.py` 检测），复杂/扫描件需 OCR 或 harness 自带 PDF 工具。
