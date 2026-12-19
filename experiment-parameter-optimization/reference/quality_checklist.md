# 交付前质量清单（对照 16 项公开评分点）

## A. 实际效果（40）

- [ ] **任务完成度 15**：给出可执行参数方案——关键参数、每个参数的建议值、可行区间/允许值、
      响应指标口径与测量方法、搜索策略、成本/时间；实验设计部分有假设、变量、对照、步骤、
      资源、判读标准（输入没有的明确标注“待确认”，不编造）。
- [ ] **结果正确性 15**：参数值落在设备量程/材料耐温/安全阈值/协议域的交集内；成本 =
      Σ(qty×unit_price)；工期 = 关键路径 + max(材料货期, 审批周期) + 设备等待；样本
      available×yield_factor 对 required；响应指标方向/target 与输入一致；预测值来自
      输入/模型/历史数据；单位口径自洽。所有数字可由 `calculations.json` 复核。
- [ ] **结果完整性 5**：3 个候选版本都被判定和排序；同时覆盖关键参数、响应指标、搜索策略、
      实验成本四项；假设与变量、对照组、设备材料、时间成本、参数范围、风险与异常都在报告里。
- [ ] **结果可核验性 5**：每个判断/数字有来源（`source_ref` 可解析）；排序规则写明；
      计算中间量可复跑；修复建议具体到参数值/金额/天数/样本数。

## B. 使用增益（25）

- [ ] **质量增益 15**：Skill 固化了约束交集、成本/工期/样本重算、必需验证求值、排序与推荐；
      相比基础 Agent，避免“推荐越界/超预算/漏判不可行/拍脑袋给数”。
- [ ] **效率增益 5**：搜索设计给出预算内点数、初始点选取与轮次规则，减少无效候选点；
      `seed_analysis` + `calc_param` 自动算完大部分结构，模型只做核对与判断。
- [ ] **增益可验证性 5**：`selfcheck.py` 端到端 + 负例；门禁强制推荐与重算一致；示例输出可复跑。

## C. 创新增益（15）

- [ ] **新增能力 5**：域交集与冲突检测（协议+设备+材料+安全）、响应目标/预测的联合排序、
      预算感知的搜索点数设计、修复建议（把不可行方案改到最近可行值）。
- [ ] **方法改进 5**：线性/二次/按指标响应模型 + 历史最近邻（k≤3 反距离，近邻跨度作不确定度）；
      初始点 = incumbent + 最佳预测 + 中心 + maximin；停止判据含无改善轮次；预算/时间自动缩点。
- [ ] **创新证据 5**：计算的规则、公式与假设全部写进 `search_and_ranking.md` 与报告；
      相对“经验清单/单指标贪心”的边界清楚（不牺牲硬约束；不静默放宽）。

## D. 可靠体验（10）

- [ ] **调用与易用性 3**：`SKILL.md` 有触发词、运行契约、Step 0–7 可复制命令、输入输出说明。
- [ ] **运行稳定性 4**：仅标准库；同一输入重复运行得到相同结果（确定性排序/搜索）；异常分支
      （域冲突/无可行/预算不足/缺价）都有合法输出且门禁可通过。
- [ ] **异常处理 3**：`exception_handling` 覆盖 6 类场景；缺失数据不填数；设备故障/指标矛盾/
      权限不足有处置与停止判据。

## E. 生态贡献（10）

- [ ] **文档完整性 3**：SKILL.md + reference（schema、计算口径、输出契约、防编造、清单）+
      templates + examples + GITHUB_URL。
- [ ] **资源可复用性 4**：脚本无案例硬编码；`seed_analysis` 适配常见字段名；`analysis.json`
      可手工修正；输出契约自动映射；他人可换实验类型复用。
- [ ] **分享推广价值 3**：公开 GitHub 仓库目录；示例清晰标注为合成。

## F. 运行契约 / 提交合法性

- [ ] `SKILL.md` 合法 YAML frontmatter（`name`、`description`）。
- [ ] 只提交文本：无 PNG/PDF/DOCX/PPTX/ZIP 等二进制；合成 docx 不生成（本任务不需要）。
- [ ] ≤50 个文本文件、单文件 ≤500KB、总计 ≤2MB、无符号链接。
- [ ] 根目录有 `SUBMISSION.md`（好任务/好作品/好效果）与 `GITHUB_URL.txt`（公开链接）。
- [ ] 未写入凭证/API Key；未声称平台分数或未做的 A/B 对照。

## G. 交付前自检命令

```bash
python3 outputs/scripts/selfcheck.py --work /tmp/opt-selfcheck   # 合成自检（96 项）
# 真实运行：
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/seed_analysis.py" --work "$W"
# 读 case_tables.txt / materials.txt，核对并保存 work/analysis.json
python3 "$SKILL/scripts/calc_param.py" --work "$W"
# 读 param_review.draft.json → 修订为 work/param_review.json
python3 "$SKILL/scripts/validate_review.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --work "$W" --output "$O"
```
