# SUBMISSION — 实验方案设计 Skill（`experimental-design-planning`）

## 好任务：这道题解决什么真实问题，为什么值得做

拿到研究目标后，课题组常要在有限预算、期限、设备、样本、参数域、伦理审批与必需验证之间比较几个
候选实验方案，并说明「为什么选它、依据是什么、风险在哪、还要谁确认」。常见失败是：方案不可执行
（只写步骤不算资源/工期）、参数无依据或越界、候选无法横向比较、预算/样本/功效口算出错、把待批审批
写成已批准。本 Skill 把「实验方案设计」做成可复算的选择过程：把目标转成可检验问题与可证否假设，
写清变量/对照/随机化/盲法，对每个候选方案确定性重算预算、关键路径工期（含采购/设备预约/伦理审批）、
样本量与两组功效、参数域与必需验证，按透明规则判定可行/有条件可行/不可行，推荐一个并给出执行步骤、
判读标准、风险与异常处置、安全边界和确认项——每个数字与结论都能回到输入契约与材料。

## 好作品：方案或 Skill 怎么用，关键流程、输入输出和适用条件

**流程**（详见 `SKILL.md`；纯 Python 3 标准库、无网络）：

1. `probe_env.py` / `discover_input.py`：探测 PDF/DOCX 路线；解析 `case_id`、`output_contract` 映射、材料清单。
2. `extract_docs.py`：把协议/报价/审批/设备清单切成 `[bNNNN]` 块（文件+定位）；把 case.json 展开为
   `case_facts.txt`；生成 `draft_design_input.json`——启发式收集候选方案（含嵌套 `line_items`/`steps`/
   `control_groups`）、资源、价格条目、参数域、必需验证、预算/期限/伦理，并保留 `_source_ref`。
3. Agent 按 `reference/design_input_schema.md` 把草稿规范化为 `design_input.json`（候选、契约、参数域、
   必需验证、design_requirements、assumptions/missing_info），数字逐项从材料抄入并标 `source_ref`。
4. `design_calc.py`：确定性重算——预算（qty×unit_price + overhead，未定价条目单列）；关键路径工期
   + max 采购货期 + max 设备预约等待 + 伦理审批周期；样本需求（条件数×重复×区组 + 独立对照）与可得量；
   两组均值比较的每组所需样本与达到功效（含脱落校正）；参数域逐项；必需验证规则（13 种 kind，
   未知 kind 标 manual）；对照/风险/设备/伦理；输出 `blockers`/`conditions`/`verdict`（feasible/
   conditionally_feasible/infeasible）。
5. Agent 写 `design_review.json`：可检验问题与可证否假设、变量/对照/随机化/盲法、逐方案判定、推荐方案、
   比较矩阵与取舍、步骤、判读标准、风险/安全、确认项、custom_validation、缺失/局限。
6. `validate_design.py`：门禁——判定必须与重算一致（否则要 override_reason+证据）、推荐方案不得是
   infeasible、推荐方案每个条件都要被 confirmations 覆盖、伦理/外部设备/安全确认、≥2 不同角色对照含
   阴性类、≥3 步骤、判读含达到/未达到动作、风险 fallback、high 风险 fallback/升级、自定义验证不得与
   重算矛盾、所有 source_ref 可解析、missing_info/limitations 非空。
7. `assemble_outputs.py`：渲染十一节 `design_report.md` 与 `design_plan.json`、`comparison.json`、
   `calculations.json`、`risks.json`、`confirmations.json`、`evidence.json`、`checklist.json`（七类约束覆盖）、
   `result.json`（含 `case_id` + 全部 `output_contract` 字段）。

**输入输出**：`/input/case.json`、`/input/task.md`、`/input` 协议/清单/报价/审批材料 → `/app/output`；
每个案例从真实输入运行，不预置答案。**适用**：候选实验方案设计/比较/预算工期样本功效核算/参数域与
必需验证/风险与确认项；**不适用**：实际执行实验、伦理/安全最终批准（只列确认项与材料）。

## 好效果：有无对比、效果如何

- **本地端到端自检（可复现）**：`python3 scripts/selfcheck.py --work /tmp/design-selfcheck` →
  `RESULT: PASS (83/83 checks)`。合成案例：虚构小麦盐胁迫 × 内生菌接种温室析因实验（3 个候选方案
  v1/v2/v3、资源/价格/预约/伦理契约、5 个有限域参数、10 条必需验证含 1 条本地自定义规则、效应量/功效
  要求）。重算结果：v1 样本 42<48 且每组 6 重复功效 0.34<0.80 → infeasible；v2 样本 156/200、预算
  23394/60000、工期 46/90（关键路径 24+采购 7+预约 5+伦理 10）、每组 24 重复功效 0.88≥0.80 →
  conditionally_feasible（伦理待批+外协设备预约）；v3 预算 96306>60000、光照 18 超域 [12,16]、伦理
  未启动、样本 120<144、仅 1 个对照 → infeasible。22 个负例分别触发预期拦截（判定矛盾、推荐不可行、
  仅 1 对照、高风险无 fallback、缺零假设/自变量、坏引用、自定义验证矛盾/缺失、缺伦理确认、缺安全、
  判读缺动作、步骤太少、缺判定、条件为空、矩阵缺候选、缺 missing_info、推荐方案无风险、危害无专家确认、
  改价/改参数重算后推荐变不可行）；缺输入时输出 `status=failed` 的诚实包并报
  `E_INPUT_MISSING`/`E_REVIEW_MISSING`/`E_CALC_MISSING`；重算确定性已验证。示例见 `examples/`
  （`case_id=SELF-DESIGN-01`，非正式案例）。
- **相对基础 Agent 的设计增益（待平台对照验证，非自评分）**：把「拍脑袋比较方案」变成硬门禁：
  ① 预算/工期/样本/功效/参数/验证全部可复算，判定与数字不一致会被拒；② 推荐方案不得是重算不可行，
  条件必须落到确认项；③ 阻断 vs 条件分离（超预算/超期/样本不足/越界/验证失败 = 阻断；
  审批待批/外协/未定价 = 条件）；④ 设计要素（可证否假设、变量、对照、随机化/盲法、步骤、判读、风险、
  安全、确认项）逐项门禁；⑤ 证据可回链。命令与 `calculations.json`/`validation.json` 留痕，可逐项复核。
  **未在平台隐藏案例上运行、未提交评测，本文不声称平台分数或已完成的 A/B 对照**；平台对照由组织方用
  固定案例生成，可通过 trace 中每案例的命令与门禁结果复核实际行为。
- **生态**：脚本无案例硬编码；schema/公式/模板/合成示例在 `reference/`、`templates/`、`examples/`；
  `GITHUB_URL.txt` 指向公开仓库目录，未登录可打开；其他团队可复用重算器与门禁评估自己的实验方案。

## 资源与限制

- 文件：`SKILL.md`、`SUBMISSION.md`、`GITHUB_URL.txt`、`scripts/`（7 个 py）、`reference/`（4 个 md）、
  `templates/`（2 个 json）、`examples/`（合成案例+示例输出）；全部文本文件，无二进制、无符号链接；
  ≤50 文件、单文件 ≤500KB、总计 ≤2MB。
- 依赖：Python 3.8+ 标准库；PDF 文本优先 `pdftotext`，缺失时回退 PyMuPDF/pdfplumber/pypdf/PyPDF2/内置流
  （无页码时定位 `stream`）；解析失败的文件如实记入 `materials.json`/`doc_index.json` 与限制。不联网。
- 工期模型为保守近似（关键路径 + max 采购 + max 预约 + 伦理审批，假设并行；`booking_wait_days_sum`
  同时给出供敏感性检查）；功效按两组均值比较（双侧正态近似+脱落校正），其它设计需 `custom_validation`
  或 `limitations` 说明；币种不换算。
