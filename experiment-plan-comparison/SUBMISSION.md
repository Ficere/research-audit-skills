# SUBMISSION — 实验方案比较与选择：提出方案，也说明依据和风险

## 好任务

**真实问题**：同一个实验目标常有 3–5 条可行路线，各自在灵敏度/精度、机时、耗材与人力成本、
设备档期、参数窗口、风险与证据强度上互有优劣。典型失败不是「不会写方案」，而是**不会比较**：
每个方案各用一套结构无法横向对照；把文献通用流程整段搬来，不核对本实验室能否做、预算够不够；
时间只算实验执行，漏掉样品准备、货期、设备排期、伦理审批与返工；成本只写耗材单价，漏机时与
人力；风险写「存在一定风险」没有触发条件、后果与缓解；参数范围没有来源；结论强度靠语气；
方案一换就说不清为什么改选。

**为什么值得做**：比较与选择是实验方案进入评审/开工前的高频且可检查的一步。把
「统一九字段口径 → 确定性核预算/工期/设备/伦理/参数域/必需验证 → 硬约束闸门 vs 加权评分 →
支配/平手/敏感性 → 逐字证据与人工确认」固化为可复跑 Skill，能让选择可辩护、可复核，并在
权重/预算/排期变化时明确「什么会换选」。平台用固定 3 案例、基础 Agent vs 加载 Skill 对照
（3 次重复）评效果与增益。

**边界**：不做实验方案的原始设计创新、不做数据分析/统计建模/论文写作、不联网查报价、
不替代 PI/伦理/采购的正式批准；伦理与安全只指出所需审批与确认项。规划契约是组织方
prospective 输入，不代表真实实验室档期、供应商报价或已获批件。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；不可违反规则、运行契约、
Step 0–7 流程、异常表、限制），读完可独立照做。

**文件分工**（22 个文本文件，约 120 KB，无二进制/符号链接）：

| 路径 | 作用 |
|---|---|
| `SKILL.md` | 主流程、硬规则、选择/敏感性/确认规则与异常处理 |
| `scripts/clib.py` | JSON/路径/逐字引文/文本归一化工具 |
| `scripts/discover_input.py` | 识别候选方案列表（含版本）、契约形状、材料与输出契约 |
| `scripts/extract_docs.py` | PDF（多级回退）/DOCX/文本 → `[bNNNN]` 块；`case.tables.txt`/`case.leaves.txt` |
| `scripts/calc_compare.py` | 确定性比较引擎：成本、关键路径工期、设备/伦理、参数域、必需验证、风险、判定、加权评分、排名、帕累托支配、平手、7 个权重情景的敏感性、选择与绑定约束 |
| `scripts/validate_review.py` | review 门禁：九字段矩阵、推荐一致性、引用数字=重算、逐字引文与来源解析、高风险四要素、确认项、平手/敏感性说明 |
| `scripts/assemble_outputs.py` | 生成矩阵/报告/选择/计划/风险/确认/证据/`result.json` 与契约字段映射 |
| `scripts/selfcheck.py` | 合成案例端到端 + 12 个负例/边界检查 |
| `reference/analysis_schema.md` | `analysis.json` 字段、全部公式、从任意输入映射的步骤 |
| `reference/review_schema.md` | `review.json` 字段与九字段定义、数字与引文要求 |
| `reference/selection_rules.md` | 阻断 vs 条件、评分、支配、平手、敏感性、全不可行、风险闸门 |
| `reference/output_contract.md` | 10 个交付物与 `result.json`/`calculations.json` 字段 |
| `reference/quality_checklist.md` | 质量清单与失败模式对照 |
| `templates/*.json` | analysis / review / run_notes 模板 |
| `examples/` | 合成案例（3 方案）与真实运行得到的示例输出（**示例，非正式答案**） |

**关键设计（逐条对照评分点）**：

- **同一张可比矩阵**：九个字段（目标、假设、变量、对照、步骤与判读、参数、资源/时间/成本、
  风险与异常、证据）每方案每项必填；`comparison_matrix.json` 同时给出每方案重算列
  （总成本、预算、总工期、期限、风险分、得分、排名、判定、阻断、条件），完整度必须 27/27。
- **真实算术、数字可复核**：成本 Σ(qty×unit_price)；工期 = 关键路径 + 物料最长货期 + 必需设备
  等待 + 待批伦理周期；参数对照有限域；必需验证逐条求值；全部由 `calc_compare.py` 重算。
  `validate_review.py` 要求推荐方案的 `cost.total`/`timeline.total_days`/`score` 被引用且与
  重算一致（容差 1e-6），不一致直接拒收。
- **硬约束 vs 分数分开**：超预算/超期/参数越界/设备缺失/验证失败/高影响风险无缓解兜底/伦理
  被拒 = 阻断，不可推荐；待批伦理/外协采购/预约等待/状态不明/指标缺失 = 条件。低风险分或
  高评分不能抵消阻断。全部不可行时推荐 `none` + 绑定约束 + 最小修复。
- **选择可辩护 + 明确舍弃理由**：从非阻断方案按 `score→成本→工期→风险→plan_id` 排序；
  `why_not_others` 覆盖每个未选方案（阻断项须被提到）；被支配方案给 `dominated_by`；
  近平手（分差 <0.02）必须写 `tie_breaker_used`。
- **敏感性（推荐依赖哪些前提）**：引擎跑 7 个权重情景（等权 + 每指标 ×2/×0.5），报告哪些
  情景会换选给谁、每个指标的最优方案、方案间 tradeoffs；`sensitivity_statement` 必填；
  合成自检中 M1 权重加倍会让 P1 反超 P2（0.536 vs 0.500），评审能直接看到前提依赖。
- **逐字证据与来源**：每方案至少一条引文（`case.json#路径` 或 `材料#bNNNN`），逐字校验；
  指标/契约/验证规则标 `source_ref`；`evidence.json` 汇总。
- **风险与确认项可执行**：高影响风险必须 trigger/mitigation/fallback/escalation 四要素；
  `confirmations.json` 列伦理/设备/采购/专家确认项并自动列出待批/外协/等待项；未知与局限非空，
  声明非真实档期/报价/批文。
- **异常与诚实**：缺权重 → 等权 + 声明 + 敏感性；指标缺 → `score_partial` 条件；不支持
  验证类型 → `not_evaluated` 条件并要求手工求值；设备/伦理未写 → 条件不默认通过；PDF 解析
  多级回退并在 `probe.json` 报错；`status` 由脚本按实情填。
- **可复用**：无案例硬编码；输入 schema 不固定时按 `analysis_schema.md` 映射并标来源；
  `output_contract` 字段自动映射/复制；脚本仅 Python 3 标准库。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
# 读 case.tables.txt / materials.txt / task.md → 写 work/analysis.json
python3 "$SKILL/scripts/calc_compare.py" --work "$W"
# 读 calculations.json → 写 work/review.json
python3 "$SKILL/scripts/validate_review.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

`examples/synthetic_case/`（`case_id=SELF-CMP-01`，3 个方案）与 `examples/example_output/`
演示完整输入输出（**仅为示例**）；复现：`python3 scripts/selfcheck.py --work /tmp/compare-selfcheck`。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 scripts/selfcheck.py --work work` → **`RESULT: PASS (32/32 checks)`**：
   - 输入识别：1 个方案列表、3 个版本（P1/P2/P3）；预算/期限/资源/参数域/必需验证契约全部识别；
   - 材料抽取：`preliminary_data.md` 的 3 条预实验记录被锚定为 `b0002`–`b0004`；
   - 重算：P1 成本 10400（2×5000+5×80，货期 14 d）、工期 20 d、风险分 6、分数 0.50、排名 2、
     `conditionally_feasible`（高风险 R1 有缓解无兜底 → 条件）；P2 成本 6600（4×1200+2×300+2×600，
     货期 3 d）、工期 23 d = 4 d 关键路径 + 3 d 货期 + 4 d 外协等待 + 12 d 伦理周期、风险分 7、
     分数 0.65、排名 1、`conditionally_feasible`（外协设备 + IRB 待批）；P3 成本 10400、
     工期 32 d > 30 d、参数 `incubation_temp_C=60` 越出 [20,40] → `infeasible`（2 个阻断）；
   - 选择：P2（ranking P2>P1，P3 不参与排名）；7 个敏感性情景中 `weight_x2:M1` 会把第一名换成 P1
     （0.536 vs 0.500），其余情景保持 P2；
   - 门禁：`validate_review` 通过（9 字段×3 方案=27 格全填、10 条引用数字与重算一致、3 条逐字
     引文可定位、高风险 R2 四要素齐全、3 条确认项）；`assemble` 10 个交付物非空，
     `comparison_report.md` 含 6600/23/0.65 与选择理由、敏感性、风险、确认、证据与局限；
   - **负例 12 项**全部命中预期：缺矩阵字段、错误数字（6000 vs 6600）、伪造引文、推荐与重算矛盾、
     覆盖到不可行方案 P3、缺推荐方案高风险 R2、缺确认项、缺局限、预算重算（P2 10×1200+…=13800
     > 12000 → P2 不可行并改选 P1）、参数越界（P2 45 > 40 → 不可行）、不支持的验证类型记为
     `not_evaluated`（不默认通过）、`output_contract` 字段映射与文件复制。
2. **确定性**：同一 `analysis.json` 重复运行结果一致（除时间戳）；无随机/估算成分。
3. **可回查**：`selection.json`/`comparison_report.md` 中每个数字可回到 `calculations.json`；
   `evidence.json` 的每条 quote 在 `materials.txt` 的 `[bNNNN]` 块或 `case.json` 路径中逐字存在。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例（含真实来源、组织方 prospective 资源/价格/排期契约、3 个版本方案、
  有限参数域与必需验证）上运行，**没有平台分数**；本报告不含任何 benchmark 分数；
- 未做本地基础 Agent vs Skill Agent 对照——该对照由平台在固定案例 × 3 次重复上产生；
- 输入 schema 未知：如果方案/契约嵌在特殊字段（如价格契约用 id 间接引用、设备在独立 CSV、
  PDF 无文本层），需按 `analysis_schema.md` 手工映射到 `analysis.json`；映射错误会传导到重算，
  SKILL 要求回原料核对并标 `source_ref`；
- 工期模型为保守估算（关键路径 + 最长货期 + 最大等待 + 待批伦理周期），未建模逐日日历级资源
  冲突或返工概率；可在 `steps_timing`/`equipment` 里表达或写假设；
- 必需验证只内建 range/allowed/equals/present；其他类型会标 `not_evaluated` 要求手工求值；
- 评价指标/权重/指标值全部来自输入，引擎不重新设计实验、不推断未测性能；不联网、不查真实
  报价/档期、不替代伦理/安全/采购确认。
