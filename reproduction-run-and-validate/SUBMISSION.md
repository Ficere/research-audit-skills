# SUBMISSION — 论文数值方法复现与差异归因（reproduction-run-and-validate）

## 好任务

**真实问题**：论文里的数值方法要能复现，光「数字看起来接近」不够。论文正文、附录和
开源仓库对超参与环境的描述经常互相冲突；候选代码默认值不是作者实际用的值；运行环境
（Python、numpy、线程数、精度、种子）与本机不同；数据切分/版本对不上；论文只给了一个
指标区间而没有容差。科研人员真正要回答的是四件事：**材料找得齐吗、环境跑得对吗、
结果对得上吗、对不上是为什么**。现有 Agent 常见的问题是直接给一个数、把「跑通了」说成
「复现了」、把接近的数字说成一致、对偏差只给泛泛解释，或者干脆悄悄把参数改成论文值
再宣称复现。

**为什么值得做**：复现结论要能进入论文审稿、方法迁移与项目立项，必须满足：参数来源
可回到正文/代码行；实测值来自可核对的一条运行；判定只用**事前声明**的容差；差异有
证据归因，没有证据就明说未解决。本 Skill 把这些固化为「发现输入 → 抽材料与代码默认值
→ 写可执行复现计划 → 在输入副本中真实运行 → 按事前容差比较 → 归因 → 门禁 → 组装」
的确定性流程，平台在固定 3 案例上比较基础 Agent 与加载本 Skill 的效果与增益。

**边界**：不重写论文的完整方法，不凭记忆补全论文未给的数值，不把组织方合成的候选
实现宣称为原作者代码/物理实验；隐藏案例与正式白板未在本地运行。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、运行契约、
Step 0–7 可直接复制的命令、容差与判定规则、归因类别、异常处理、资源说明）。

**文件清单**（33 个文本文件，约 250 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/probe_env.py` | 环境快照（Python/平台/CPU/关键包/工具/固定环境变量/案例声明） |
| `scripts/discover_input.py` | 输入清单、候选/数据/文档分类、output_contract 字段、声明容差与 task.md 容差线索 |
| `scripts/extract_materials.py` | `[bNNNN]` 块锚定全文、代码 argparse 默认值/大写常量/函数、case.json 叶子/表、容差/指标线索 |
| `scripts/run_candidates.py` | 计划驱动/`--auto` 在输入副本中运行候选；记录命令、cwd、seed、环境、退出码、耗时、stdout/stderr、产物哈希与观测指标 |
| `scripts/compare_metrics.py` | 仅用事前容差比较；状态机 `pass/fail/no_predeclared_tolerance/tolerance_not_predeclared/not_measured/not_reported_in_source` |
| `scripts/attribute_diffs.py` | 保留显式归因，对未覆盖的失败/未判定比较生成证据链接的归因线索；类别/置信枚举 |
| `scripts/validate_report.py` | 硬门禁：证据定位可解析、观察值来自 ok 运行、pass/fail 必须有 source 且事前声明、fail 必须有显式归因或未解决登记、结论与比较一致、缺失来源登记、归因与计划同步 |
| `scripts/assemble_outputs.py` | 生成报告与 JSON，按 output_contract 映射文件名，计算 `status` |
| `scripts/reprolib.py` | 读写/哈希/引用解析（块、行、case.json 路径）/JSON 叶子 |
| `scripts/selfcheck.py` | 合成案例端到端自检 + 6 个负例门禁 |
| `reference/plan_schema.md` | `repro_plan.json` 字段与证据引用规则 |
| `reference/tolerance_and_attribution.md` | 事前容差、运行证据、归因类别/置信/升级规则、分级结论 |
| `reference/quality_checklist.md` | 对照评分维度的自查清单 |
| `templates/repro_plan.template.json` | 可复制模板（占位，不含案例答案） |
| `examples/synthetic_case/` | 合成输入：case.json、task.md、paper.md、两个候选实现 |
| `examples/example_output/` | 合成示例输出（含 `example_repro_plan.json`） |
| `examples/README.md` | 示例说明与手动复跑命令 |

**关键设计（针对评分点）**：

- **材料找得齐**：`discover_input` 列出全部输入文件哈希与分类；`sources[]` 不仅记
  present，还把缺失的原始仓库/数据记 `missing` 并进入报告与 `checklist`；不默默跳过。
- **跑得对**：运行在 `$W/runs/<run_id>/stage/` 的输入副本中（`/input` 只读），固定
  `PYTHONHASHSEED/OMP_NUM_THREADS=1/OPENBLAS_NUM_THREADS=1/MPLBACKEND=Agg`；没有
  状态 `ok` 的运行就不能有观测指标（门禁强制）。
- **对得上**：`code_map.json` 自动抽取 argparse 默认值/常量；`parameters[]` 三分来源
  （论文明确/代码推断/自行设定）并标冲突；`compare_metrics.py` 的 `predeclared` 门
  确保容差在运行前声明，事后容差不能判通过。
- **讲得清**：归因类别覆盖参数/环境/数据切分/实现/随机性/数值精度/论文描述不足/来源
  不可得/容差缺失/运行失败/未解决；`supported` 需可解析证据；没有证据写 `unresolved`
  并强制 `unresolved_acknowledged`；每个归因带 `next_check`。
- **可复核**：报告 §6 比较表、§7 归因表逐行链回 `paper_locator` / `run_id` /
  `tolerance_source`；`provenance.json` 记录输入哈希、环境快照哈希与代码地图；`run_log.json`
  带完整命令与 stdout/stderr 路径。
- **无需第三方库**：脚本只用 Python 3 标准库；候选方法若用 numpy/scipy 等，由运行时环境
  提供并记录到 `env_snapshot.json`（不掩盖版本差异）。
- **可复用**：无案例硬编码；换论文/候选/指标只改 `repro_plan.json`；合成示例不冒充正式
  答案。

**最小调用示例**（合成，非正式案例）：

```bash
I=$PWD/examples/synthetic_case; W=/tmp/repro-demo; O=$W/output
mkdir -p "$W" "$O"
python3 scripts/probe_env.py --work "$W" --input "$I"
python3 scripts/discover_input.py --work "$W" --input "$I"
python3 scripts/extract_materials.py --work "$W" --input "$I"
# 读 materials.txt/code_map.json → 写 $W/repro_plan.json
python3 scripts/run_candidates.py --work "$W" --input "$I"
python3 scripts/compare_metrics.py --work "$W"
python3 scripts/attribute_diffs.py --work "$W"
# 确认/写入显式归因 → 重跑 attribute_diffs
python3 scripts/validate_report.py --work "$W" --input "$I"
python3 scripts/assemble_outputs.py --work "$W" --input "$I" --output "$O"
```

示例输入 `examples/synthetic_case/`、示例输出 `examples/example_output/`（`case_id=SYN-REPRO-01`，
**仅为示例**）；一键自检：`python3 scripts/selfcheck.py --work /tmp/repro-selfcheck`。

**适用条件**：case 给出论文声明（值/参数/环境/容差）与一个以上可运行的候选数值方法；
候选输出指标可从 JSON 产物或 stdout 解析（否则在 `repro_plan.metrics[].name` 对齐实际
键名后重跑）。论文材料可为 md/txt/json/csv；PDF/DOCX 需先用运行时工具提取文本。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 outputs/scripts/selfcheck.py --work work/selfcheck` →
   **`RESULT: PASS (44/44 checks)`**：
   - 发现/抽取：case_id、2 个候选、output_contract 7 字段、声明容差；paper.md 方法/结果/
     可用性块定位；`argparse` lr 默认值 A=0.1、B=0.05 被自动抽取；
   - 运行：2 次候选均 `ok`、`exit_code=0`；解析出 A `final_loss=0.031581549`、
     `accuracy=0.934209226`，B `final_loss=0.207909236`、`accuracy=0.846045382`；
   - 比较：4 个比较中 A 两项 `pass`（事前 abs 0.005 / rel 1%），B 两项 `fail`（差值
     0.1763 与 0.0880，超出容差）；
   - 归因：B 的两个失败比较都以 `parameter_discrepancy`、`confidence=supported`、
     证据 `paper.md#b0016` + `candidates/candidate_b.py#L20` 显式归因；结论 A
     `reproducible`、B `not_reproducible`，`status=partial`（含缺失仓库登记）；
   - 组装：`result.json` 的 `contract_fields` 7 字段均映射到实际文件；报告含比较/归因/
     参数/环境/清单表；`checklist` 10 项；比较结果重复运行一致（确定性）；
   - 负例门禁（每个都被 `validate_report.py` 拒绝）：删除 B 的显式归因 → `fail without
     explicit attribution`；伪造 `paper.md#b9999` → `does not resolve/quote`；把 B 结论改成
     `reproducible` → `verdict reproducible but`；清空 `tolerance_source` → `pass/fail without
     tolerance_source`；观测值指向不存在的 run → `no matching run_id`；未登记缺失作者仓库 →
     `missing but not listed`。
2. **确定性**：同一输入重复运行 `compare_metrics.py`，`comparisons.json` 完全一致；比较
   不含时间戳。
3. **事前容差**：删除容差来源后比较不再产生 `pass/fail`（`tolerance_not_predeclared`），
   且门禁报错 —— 防止事后调容差。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数。
- 未做本地「基础 Agent vs Skill Agent」公平对照——该对照由平台在固定案例 × 3 次重复上
  产生；本包提供可复跑流程、合成自检与可复算的证据链。
- 隐藏案例的输入 schema 未知：`repro_plan.json` 的映射由 Agent 读材料完成，映射错误会
  导致比较错误；SKILL.md 要求回到 `materials.txt`/`code_map.json` 核对并写证据定位。
- 运行器只直接执行本地代码文件（Python/R/Julia/Octave 的解释器按扩展名推断，R/Julia/
  Octave 需运行时有该解释器；未实测），不提供容器级隔离；依赖安装需运行时工具。
- 候选输出解析覆盖 JSON 产物、stdout JSON 与 `key = value` 行；表格型输出或需要多步
  后处理指标时，需在计划中写明指标名或用运行时工具补充解析（不支持 shell 管道自动映射）。
- PDF/DOCX 仅给出提取失败提示，提取由运行时工具完成；扫描件 OCR 依赖运行时 OCR 工具。
