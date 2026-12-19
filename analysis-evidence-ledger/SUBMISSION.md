# SUBMISSION — 科研数据分析：给出结果，也保留计算依据

## 好任务

**真实问题**：同一组科研数据，清洗规则（重复/缺失/异常/排除）、统计口径（完整病例 vs 可用病例、Welch vs Student、Pearson vs Spearman）和作图口径一变，结论就可能变。现实中分析脚本散落、清洗步骤没有记录、缺失被当 0、图没有 n 与来源、p 值报告与代码对不上，导致其他人无法复算主要数字，也说不清哪一个输入或步骤仍未核实。本题（`challenge-95620c56`，科研数据分析领域总课题）要求做成 Agent 可调用的 Skill，在 3 个固定案例（公开说明为 UCI Concrete 1030 / Iris 150 / Wine 178 快照 + SQLite 数据库）上完成清洗、统计、查询、画图并交付可复核结果。

**为什么值得做**：数据分析的交付物不是一段结论，而是「原始快照 → 清洗规则 → 结果表/图 → 状态与不确定性」的证据链。本 Skill 把这条链固化为一个确定性流程：先用 `discover.py` 读 `output_contract` 与 `case_id`，用 `profile.py` 把缺失/重复/异常摆到明面，再用声明式 `analysis_plan.json` 驱动 `analyze.py`（每个数字都带来源哈希、行数、参数与日志），最后 `finalize.py` 把契约字段、artifacts、sources、uncertainty、change_records 组装成 `result.json` 并过门禁。

**边界**：不做因果推断、复杂抽样/生存/混合模型、不直接解析 `.xlsx`/PDF 扫描件（可先转 CSV 并记哈希）；不预置任何隐藏案例答案；评分对照由平台在固定案例 × 3 次重复上产生。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、运行契约、Step 0–6 工作流、清洗/统计口径、异常处理、限制）。资源：46 个 UTF-8 文本文件，约 320 KB（`scripts/` 7 个 Python 标准库脚本、`reference/` 3 份规则、`templates/` 2 份模板、`examples/` 合成案例与示例输出）。

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 主流程、触发/不触发、每步命令与规则、异常表、最小示例、限制 |
| `scripts/common.py` | 契约字段展开、case_id、JSON/哈希、分位数/sd、t/F/χ² 尾概率 |
| `scripts/tables.py` | CSV/TSV/JSON/SQLite 发现与载入（缺失 token、编号保留文本、类型推断） |
| `scripts/discover.py` | 输入清单 + sha256 + `output_contract` 字段 + 任务提示（只读） |
| `scripts/profile.py` | 逐表画像：缺失、唯一值、数值汇总、IQR 异常计数/行号、重复行、常数列、SQLite 表 |
| `scripts/analyze.py` | 声明式执行：clean / describe / correlation / compare / regression / sql（只读守卫）/ plot（确定性 SVG）；写 `stats.json`、`analysis_log.json`、`checks.json`、`tables/`、`clean/`、`figures/` |
| `scripts/finalize.py` | 按 `output_contract` 组装 `result.json`（case_id + 全字段 + artifacts/sources/uncertainty/change_records）+ `validation.json` 门禁；诚实状态降级 |
| `scripts/selfcheck.py` | 合成案例端到端自检（62 条断言 + 负例 + 确定性） |
| `reference/analysis_rules.md` | 缺失/类型/清洗语义、检验选择表、回归、SQL 只读、图表、哈希 |
| `reference/output_contract.md` | 契约解析规则、result.json 结构、状态语义、字段映射建议 |
| `reference/quality_checklist.md` | 交付前逐项清单 |
| `templates/*.json` | `analysis_plan` 与 `result_fields` 模板 |
| `examples/synthetic_case/` | 合成输入（38 行 CSV + schema.sql.txt + case.json + task.md + 数据字典） |
| `examples/example_output/` | 该输入的真实运行产物（标注为示例，非正式答案） |

**关键设计（逐条对应评分点）**：
- **任务完成度**：`discover.py` 把 `output_contract` 展开为字段清单；`finalize.py` 缺任一字段即 FAIL（退出 1），保证 `result.json` 含 `case_id` 与全部契约字段；`SKILL.md` 给出字段映射建议。
- **结果正确性**：数字全部由 `analyze.py` 从原始表计算：缺失 token 不参与统计（不是 0）、编号保留文本、IQR 异常只标记、Welch/Student/Mann-Whitney/χ²/ANOVA/Kruskal-Wallis、OLS（系数/SE/t/p/R²/adj R²/残差）、只读 SQL 守卫；自检用独立公式校验（r=1、回归截距 1/斜率 2、Welch diff=-30）。
- **结果完整性**：清洗/描述/相关/比较/回归/SQL/图表七类 step 覆盖分析任务常见对象；`analysis_log.json` 记录每步参数与前后行数；`checks.json` 汇总不变量。
- **可核验性**：`input_manifest.json`/`sources` 记每个输入 sha256；每个 step 的输出文件/参数/输入哈希/行数入日志；`artifacts` 记输出哈希；同输入重跑 `stats.json` 字节相同。
- **使用增益**：把「读契约 → 画像 → 计划 → 执行 → 断言 → 组装」固化为 6 条命令；异常/缺失/失败有统一出口，避免漏字段、漏来源、漏清洗记录。
- **创新增益**：声明式、可审计、确定性的分析计划 + 单文件证据台账（stats/log/checks/validation）；`sql` 只读守卫拒绝写操作与多语句；`plot` 用标准库生成确定性 SVG（不依赖 matplotlib）；自检带负例（缺字段、写 SQL、缺失不是 0）与字节级确定性断言。
- **可靠体验**：脚本仅标准库、路径参数化；`clean` 不覆盖原文件；step 失败自动降级 `partial` 并记录错误；`finalize` 自动降级状态，不把 partial 写成 complete。
- **生态贡献**：规则/模板/示例/自检齐全；改输入只需改 `analysis_plan.json`，无案例硬编码；可复用为任意 CSV/JSON/SQLite 表格分析任务。

**最小调用示例**（合成，非正式案例）：
```bash
SKILL=/skills/weekly-skill; I=/input; W=/app/work; O=/app/output
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/discover.py" --input "$I" --output "$O"
python3 "$SKILL/scripts/profile.py"  --input "$I" --out "$W/profile.json"
# 写 $W/analysis_plan.json（templates/analysis_plan.template.json）
python3 "$SKILL/scripts/analyze.py"  --plan "$W/analysis_plan.json" --input "$I" --out "$O"
# 写 $W/result_fields.json（templates/result_fields.template.json）
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/da-selfcheck
```

**适用条件**：输入含 `case.json`（或 task.md 说明）+ 至少一个 CSV/TSV/JSON/SQLite 表；要求可复核的分析结果；Python 3.9+（仅标准库）。示例输入与输出在 `examples/`，其中 `SELF-DA-01` 为自造数据。

## 好效果

**本地真实执行证据（合成自备案例，非隐藏/正式案例）**：
`python3 outputs/scripts/selfcheck.py --work work/selfcheck` → **`RESULT: PASS (62/62 checks)`**，覆盖：
1. **盘点**：`discover.py` 解析 `output_contract` 8 字段、`case_id=SELF-DA-01`、输入 sha256 清单；
2. **画像**：38 行 CSV 识别 3 条重复、y 缺失 3、x 缺失 1、x/y 数值类型；SQLite 表 6 行；数据字典进入文本清单；
3. **清洗**：38 → 30 行（去重 3、去缺失 4、过滤 1），每步 `rows_removed` 精确匹配；
4. **统计**：描述 x 均值 15.5 / y 均值 32 / 中位数 32 / sd 与独立公式一致；分组均值 A=17、B=47；
   Pearson r=1（n=30）；Welch diff=-30、95% CI≈[-36.69, -23.31]、p<1e-6、Cohen's d=-3.354；
   OLS 截距 1 / 斜率 2 / R²=1 / 残差 0；
5. **SQL**：只读查询返回 A/B/C = 3/2/1 行，第一组 mean_y=7.0，db sha256 记录；写操作 `DELETE` 被拒、
   数据库仍 6 行、无表写出；6. **图表**：4 张 SVG（hist/scatter/box/bar）良构、含图例/n/来源；
7. **确定性**：同计划重跑 `stats.json` 与 SVG 字节相同；
8. **门禁**：`finalize.py` PASS（`case_id` + 全部契约字段 + artifacts≥15 + sources + change_records）；
   缺 `findings` 字段时 FAIL（退出 1）；缺失 token 不被当作 0（y 缺失 3、均值 58.5 而非被拉低）。

**尚未验证 / 限制**：
- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数；
- 未做本地「基础 Agent vs Skill Agent」对照——该对照由平台在固定案例 × 3 次重复产生；
- 隐藏案例的 `output_contract` 形状未公开：`common.contract_fields` 覆盖列表/映射/嵌套常见形态，若契约是更特殊的嵌套（如逐文件 schema），Agent 需按 `discover.py` 打印的原始 `contract` 在 `result_fields.json` 中组织字段并写 `status_note`；
- 不做因果推断/复杂抽样/生存/混合模型/多重插补；p 值为自实现尾概率，极端尾或 df≤0 返回 null 并注明；不直接解析 `.xlsx`、扫描 PDF。

## GitHub

`GITHUB_URL.txt` → `https://github.com/Ficere/research-audit-skills/tree/main/analysis-evidence-ledger`（公开仓库团队自有目录，未登录 200 复核；入口 `SKILL.md`）。
