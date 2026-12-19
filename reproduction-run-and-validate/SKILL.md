---
name: reproduction-run-and-validate
description: 复现与验算论文中的数值方法：定位论文声明的代码/数据/参数/依赖与指标，记录真实环境，复原正文/附录/代码默认值冲突的参数，实际运行题包给出的候选数值方法，按事前声明的容差比较实测指标与论文值，并对偏差做证据链接的差异归因（环境/参数/数据/实现/随机性/论文描述不足/未解决）与分级复现结论；输出 reproduction_report.md、comparisons.json、attributions.json、run_log.json、parameter_table.json、environment_snapshot.json、provenance.json、checklist.json 与含 output_contract 全部字段的 result.json。适用于「复现论文数值方法/核对论文参数与仓库默认值/重跑候选实现比较指标/结果对不上找原因/判断是否可复现」等请求。
---

# 论文数值方法：跑得对，也讲得清差异

把一个论文声明变成**可执行、可复核、有分级结论**的复现记录：论文里的材料、参数、环境、
指标回到原文定位；候选方法真实运行并留下命令/退出码/耗时/产物哈希；只有事前声明的容差
才能判「对得上」；对不上的指标逐条归因到具体原因，缺证据就承认未解决。

## 何时使用

- 「复现这篇论文的数值方法 / 跑一下包里的两个候选实现 / 核对论文里的参数和代码默认值 /
  论文说 loss=0.188 但跑出来不是 / 这个差异是环境还是参数造成的 / 能不能判定可复现」。
- 输入：`/input/case.json`（案例标识、论文声明/容忍度/候选方法/`output_contract` 等）、
  `/input/task.md`，以及 `/input` 下的论文节选/附录/候选代码/配置/数据/仓库元数据。
- 固定 3 个案例由平台提供；本 Skill 不预置答案，不代替实际运行。

**不适用**：从零重写论文的完整方法、凭记忆补全论文未提供的数值、把合成/组织方提供的试验
宣称为原作者代码或物理实验；也不用于没有可运行候选方法且不含可核验声明的纯写作任务。

## 不可违反的规则

1. **先读再动**：先读 `$I/task.md`（每案的具体口径/检查点/输出契约）与 `case.json`，再读
   `$W/materials.txt`。不按文件名字猜测内容。
2. **只报观察到的数**：论文值必须带 `paper_locator`（可解析的 `文件#块号`/`文件#L行`/
   `case.json#路径`）；实测值只能来自 `run_log.json` 中状态为 `ok` 的真实运行。
3. **运行必须留痕**：每个候选方法至少一条 run：命令、cwd、seed、环境变量、退出码、stdout/
   stderr、耗时、产物 sha256。没跑成写 `not_measured` 与原因，**不得**填入推测值。
4. **候选方法不是原作者代码时明确标注**：`candidates[].is_original_author_code=false` 并写
   `notes`；结论限定在「本包候选实现」范围，不宣称复原了原作者运行。
5. **事前容差**：只有 `case.json` 声明的、运行前就存在的容差（`metrics[].tolerance` +
   `tolerance_source` + `predeclared=true`）才能判 `pass/fail`。没有事前容差就写
   `no_predeclared_tolerance`，不得事后挑容差凑通过；也不得用统计波动当借口。
6. **参数复原三类来源**：`paper_explicit`（论文正文/附录/表格明确）｜`code_inferred`
   （代码默认/argparse/常量）｜`agent_assumed`（自行设定，必须写进限制）。正文与代码默认
   不一致时记 `conflict=true` 并列出两边证据；运行默认参数得到的偏差可作为归因线索，
   但不能悄悄改成论文值后当作原样复现。
7. **差异归因有证据才升级**：`supported` 必须有可解析证据（论文块/代码行/环境字段/日志）；
   仅有疑似证据写 `plausible`；没有证据写 `unresolved` 并在限制里说明下一步核验。
   每个 `fail` 要么有显式归因，要么在计划里写 `unresolved_acknowledged`。
8. **分级结论与比较一致**：有 `fail` 不能写 `reproducible`；没有 `pass` 不能写
   `reproducible`；运行失败不能写 `reproducible`；没测到/缺材料写 `cannot_determine` 或
   `partially_reproducible` 并写理由。
9. **缺失显式登记**：论文声明但包内没有的代码/数据/许可证/评价脚本/依赖写入
   `sources[].status=missing` 且进 `missing[]`；不得默默跳过或假装存在。
10. **诚实边界**：组织方合成试验不等同于原作者代码/物理实验/全量基准复现；平台隐藏案例
    与白板未在本地运行。不编造平台分数。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md` 与 `/input` 下论文/代码/数据材料 |
| 工作目录 | `/app/work`（中间产物可重建） |
| 输出目录 | `/app/output`（最终交付；含 `result.json`） |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先落可交付结果再增量完善 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅用 Python 3 标准库 |
| 输出文件名 | `reproduction_report.md`、`comparisons.json`、`attributions.json`、`run_log.json`、`parameter_table.json`、`environment_snapshot.json`、`provenance.json`、`checklist.json`、`result.json`；若 `output_contract` 指定别的文件名，按字段语义映射并保留同样内容 |
| result.json | 必含 `case_id` + `output_contract` 每个字段（值为相对路径）；另含 `status`、`summary`、`verdicts`、`comparisons_summary`、`attributions_summary`、`sources`、`runs`、`missing`、`limitations` |
| 状态 | `ok`（全部可比且通过）｜`partial`（有失败/未判定/缺失）｜`failed`（无有效运行）——由脚本计算，不手写 |

## 工作流（命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境快照与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W" --input "$I"
python3 "$SKILL/scripts/discover_input.py" --work "$W" --input "$I"
```

记录 `CASE_ID`、候选文件、数据文件、输出契约字段、`declared_tolerances` 与
`task_tolerance_hits`。如果 `output_contract` 为空，使用本 Skill 默认文件名并在报告里说明。

### Step 1 — 抽取材料、代码参数与事实

```bash
python3 "$SKILL/scripts/extract_materials.py" --work "$W" --input "$I"
```

产物：`materials.txt`（`[bNNNN]` 块锚定全文）、`materials.json`（块→来源/行号）、
`code_map.json`（argparse 默认值、大写常量、函数、imports、读写文件）、`facts.json`
（case.json 叶子路径→值）、`tables.json`（行列表）、`hints.json`（容差/指标/参数线索）。
如果输入含 PDF/DOCX，先用运行时提供的 PDF/DOCX 工具提取为文本放到 `$W/extracted/` 再
重跑（或直接把提取文本并入材料索引——报告要注明提取路线）。

### Step 2 — 通读并写 `repro_plan.json`

读 `$I/task.md`、`$W/materials.txt`（长文分块读）、`$W/code_map.json`、`$W/tables.json`，
按 `$SKILL/reference/plan_schema.md` 写 `$W/repro_plan.json`（模板
`$SKILL/templates/repro_plan.template.json`）。至少包含：

- `case_id`、`objective`；
- `sources[]`：论文节选/候选代码/数据/依赖/仓库，`status` ∈ `present|missing|not_declared`，
  每项带 `evidence_ref`（`paper.md#bNNNN`、`candidate.py#L12`、`case.json#path`）；
- `environment`：`declared`（论文/任务声明的 Python/依赖/精度/硬件，来自材料）与 `mismatches[]`
  （声明值与 `env_snapshot.json` 实测不一致项）；
- `parameters[]`：`name`、`candidate_id`、`paper_value`、`code_default`、`effective_value`、
  `origin`、`conflict`、`evidence_ref`、`code_locator`、`note`；
- `candidates[]`：`candidate_id`、`entrypoint`、`is_original_author_code`、`notes`、`evidence_ref`；
- `runs[]`：`run_id`、`candidate_id`、`command`（列表）、`cwd`（`"stage"` 表示在输入副本里
  运行）、`seed`、`timeout_s`；有多个入口/消融时按候选分别建 run；
- `metrics[]`：每个论文声明指标一条：`name`（与候选输出指标同名/同尾名）、`candidate_id`、
  `paper_value`、`paper_locator`、`tolerance`（`{"abs":x}`/`{"rel":x}`/`{"abs":x,"rel":y}`）、
  `tolerance_source`、`predeclared`（运行前已声明才为 true）；
- `verdicts{}`：每个候选 `{status, reasons[]}`；
- `missing[]`、`limitations[]`、`attributions[]`（先留空，Step 4 再补）。

**硬门禁**：`paper_value` 没有 `paper_locator`、容差没有 `tolerance_source`、指标同名对不上
候选输出，都会在 Step 5 被拒绝。宁可不判 `pass/fail`，也不要编造。

### Step 3 — 真实运行与容差比较

```bash
python3 "$SKILL/scripts/run_candidates.py" --work "$W" --input "$I"
python3 "$SKILL/scripts/compare_metrics.py" --work "$W"
```

- `run_candidates.py` 在 `$W/runs/<run_id>/stage/` 的输入副本中执行（`/input` 保持只读），
  固定 `PYTHONHASHSEED/OMP_NUM_THREADS=1/MPLBACKEND=Agg`；记录命令、cwd、退出码、耗时、
  stdout/stderr、新产物哈希，并从新生成的 JSON 产物、stdout JSON 或 `key = value` 行提取
  指标到 `run_log.json` 的 `observed_metrics`。
- 运行失败/超时/缺依赖：`status` 记为 `failed/timeout/launch_error`，到 `stderr_tail` 找
  原因；补依赖或改入口后重跑。不得把失败运行的指标拿来比较。
- `compare_metrics.py` 仅用事前容差判定：`pass/fail/no_predeclared_tolerance/not_measured/
  not_reported_in_source/unresolved`。相对容差按 `|obs-paper|/|paper|`；`paper=0` 时相对
  容差不可用，需绝对容差。

### Step 4 — 差异归因

```bash
python3 "$SKILL/scripts/attribute_diffs.py" --work "$W"
```

脚本保留 `repro_plan.attributions[]` 中你写的显式归因，并对尚未覆盖的 `fail`/未判定比较
给出 `auto` 建议（从参数冲突、环境不一致、seed 不符、缺失来源、实现替代、容差缺失、运行
失败推导；全部只到 `plausible`，兜底 `unresolved`）。**把有证据的建议确认成显式归因**
（写入 `repro_plan.attributions[]`，带 `comparison_id`、`category`、`claim`、
`evidence_refs[]`、`confidence`、`next_check`），再重跑本脚本。无法解释的偏差保留
`unresolved` 并在 `metrics[].unresolved_acknowledged=true` 或 `acknowledged_unresolved[]`
明确登记（否则 Step 5 拒绝）。

### Step 5 — 门禁校验

```bash
python3 "$SKILL/scripts/validate_report.py" --work "$W" --input "$I"
```

必须 `RESULT: PASS`。门禁检查：paper_locator/tolerance_source 可解析；`pass/fail` 必须
`predeclared` 且有容差来源；`observed` 必须对应 `run_log` 中 `ok` 的运行；每个 `fail`
有显式归因或明确未解决登记；归因证据可解析；`supported` 必须有证据；结论与比较一致；
缺失来源在 `missing[]`；归因文件与计划同步。失败就按错误修，不要绕过。

### Step 6 — 组装输出

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --work "$W" --input "$I" --output "$O"
```

生成 `reproduction_report.md` 与全部 JSON，并把 `output_contract` 字段映射成相对文件名放进
`result.json.contract_fields`；`status` 由运行/比较/缺失情况计算。最后读 `result.json` 检查
每个契约字段都存在。

### Step 7 — 自查与报告

- 对照 `$SKILL/reference/quality_checklist.md` 逐项自查；缺项回到对应步骤补，不要只在报告里
  写「已完成」。
- 每个结论至少能回到：材料块/行（论文声明）、运行记录（实测）、容差来源（判定）、归因证据
  （解释）。
- 在 `limitations[]` 写清：候选非原作者代码、仅本环境执行、容差来源边界、未获取的仓库/数据、
  未复现的平台隐藏案例。

## 容差与判定规则

| 容差形态 | 通过条件 |
|---|---|
| `{"abs": a}` | `|obs - paper| <= a` |
| `{"rel": r}` | `|obs - paper| / |paper| <= r`（`paper=0` 不可用） |
| `{"abs": a, "rel": r}` | 两者同时满足 |
| 无数值容差 / `predeclared=false` | `no_predeclared_tolerance` / `tolerance_not_predeclared`，不判通过 |
| 指标未在运行输出中出现 | `not_measured`（查入口参数/输出格式后重跑） |

分级结论（每个候选）：

- `reproducible`：所有可判指标 `pass`，运行成功，无关键缺失/未判定。
- `partially_reproducible`：部分 `pass`、部分 `fail`/未判定/缺失，或仅覆盖部分声明指标。
- `not_reproducible`：至少一个指标 `fail`（有证据归因）且没有通过项。
- `cannot_determine`：未跑成、缺材料/容差/指标，无法下判定（写明缺什么）。

## 异常与降级

| 情形 | 处置 |
|---|---|
| 候选缺依赖/无法 import | 记 `run status=failed` 与 `stderr_tail`；尝试标准库/环境内替代依赖并在限制中写明；不要把替代实现当原实现 |
| 候选需要参数才能运行 | 在 `runs[].command` 显式传论文声明参数并记录；同时记录代码默认值；两者差异写 `parameters[].conflict` |
| 运行超时 | 设合理 `timeout_s`，记 `timeout`；降低样本/步数的行为必须说明且不得当作原设定结果 |
| 论文值/容差只在正文文字里 | 把原文块作为 `paper_locator`；容差写 `tolerance_source` 指向该块，`predeclared` 只在运行前已存在时为 true |
| 候选输出格式未知 | 先跑并看 stdout；`run_candidates.py` 解析 JSON/`key=value` 行；仍无指标则手工在 `repro_plan.metrics[].name` 对齐实际键名 |
| 输入含 PDF/DOCX 扫描件 | 用运行时 PDF/OCR 工具提取到文本；提取失败记 `missing` 与 `limitations`，不凭文件名补内容 |
| 指标对不上但无证据归因 | 保留 `unresolved`，写 `unresolved_acknowledged` 与 `next_check`（例如做参数 dump / 环境对照 / 多种子重跑） |
| 输出契约有空字段/新文件名 | 按字段语义映射到上述文件，`result.json` 保留字段→文件名；报告中注明映射 |

## 资源说明

- `scripts/probe_env.py`：环境快照（Python/平台/CPU/关键包/环境变量/工具存在性）。
- `scripts/discover_input.py`：输入清单、输出契约字段、声明容差/指标线索。
- `scripts/extract_materials.py`：块锚定文本、代码默认值/常量、case.json 叶子与表。
- `scripts/run_candidates.py`：在输入副本中运行候选（计划驱动或 `--auto`），记录运行与指标。
- `scripts/compare_metrics.py`：按事前容差比较；不造判定。
- `scripts/attribute_diffs.py`：保留/补充差异归因（证据可解析）。
- `scripts/validate_report.py`：证据、运行、归因、结论一致性的硬门禁。
- `scripts/assemble_outputs.py`：生成报告/JSON，映射 output_contract。
- `scripts/reprolib.py`：共享工具（读写、哈希、引用解析、JSON 叶子）。
- `scripts/selfcheck.py`：合成案例端到端自检（含 6 个负例门禁）。
- `reference/`：计划与输出 schema、容差/归因规则、质量清单。
- `templates/`：`repro_plan.template.json`。
- `examples/synthetic_case/` 与 `examples/example_output/`：**合成示例**，不是任何正式
  案例的答案；`examples/README.md` 说明接口与复跑命令。

仅依赖 Python 3 标准库（子进程、hashlib、json、re 等）；候选若需要 numpy/scipy 等，由
运行时现有环境提供，其版本记录在 `env_snapshot.json`。
