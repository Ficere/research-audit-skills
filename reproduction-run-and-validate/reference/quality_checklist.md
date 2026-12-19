# Quality checklist (mirrors the scored dimensions)

Use before assembling outputs. Each item must be backed by an artifact, not a
sentence in the report.

## 实际效果 (40)

- [ ] 材料定位：论文节选/候选代码/数据/依赖/仓库在 `sources[]` 有 `status`、`version`、
      `evidence_ref`；缺失项在 `missing[]`。证据：`provenance.json`、`reproduction_report.md` §2。
- [ ] 环境：`env_snapshot.json` 记录 Python/平台/CPU/关键包/线程/seed 环境变量；与论文声明
      的不一致进入 `environment.mismatches`。证据：`environment_snapshot.json`。
- [ ] 参数：每个关键参数有 `paper_value`、`code_default`、`effective_value`、`origin`、
      `conflict` 与两边定位。证据：`parameter_table.json`。
- [ ] 运行：每个候选至少一次真实运行，`status/exit_code/duration_s/command/stdout/stderr`
      与产物哈希齐全；失败运行不得提供比较值。证据：`run_log.json`、`runs/*/`。
- [ ] 比较：论文值与实测值逐项对齐，容差来自事前声明并有 `tolerance_source`；
      `pass`/`fail`/`no_predeclared_tolerance`/`not_measured` 状态正确。证据：`comparisons.json`。
- [ ] 归因：每个 `fail` 有显式归因或 `unresolved_acknowledged`；`supported` 有可解析证据；
      没有把猜测写成事实。证据：`attributions.json`。
- [ ] 结论：每个候选有分级结论与理由，且与比较结果一致。证据：`result.json.verdicts`。
- [ ] 可复核：`validate_report.py` → `RESULT: PASS`；他人可按 `paper_locator`、`run_id`、
      `tolerance_source` 复核每一条结论。

## 使用增益 (25)

- [ ] 固定 3 个案例无关的确定性步骤被脚本化：发现输入 → 抽材料/参数 → 运行 → 比较 →
      归因 → 门禁 → 组装，一条命令序列可重复执行。
- [ ] 减少环境试错（快照 + 固定线程/种子）、参数查找（argparse/常量自动抽取 +
      正文对照）与人工核对（自动比较 + 归因线索），并在 `SUBMISSION.md` 说明可验证的
      基线对比方法（基础 Agent vs 本 Skill 在同一案例上的产物差异由平台生成，不自造分数）。

## 创新增益 (15)

- [ ] 把论文叙述映射为可执行 `repro_plan`（参数三类来源、冲突显式化）。
- [ ] 「事前容差才算判定」与 `pass/fail/no_predeclared_tolerance/not_measured` 的状态机，
      防止事后调容差。
- [ ] 归因台账（supported/plausible/unsupported + next_check）与硬门禁：无证据不得升格、
      每个 fail 必须有归因或明确未解决。
- [ ] 运行留痕（输入副本、命令、环境覆盖、产物哈希）+ 缺失材料登记 + 合成候选范围声明。

## 可靠体验 (10)

- [ ] 触发条件与不适用情形写在 `SKILL.md` 开头。
- [ ] 运行失败、超时、缺依赖、缺容差、指标未输出、paper 值缺失、PDF/DOCX 提取失败都有
      处理分支，输出中保留原因与人工接管位置。
- [ ] 重复运行同一输入得到相同 `comparisons.json`（确定性比较）；运行耗时/时间戳不含在
      比较里。

## 生态贡献 (10)

- [ ] `SKILL.md` + `reference/` + `templates/` + `examples/` + `SUBMISSION.md` 完整；
      `examples/README.md` 说明示例与复跑命令。
- [ ] 无案例硬编码：合成示例只用于自检，不冒充任何正式案例；换论文/候选只需改
      `repro_plan.json`。
- [ ] `GITHUB_URL.txt` 指向公开仓库中本题作品目录；`scripts/selfcheck.py` 可一键复验。
