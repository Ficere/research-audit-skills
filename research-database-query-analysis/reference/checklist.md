# 交付前质量清单（科研数据库查询与分析）

## A. 实际效果（40）

- [ ] **任务完成度 15**：先读数据字典/字段语义；对每个 `questions` 给出答案（`answers.json`）；
      完成要求的处理/分析（清洗、描述统计、分组、相关/回归/ANOVA/卡方）；交付结果、规则、
      代码与质量检查。
- [ ] **结果正确性 15**：查询可直接在快照执行、结果与独立复算一致；连接键/聚合粒度正确；
      没有漏写连接条件导致的膨胀（fan-out 警告已解释）；字段按字典解释（不张冠李戴）；
      缺失/异常/重复按规则处理并留痕；统计数字由 `summary_stats`/`tests` 与
      `cleaned_data.csv` 重算一致。
- [ ] **结果完整性 5**：覆盖任务要求的表、字段、筛选/分组/时间维度；未覆盖部分写清；
      同时给出缺失值、异常值、重复记录、统计假设、图表选择、代码运行、数据库字段七类
      主题（报告中均有对应小节）。
- [ ] **结果可核验性 5**：查询 SQL+执行日志+结果行数；清洗规则+前后行数对账；统计可由
      `cleaned_data.csv` 复算；图表有文件+选择理由；答案带可解析证据；快照哈希/代码哈希。

## B. 使用增益（25）

- [ ] **质量增益 15**：快照+字典接地（字段/连接/口径）、只读与写拒绝、错误定位与修复建议、
      fan-out 检测、清洗留痕、统计假设检查，减少“张冠李戴/行数膨胀/拍脑袋数字”。
- [ ] **效率增益 5**：`inspect_db` 自动画像与连接候选、`plan_analysis` 自动选表/目标/图表、
      `clean_and_stats` 一次算完描述/分组/相关/检验/图，模型只补问题 SQL 与答案。
- [ ] **增益可验证性 5**：`selfcheck.py` 端到端 + 负例；门禁重算；示例可复跑。

## C. 创新增益（15）

- [ ] **新增能力 5**：数据字典接地（字典+文档表格解析）、连接候选与基数/覆盖率提示、
      SQL 错误邻近建议、fan-out 警告、字段字典自动生成、统计假设清单。
- [ ] **方法改进 5**：行数对账与统计重算门禁；清洗规则引擎（去重/缺失/截断/类型转换全部
      留痕）；线性/二次无依赖响应模型与 p 值（不完全 beta/gamma）；按数据形状的图表选择。
- [ ] **创新证据 5**：规则写入 reference 与报告；与“只写 SQL/手填表”的边界清楚。

## D. 可靠体验（10）

- [ ] **调用与易用性 3**：SKILL.md 触发词、运行契约、Step 0–7 可复制命令、输入输出说明。
- [ ] **运行稳定性 4**：仅标准库；确定性输出；空结果/空表/失败查询/写拒绝/无问题/无字典
      都不崩；重复运行结果一致。
- [ ] **异常处理 3**：空结果、连接失败、权限不足、字段歧义、重复记录、类型不一致、
      fan-out、无可行答案都有处置与记录。

## E. 生态贡献（10）

- [ ] **文档完整性 3**：SKILL + reference（流程、质量/统计、输出契约、防作弊、本清单）+
      templates + examples + GITHUB_URL。
- [ ] **资源可复用性 4**：脚本无案例硬编码；字段名/表名无关；`analysis_plan.json` 可适配；
      契约自动映射；他人可换数据库复用。
- [ ] **分享推广价值 3**：公开 GitHub；合成示例标注。

## F. 提交合法性

- [ ] `SKILL.md` 合法 YAML frontmatter（`name`、`description`）。
- [ ] 仅文本文件（无 PNG/PDF/DOCX/PPTX/ZIP 等）；≤50 文件、单文件 ≤500KB、总计 ≤2MB；
      无符号链接。
- [ ] 根目录 `SUBMISSION.md`（好任务/好作品/好效果）与 `GITHUB_URL.txt`。
- [ ] 无凭证/API Key；不声称平台分数或未做对照。

## G. 自检命令

```bash
python3 outputs/scripts/selfcheck.py --work /tmp/db-selfcheck   # 合成自检（86 项）
# 真实运行：
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/inspect_db.py" --work "$W"
python3 "$SKILL/scripts/plan_analysis.py" --work "$W"
# 读 schema.md / field_dictionary.md / questions → 写 work/queries.json、work/analysis_plan.json
python3 "$SKILL/scripts/run_queries.py" --work "$W"
python3 "$SKILL/scripts/clean_and_stats.py" --work "$W"
# 读 stats_results.json / query_results.json → 写 work/answers.json、work/query_notes.json
python3 "$SKILL/scripts/validate_outputs.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --work "$W" --output "$O"
```
