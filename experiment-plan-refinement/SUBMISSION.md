# SUBMISSION — experiment-plan-refinement（实验方案生成与优化 / challenge-cf1995b5）

作品：**experiment-plan-refinement**（`SKILL.md` + `scripts/` + `reference/` + `templates/` + `examples/`）
公开链接：https://github.com/Ficere/research-audit-skills/tree/main/experiment-plan-refinement

## 好任务

**面向什么任务**：organizer 给一个 `generate_and_revise_plan` 案例——研究目标、真实科学来源、显式的
资源/价格/排期合同（设备量程、预约等待、单价、货期、预算、时间窗）、有限参数域与必需验证，以及
**每 case 3 个带版本的候选实验方案**。要求把它变成一份**可排期、可执行、可复核**的实验方案：
假设可证否、变量有操作定义、对照能排除混杂、步骤绑定设备/时长/判读标准、参数在域与设备量程内、
成本与工期算得出来、风险有触发判据与备选路径、安全/伦理/设备/专家事项列为人工确认；同时说明
为什么选某个候选、最终方案相对候选优化了什么。输出按题面要求含"实验方案 + 依据与风险 + 确认项"
与 `result.json` 合同字段。

**明确不处理**：只做可行性审查而不产出方案；实验执行、数据分析、论文写作；替代真实安全/伦理
审批；把 organizer 前瞻性合同写成真实实验室/供应商/审批。

**为什么值得做**：现有 Agent 生成的方案通常是"准备样品—设置对照—检测分析—统计分析"的通用流程：
变量只有名字没有操作定义、对照只有空白没有阳性、参数不写量程与单位、成本与工期拍脑袋、风险只写
"注意安全"。本作品把这些问题变成**可复算**的硬门禁：每个候选版本的 成本=Σqty×合同单价、
工期=关键路径+max(货期,审批)+设备等待、样本缺口、参数域/设备量程、必需验证逐条求值，推荐与否决
必须与重算一致；最终方案的每处改动都必须有 `field/from/to/reason/evidence`。产出的是可进排期表
和评审的初稿，不是建议。

## 好作品

**分工**：
- `SKILL.md`：触发条件、6 条不变量、运行契约、Step 0–8 可复制命令、错误码修法表（24 类）、异常处理
  表（字段名不同、未知验证类型、域与设备量程冲突、日期窗口、币种单位、无价格合同、全部候选不可行…）。
- `scripts/`（Python 标准库）：
  - `read_case.py` 读 case + 抽取材料（PDF 多后端 + 内置回退/DOCX/JSON/CSV/TXT）；
  - `extract_plan.py` 容错归一 contracts（resources/prices/budget/deadline/domains/validations/sources）
    与候选（parameters/samples/line_items/steps/risks/ethics…，带 `source_ref`/`field_sources`），
    并算相邻版本的逐字段差异；
  - `recompute.py` 确定性重算（合同价成本、DAG 关键路径+货期/审批/设备等待、样本缺口、参数域、
    设备 `max_*/min_*` 量程、必需验证规则求值、`negatives`/`conditions`/`viable`）；
  - `validate_plan.py` 硬门禁（六类要素、假设可证否+basis、变量角色与操作定义、对照 excludes、
    参数来源、步骤 DAG、判读标准、风险 trigger+alternative、确认项三主题、重算一致性、
    合同价、声明值与重算相等、版本判定与重算一致、refinements 完整、锚点解析）→ `validation.json`
    + `evidence.json` + `audit_report.md`；
  - `assemble.py` 组装 11 个交付物（可执行方案 md 12 节、plan/calculations/revisions/risks/
    confirmations/evidence/validation/change_log/result）+ 组装门禁（validation PASS + 输入未变）；
  - `selfcheck.py`：合成 LDH 实验 case（自造，非隐藏）全流程 + 14 个负例 + 确定性 + stale 拒绝。
- `reference/`：六要素与判读标准/确认项清单、final_plan/revisions schema 与锚点格式、合同算术
  （公式、规则类型表、negatives/conditions）、质量清单。`templates/`：final_plan、revisions、result 骨架。
- `examples/synthetic_case/`：自造 A549 二氧化硅纳米颗粒 LDH 释放 case（3 候选 P1/P2/P3、4 资源合同、
  4 价格合同、6 参数域、6 必需验证、2 来源材料）+ 自检用 final_plan/revisions；`examples/example_output/`
  为自检产物（标注示例）。

**关键判断规则**：以合同为准（价格/量程/预算/窗口/域）；候选版本按重算判定（有 negatives 或
failed validations 不得判 viable/recommended/conditional）；`passed=null` 的规则不能默认通过，必须
`manual_validations` 给方法与证据；无法避免的偏差必须 `accepted_deviations` 写 justification 与
alternative；最终方案改动必须 `refinements` 逐项有理由+证据；全部锚点（`case.json#…`、`calc:…`、
来源 id、材料路径）可解析、引文逐字。

**调用与复用**：`probe_env → read_case → extract_plan → recompute →（写 final_plan.json +
revisions.json）→ recompute → validate_plan → assemble`。换 case 只换 `/input`；脚本无案例硬编码、
无预置答案；合同算术可迁移到其它湿实验方案。

## 好效果

**实际做过的验证（可复跑）**：`python3 scripts/selfcheck.py --work <work>` → `RESULT: PASS (43/43 checks)`
（合成案例，不是隐藏/正式案例）。真实跑了完整流程：

- 归一结果：3 候选、4 资源合同、4 价格合同、6 参数域、6 必需验证、预算 24,000 CNY、窗口 42 天
  （2027-03-01..2027-04-11 含首尾）；相邻版本差异 P1→P2 17 项、P2→P3 2 项；
- 重算：P1 成本 8,090、工期 20 天（11+6+3），negatives = 样本缺口（60>48）+ rpm 18,000 越域且超
  EQ-CENT 15,000 + 孵育 58 min 不在 [15,30,45]，V4/V5 失败；P2 成本 **4,310**、关键路径 7.5 天
  → 工期 **16.5 天**（7.5 + max(6,0) + 3）、样本 48/48、参数全部在域且在设备量程内、V1–V6 全过、
  `viable=true`；P3 成本 4,310、工期 16.5 天，negatives = 样本缺口（52>48）+ 40 °C 越域且超
  EQ-INC max_temp_C 37，V6 失败；
- 最终方案（基于 P2，接种密度 10,000→8,000）：成本 4,310、工期 16.5 天、样本 48/48、6 项必需验证
  全 PASS、negatives 为空；`validate_plan PASS`：六要素全 true，假设 2、变量 4（含独立/因变量/
  混杂）、对照 3（vehicle/positive/blank，各有 excludes）、步骤 6（DAG 最长路 7.5 天）、判读标准 2、
  风险 3、确认项 4（安全伦理/设备/专家/物料），18/18 锚点解析（来源 id、`case.json#price_contracts[i]`、
  `calc:candidates.P2.*` 等）；
- 组装 11 个交付物非空；`experimental_plan.md` 12 节、6,955 字符，含 4310/16.5/42 等重算数字；
  `result.json` 含 `case_id` 与 6 个合同字段（experimental_plan→experimental_plan.md、
  basis_and_risks→risks.json、confirmations→confirmations.json、evidence→evidence.json、
  change_log→change_log.json）、`plan.json` 含重算摘要、`revisions.json` 含 3 版本+1 refinement+
  2 组版本差异、`change_log.json` 含 6 步动作与 4 条 open unresolved；
- 确定性：重跑 recompute+validate 的 `calculations.json` 与 `validation.json` 完全一致；
  `assemble.py` 拒绝校验后被改动的 `final_plan.json`（stale validation）；
- **14 个负例**逐个命中预期错误码：手写成本 9999→`E_DECLARED_MISMATCH`、单价 3000→
  `E_PRICE_MISMATCH`、rpm 20,000→`E_NEGATIVE_CONSTRAINT`、删 falsifiable_by→
  `E_HYPOTHESIS_NO_FALSIFIER`、只留空白对照→`E_CONTROLS_TOO_FEW`、删风险备选→
  `E_RISK_NO_ALTERNATIVE`、删设备确认项→`E_CONF_TOPIC_MISSING`、P1 判 viable→
  `E_REVISION_CONTRADICTS_CALC`、未记录的参数改动→`E_UNDOCUMENTED_REFINEMENT`、未知锚点→
  `E_UNKNOWN_ANCHOR`、删失败判据→`E_DC_FIELD`、未知步骤依赖→`E_STEP_DEP`、缺 P3 版本→
  `E_REVISION_MISSING_VERSION`、未知验证类型→`E_VALIDATION_UNVERIFIED`。

**仍会失败/有限制**：隐藏 3 个案例的字段名/单位/规则类型未见过，`extract_plan.py` 按常见别名容错，
必要时需按 `case_brief.json` 的 `plan_keys`/`contract_keys` 手工补别名；工期是保守下界（非日历级
多设备排程）；未知验证类型必须人工核验（`manual_validations`），不会默认判过；方案的假设/对照/
判读标准的科学质量仍需作者与专家确认。**没有做过的验证**：未在平台隐藏案例上运行、未做基础
Agent 对照打分（由平台在固定案例 × 3 次重复上产生）；本文件不含任何平台分数；
`examples/example_output/` 是合成示例，不是预置答案。
