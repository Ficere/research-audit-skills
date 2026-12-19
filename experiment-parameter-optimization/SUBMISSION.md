# SUBMISSION — 实验参数优化建议：提出方案，也说明依据和风险

## 好任务

**真实问题**：科研人员设计实验时要在相互牵制的量之间取舍——提高温度可能提升产率，但受
材料耐温、设备量程和安全阈值限制；加密采样或增加催化剂用量能改善响应，却让成本、机时和
样本量上升；某个参数单看最优，和预算、排期、设备预约、审批周期放在一起就不可执行。现有
AI Agent 的典型失败是：给泛泛经验清单（参数名/单位/量程对不上设备材料）、只盯一个响应
指标（忽略成本/时间/通量）、推荐值越界不提示、搜索策略没有初始点与停止判据、过程不可
复核（换个人复跑不出同一套建议）。

**为什么值得做**：参数建议要能进入真实实验流程，必须同时满足三点：参数落在**真实可行域**
（协议域 ∩ 设备量程 ∩ 材料耐温 ∩ 安全阈值）内；每条权衡有**响应指标口径 + 成本/时间口径**
支撑；整条链路（参数 → 成本/工期/样本 → 必需验证 → 排序 → 搜索 → 风险）可被他人按记录
复跑并核对。本 Skill 把“域交集 → 确定性重算 → 必需验证 → 排序/推荐 → 预算感知搜索设计 →
风险/确认/证据 → 门禁 → 结构化交付”固化为可重复流程，由脚本强制算术一致、约束满足与
缺失诚实，模型负责核对输入、补足语境与解释。

**边界**：不做实验执行、统计分析、论文写作；伦理/安全只指出所需审批与材料，不作最终
合规裁定；不声称真实实验室/供应商报价/安全审批或实测响应；不编造未写明的参数范围、价格、
检测方法或响应值。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发词、运行契约、12 条不可
违反规则、Step 0–7 可复制命令、异常处理表、自检命令），加载后可逐步照做。

**文件分工**（文本文件 ≤50、单文件 ≤500KB、总计 <1MB，仅 Python 3 标准库）：

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 任务、规则、流程、异常、自检 |
| `scripts/probe_env.py` | 环境探测（Python、PDF/OCR 工具、模块） |
| `scripts/discover_input.py` | case_id、task.md、材料清单、`output_contract` 字段→文件名/类型映射 |
| `scripts/extract_docs.py` | PDF/DOCX/TXT/MD/CSV/JSON → `[bNNNN]` 块 + `case_tables.txt` + `case.pretty.json` + `facts.json` |
| `scripts/seed_analysis.py` | 常见字段名 → `analysis.draft.json` 事实模型（方案/参数域/限值/资源/价格/预约/验证/指标/模型/历史/搜索预算，全部带 source_ref；按名称 join 价格；不编造） |
| `scripts/calc_param.py` | 确定性引擎：成本 Σ(qty×price)、步骤 DAG 关键路径、max(货期,审批)+设备等待、样本 available×yield、域交集/步长/冲突、资源四态、必需验证 12+ 类、线性/二次/按指标响应模型与历史 kNN（k≤3 反距离+跨度）、verdict、排序、推荐、修复建议、预算感知搜索设计（网格/Halton 池、初始点=incumbent+最佳预测+中心+maximin、轮次利用+探索/坐标搜索、停止判据、回退） |
| `scripts/validate_review.py` | 硬门禁（25+ 类）：推荐/排序/成本/工期/预测/边界与重算一致、关键参数在域内、指标全覆盖且方法/测量齐全、搜索点在域内且点数/成本/时间自洽、blockers 不丢、异常 6 场景、风险 trigger/mitigation/fallback、高严重度风险保留、确认项、findings 证据可解析、缺失信息携带、source_ref 可解析、无可行/冲突/预算不足分支合法 |
| `scripts/assemble_outputs.py` | 生成 13 个标准文件 + `output_contract` 映射 + `result.json`（case_id、外层字段、契约字段→文件名） |
| `scripts/selfcheck.py` | 合成案例端到端自检（96 项，含 15 个门禁负例与 4 个分支/单元测试） |
| `scripts/auditlib.py` | 文本规范化、读写 |
| `reference/*.md` | `analysis_schema`（事实模型与口径）、`search_and_ranking`（公式/排序/搜索/停止/回退）、`output_schema`、`guardrails`、`quality_checklist` |
| `templates/*.json` | analysis / param_review 模板 |
| `examples/` | 合成案例输入、draft、示例输出（标注为示例，非正式案例） |

**关键设计（对应 16 项公开评分点）**：
- **实际效果·正确性**：所有参数检查用**域交集**（协议+设备+材料+安全+表达式；`inferred_device_limits`
  从资源 `max_*`/`min_*` 后缀推断并标为待核对）；成本=Σ(qty×price)、工期=关键路径+
  max(货期,审批)+预约等待、样本=available×yield_factor，全部由脚本重算并写入 `calculations.json`；
  推荐/排序/报告数字与计算不一致会被门禁拒绝。
- **实际效果·完整性**：3 个版本全判定 + 排序；报告固定 12 节：结论、候选对比、关键参数与可行域、
  响应指标与预测、搜索策略、成本-时间权衡、实验设计（假设/变量/对照/步骤/判读/资源）、风险与
  异常、确认项、findings、缺失/假设/限制、证据与复现。
- **实际效果·可核验**：`source_ref`（`case.json#路径`/`材料#bNNNN`）可解析；`findings` 带
  `calculation.key/value` 时交叉核对；`evidence.json` 汇总；`checklist.json` 自检清单。
- **使用增益/创新**：域交集与冲突检测、响应目标/预测/成本/工期的联合排序、预算感知的搜索点数
  （超预算/超时自动缩点并记录）、修复建议（把不可行方案改到最近可行值/降本/缩工期/补样本）、
  响应模型（线性/二次/按指标）与历史 kNN（k≤3 反距离，近邻跨度作不确定度）、无模型时的坐标
  搜索、停止判据含“连续 2 轮无改善”与故障停止。
- **可靠体验**：仅标准库；确定性排序/搜索（重复运行同结果）；异常分支合法（域冲突 → 推荐 null、
  搜索 blocked；无可行 → 修复建议；预算不足 → 搜索 unfunded；缺价 → 条件不编造）；
  `exception_handling` 覆盖 6 类场景。
- **生态贡献**：无案例硬编码；`seed_analysis` 适配多种字段名；`analysis.json` 可手工修正；
  `output_contract` 自动映射；公开 GitHub 仓库目录；合成示例可复跑。

**调用方式（合成示例，非正式案例）**：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/seed_analysis.py" --work "$W"
# 读 case_tables.txt / materials.txt → 核对/补齐 → work/analysis.json
python3 "$SKILL/scripts/calc_param.py" --work "$W"
# 读 param_review.draft.json → 修订 → work/param_review.json
python3 "$SKILL/scripts/validate_review.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --work "$W" --output "$O"
```

**复用到新案例**：换 `/input` 的 case.json 与材料，重跑同一串命令；字段名不同就按
`reference/analysis_schema.md` 映射进 `analysis.json`；输入 schema 变化不影响脚本（
`plans`/`contracts` 是稳定接口）。换实验类型（湿实验、材料合成、分析化学、生物实验）无需改
代码，只需核对域/限值/价格/资源/验证/响应指标来自新输入。

## 好效果

**已做的本地验证**（合成案例 `SELF-OPT-01`，自造，**非隐藏/正式案例**）：

```bash
python3 scripts/selfcheck.py --work /tmp/opt-selfcheck
# RESULT: PASS (96/96 checks)
```

- **端到端**：合成催化偶联案例（3 个候选版本、协议域 20–35 °C + 材料耐温 ≤30 °C、催化剂步长
  0.5、时间允许值 4 个、价格/货期/预约等待、预算 6,000 CNY、期限 30 天、样本 30/24、6 条
  必需验证、线性响应模型、3 条历史数据、搜索预算 6 点、output_contract 8 个字段）。
- **计算结果**：P1 成本 3,150 / 37 °C 越界 → infeasible（预测 106.4% 仅参考）；P2 成本 2,825 /
  工期 16 天（5+4 步 + 4 货期 + 3 预约）/ 预测 83.6% ≥ 80 → **feasible，推荐 rank 1**；
  P3 成本 6,200 > 6,000 / 预测 86.0% → infeasible（超预算）；可行域 temperature_C 交集
  [20,30]；catalyst 4 个网格值；推荐 P2；排序 P2 > P3 > P1。
- **搜索**：`model_assisted_sequential`；6 点上限 → 计划 5 点（3 初始 + 2 轮×1），总成本 2,500
  ≤ 6,000；初始点 = incumbent(P2) → 最佳预测点 → maximin 多样点；预算/时间自动缩点逻辑覆盖；
  停止判据含目标、点数、预算、时间、轮数、无改善、故障与回退。
- **门禁**：draft 直接校验 PASS；15 个负例全部被拒（推荐与重算矛盾、推荐值越界、边界不一致、
  预测不一致、指标缺失、搜索点越界、搜索成本不一致、blocker 被丢、rank 非 1..n、permission
  场景缺失、风险缺 fallback、source_ref 不可解析、missing_info 丢失、finding 未处理计算问题、
  排序成本不一致）。
- **分支**：域冲突（材料限值 15 < 协议下限 20）→ 推荐 null、搜索 blocked、draft 仍通过门禁；
  预算不足（100 CNY < 单点 500）→ 推荐 null、搜索 unfunded、draft 通过门禁；无响应模型 →
  历史 kNN 预测（k≤3 反距离，不确定度=近邻跨度）；缺单价 → 成本 None + `cost_unverified`，
  不编造；跨条目域冲突检测。
- **文本约束**：`outputs/` 约 40 个文本文件、<1MB，无 PNG/PDF/DOCX；无符号链接。

**未做/限制（如实说明）**：
- 未在平台固定 3 案例上运行（隐藏材料不可见；自述不替代平台 A/B 结果），**没有**平台分数或
  A/B 增益数字可报告。
- `seed_analysis.py` 是启发式映射：字段名差异大/嵌套深时可能漏项，需按材料手工补进
  `analysis.json`；`inferred_device_limits` 是按后缀推断，需人工核对（确认项会列出来）。
- 响应预测只支持：输入给定值、显式线性/二次/按指标模型、历史最近邻（k≤3）；更复杂的代理
  模型需在 `analysis.json` 中以等价线性/二次形式表达，或改为不预测（如实写 unavailable）。
- 教材/供应商的“经验取值范围”不会被自动采纳：只认输入中的域与限值；输入没有的参数范围
  会标 `parameter_domain_missing`，不猜。
- 报告解释由模型完成：脚本保证算术、约束与一致性，不能替代领域专家对响应机理/安全性作
  最终判断（confirmations 列出需专家确认的事项）。
