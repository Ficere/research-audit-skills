---
name: experiment-parameter-optimization
description: 把研究目标与设备/材料/安全限值、预算、期限、样本、资源和必需验证转成可执行的实验参数优化建议：从有限参数域求交集得到可行区间，重算每个候选版本的成本/工期/样本与必需验证，按响应目标/预测/成本/工期排序并推荐，给出关键参数建议值、响应指标口径与测量方法、预算感知的搜索策略（初始点、轮次调整、停止判据、回退）、成本-时间权衡、风险与异常处理、待确认项和可复核证据。适用于「实验参数怎么选/把参数优化到可行域内/温度、时间、催化剂用量取多少/设计下一轮实验/搜索策略怎么定/预算内能达到目标吗/三个候选版本哪个好/约束冲突怎么办」等请求；输出 parameter_plan.json、feasible_domain.json、response_metrics.json、search_strategy.json、cost_analysis.json、candidate_ranking.json、risks.json、findings.json 与符合 output_contract 的 result.json。
---

# 实验参数优化建议：提出方案，也说明依据和风险

**一句话**：给出一份**能拿去开机**的参数方案——哪些是关键参数、建议取什么值、允许在什么
区间内浮动、响应指标怎么测、按什么策略搜索、要花多少时间和成本、风险与异常怎么处置；
每个数字来自输入并可重算，缺失的写“待确认”，绝不编。

## 何时使用

触发（中/英）：
- 「实验参数怎么选」「温度/时间/催化剂用量/浓度/转速取多少」「把参数优化到可行域内」
- 「预算/期限/设备/材料限制下，三个候选参数版本哪个好」「推荐一个参数组合并说明依据」
- 「下一轮实验怎么设计、初始点怎么选、什么时候停止」「搜索策略」「响应指标与测量方法」
- 「约束冲突/无可行解/成本超了怎么办」「给出成本-时间权衡」
- "constrained experimental parameter optimisation", "parameter search plan", "which candidate parameter set is feasible"

输入（运行时）：
- `/input/case.json`：`case_id`、目标、`candidate_plans`（3 个版本）、`parameter_domains`
  （有限域）+ 设备/材料/安全限值、`resource_contracts`、`price_contracts`/`booking_contracts`、
  `budget`、`deadline`、`samples`、`ethics`、`required_validation`、`response_metrics`/
  `response_model`/`historical_data`、`search_budget`、`output_contract`；
- `/input/task.md` 与 `/input` 下的协议/设备清单/采购记录/SOP/历史数据等材料；
- 若 `output_contract` 指定了文件名，最终按其映射输出。

**不适用**：代做实验执行、统计分析、论文写作；伦理/安全的最终合规裁定（只指出所需审批与
材料并列为确认项）；没有输入依据的领域参数经验值扩展。

## 不可违反的规则

1. **只认输入数字**：价格、货期、预约等待、预算、日期、样本、参数上下限/步长/允许值、响应值/
   目标、模型系数、历史数据、审批周期全部来自输入；没有 → `missing_info`/确认项/`unknown`，
   不填默认 0、不编造。
2. **没写 ≠ 满足**：设备状态、审批状态、参数域、样本可得量、响应目标未写 → 条件/未验证，
   不是通过。输出必须写清缺失与影响。
3. **约束优先**：任何方案先过硬约束（参数域交集、预算、期限、样本、设备、必需验证、安全/伦理），
   再按响应/成本/工期排序；**绝不推荐 infeasible 方案**；`conditionally_feasible` 要写清条件。
4. **域交集与冲突**：同一参数可有多条约束（协议+设备+材料+安全+表达式），求交集；
   交集为空 → `domain_conflict`，不推荐、不搜索，报告冲突参数与来源，请 PI 批准具体放宽；
   不得静默删除安全/材料/设备限值。
5. **重算优先**：成本、工期、样本、参数域、必需验证、响应预测由 `calc_param.py` 重算；
   审查/报告中的数字必须与 `calculations.json` 一致（不一致会被门禁拒绝）。
6. **版本全覆盖**：3 个（或输入给的）候选版本逐版本判定 + 排序；推荐只能是重算的
   feasible/conditionally_feasible 且 rank 1。
7. **搜索可执行**：搜索点必须在可行域内；计划点数 ≤ `max_points`；总成本 = 点数 × 单点成本
   ≤ 预算；超预算/超时就缩减点数并记录；初始点给依据，后续轮次必须依赖观测（利用+探索/坐标
   搜索），停止判据至少 2 条（目标、点数、预算、时间、轮数、无改善、故障），并给回退。
8. **响应指标必须可测**：每个指标写单位、方向、目标、测量方法、可接受波动、预测方式与
   不确定度；输入没给测量方法 → 写 “not specified in input (confirm …)” 并列确认项，不编造
   仪器/检测方法/目标。
9. **风险与异常可执行**：每个风险有 trigger/mitigation/fallback/escalation；异常处理必须覆盖
   无可行解、约束冲突、数据缺失、设备报错、指标互相矛盾、权限不足（以及搜索无点/预算不足）；
   高严重度风险无 mitigation+fallback → 阻断。
10. **证据可回查**：每个 finding 有 `evidence[].source_ref`（`case.json#路径` 或 `材料#bNNNN`），
    可解析；关键数字（成本/工期/预算/预测/点数）与计算一致。
11. **诚实**：规划场景，不声称真实实验室/供应商报价/安全审批/实测响应；无预测时如实写
    `unavailable`，排名只用可行性/成本/工期并在 limitations 说明。
12. **只交文本**：输出目录不含 PNG/PDF/DOCX 等二进制；不写凭证/API Key；不预置正式答案。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下材料（txt/md/pdf/docx/csv/json…） |
| 工作目录 | `/app/work`；输出 `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次响应 16384 tokens；先出可交付结果再迭代 |
| 资源限制 | ≤50 文本文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；**仅 Python 3 标准库** |
| 输出 | `result.json`（外层 `case_id`/`result`/`evidence`/`status`/`uncertainties` + 主结果 + 契约字段映射）、`parameter_plan.json`、`feasible_domain.json`、`response_metrics.json`、`search_strategy.json`、`cost_analysis.json`、`candidate_ranking.json`、`risks.json`、`findings.json`、`evidence.json`、`calculations.json`、`validation_results.json`、`checklist.json`、`report.md`；并按 `output_contract` 补写映射文件 |

## 工作流（Step 0–7）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/seed_analysis.py" --work "$W"
```

**Step 0 — 环境与输入**：跑 `probe_env.py`、`discover_input.py`；读 `work/input_manifest.json`：
`case_id`、`output_contract`（字段→文件名/类型）、`material_files`、task_notes。

**Step 1 — 抽取材料**：跑 `extract_docs.py`，读：
- `work/case_tables.txt`：`case.json` 里所有对象数组（candidate_plans、domains、resources、
  required_validation、response_metrics…）逐行展开；
- `work/materials.txt`：所有材料文本（`[bNNNN]` 块）；
- `work/case.pretty.json`、`work/facts.json`（JSON 叶子/表索引）。
原论文/协议/设备手册是事实依据：不要依赖字段名猜内容，读实际文件。

**Step 2 — 建事实模型**：跑 `seed_analysis.py` 得 `work/analysis.draft.json`；对照
`case_tables.txt`/`materials.txt` **逐项核对**（方案参数、每个参数的域与来源、设备/材料/安全
限值、价格与货期、预约等待、预算、期限、样本、伦理、必需验证、响应指标/目标/测量方法、
响应模型或历史数据、搜索预算、单点成本）。按 `reference/analysis_schema.md` 补齐/修正，保存
为 `work/analysis.json`。缺的写 `missing_info`，不填假设数。若直接沿用 draft，需在 limitations
写明“使用了自动种子草稿，未逐项手改”。

**Step 3 — 确定性重算**：跑 `calc_param.py --work "$W"`。产出
`calculations.json`（每方案成本/工期/样本/参数检查/资源/伦理/必需验证/预测/阻断/条件/verdict、
排序、推荐、修复建议、搜索设计）与 `param_review.draft.json`（完整待修订稿）。
核对打印的 plans/ranking/domain/search/missing_info 与输入是否一致；异常回原文核对。

**Step 4 — 修订审查稿**：读 `param_review.draft.json` 与 `reference/search_and_ranking.md`，
按实际材料修订并另存 `work/param_review.json`：
- `why_recommended`：写清排序逻辑与数值（推荐谁、为什么，其他版本为何不可行/条件）；
- `key_parameters`：补齐 `basis`/`tradeoff`/`sensitivity`（有响应模型系数写系数，有历史数据
  写变化范围，都没有写 unknown），确认推荐值在可行区间内；
- `response_metrics`：确认测量方法/可接受波动/预测方式/不确定度；无法预测写 unavailable；
- `search_strategy`：确认方法、初始点依据、轮次规则、停止判据、预算、回退与材料一致；
- `design`：假设、变量（独立/因变量/控制）、对照、步骤、判读标准、资源；
- `risks`/`exception_handling`/`confirmations`/`findings`/`missing_info`/`limitations`：
  按输入与计算补齐；每个阻断/条件都要在 findings 或 missing_info 中被处理；
- 不修改与计算矛盾的数字（如成本/工期/预测/点数）；需要改就改 `analysis.json` 后重跑 Step 3。

**Step 5 — 校验门禁**：`python3 "$SKILL/scripts/validate_review.py" --work "$W"`。必须 PASS：
覆盖/排序/推荐一致、关键参数在域内且边界一致、指标全覆盖且预测/目标一致、搜索点在域内且
点数/成本/时间自洽、blockers 未丢、异常 6 场景齐全、风险有 fallback、确认项非空、findings
证据可解析、缺失信息已携带、无不可解析 source_ref。按报错修改后重跑。

**Step 6 — 组装交付**：`python3 "$SKILL/scripts/assemble_outputs.py" --work "$W" --output "$O"`；
生成标准文件 + `output_contract` 映射 + `result.json`（含 `case_id`、外层字段、逐字段文件名）。

**Step 7 — 交付前自检**：对照 `reference/quality_checklist.md`；确认 `result.json` 含
`case_id` 与契约字段；确认推荐方案是 feasible/conditionally_feasible 且只此一个；确认无
编造数字/方法；确认 `/app/output` 只有文本；时间紧先保留可交付结果（`--allow-invalid`
只用于诚实标注 `partial`，不是绕过门禁的手段）。

## 异常处理

| 情形 | 处置 |
|---|---|
| `case.json` 字段名未知 | 用 `extract_docs.py` 的 `case_tables.txt` 人工映射到 `analysis.json`；不假设 schema |
| 材料是 PDF/扫描件 | `extract_docs.py` 多级回退（pdftotext/PyMuPDF/.../内置）；失败写 `uncertainties`，状态 `partial`/`failed`，不编造 |
| 缺价/缺货期/缺时长/缺样本 | 条件（unverified），写 missing_info + 确认项；不用平均值补 |
| 参数无域/域不完整 | 条件 `parameter_domain_missing`/`unbounded`；提示确认；不假定额外边界 |
| 域交集为空（约束冲突） | `domain_conflict`：推荐 null、搜索 blocked、报告冲突参数与来源，请 PI 放宽 |
| 预算连 1 点都不够 | 搜索 `unfunded`（不出点）；推荐若无可行方案则 null；给预算/成本建议 |
| 全部方案不可行 | 推荐 null，`recommendation_status=no_feasible_plan`；逐方案修复建议（就近改参数/降本/缩工期/补样本/换设备） |
| 无响应模型/历史数据 | 预测 `unavailable`；排名只用可行性/成本/工期；在 limitations 写明 |
| 设备报错/指标矛盾/权限不足 | 写进 `exception_handling` 与 `risks`，给出处置与停止判据 |
| 文档超长 | 脚本线性处理；只读取材料中与参数/约束/资源/验证相关的部分，但方案与契约必须逐条核对 |
| 输出目录出现二进制 | 删除；本任务不需要任何二进制 |

## 自检

```bash
python3 /skills/weekly-skill/scripts/selfcheck.py --work /tmp/opt-selfcheck
```
合成案例 `SELF-OPT-01`（**非隐藏/正式案例**）端到端覆盖：3 方案、域交集（协议 [20,35] ∩
材料 ≤30）、步长网格、允许值、价格/货期/预约等待、预算/期限/样本、6 条必需验证、线性响应模型、
历史数据、搜索预算与 output_contract。预期 **96/96 checks PASS**：P1 越界/不可行、P2 可行
（成本 2825、工期 16、预测 83.6%）、P3 超预算/不可行、推荐 P2、搜索 5 点/2500 CNY 在 6 点
与 6000 预算内、15 个门禁负例被拒、域冲突分支（推荐 null/搜索 blocked）、预算不足分支
（搜索 unfunded）、无模型时历史 kNN 预测、缺单价不编造成本。

## 核心参考

- `reference/analysis_schema.md` — `analysis.json` 事实模型、字段映射、缺失口径（先读）
- `reference/search_and_ranking.md` — 成本/工期/样本/域交集公式、verdict、排序、搜索设计、停止/回退
- `reference/output_schema.md` — `param_review.json` 模板、标准输出、契约映射、状态
- `reference/guardrails.md` — 防编造、约束优先、诚实边界
- `reference/quality_checklist.md` — 对照 16 项评分点与交付前检查
- `templates/` — analysis / param_review 模板
- `examples/` — 合成案例输入、draft、示例输出（**示例，非正式案例答案**）
