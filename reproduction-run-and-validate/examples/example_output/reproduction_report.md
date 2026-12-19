# 复现与差异归因报告 — SYN-REPRO-01

- 生成时间：2026-12-19T00:42:12Z
- 总体状态：**partial**（`ok`=全部可比且通过；`partial`=有失败/未判定/缺失；`failed`=无有效运行）
- 运行次数：2（成功 2）
- 指标比较：4（通过 2 / 未通过 2 / 未判定 0）

## 0. 复现目标

Run both synthetic candidates against the paper-reported final_loss/accuracy under pre-declared tolerances and attribute mismatches.

## 1. 复现结论（分级）

| 候选方法 | 结论 | 依据 |
|---|---|---|
| A | reproducible | Both metrics match the paper within the pre-declared tolerances using paper-declared parameters. |
| B | not_reproducible | Both metrics fail; parameter default lr=0.05 vs paper lr=0.1 is evidence-linked.; Re-run with --lr 0.1 would separate parameter error from other causes. |

## 2. 材料与来源定位

| ID | 材料 | 类型 | 版本/位置 | 状态 | 证据定位 |
|---|---|---|---|---|---|
| S1 | paper.md | paper_excerpt | paper.md | present | paper.md#b0012 |
| S2 | candidate A | candidate_method | candidates/candidate_a.py | present | candidates/candidate_a.py#L2 |
| S3 | candidate B | candidate_method | candidates/candidate_b.py | present | candidates/candidate_b.py#L2 |
| S4 | original author code repository | code | — | missing | paper.md#b0020 |
| S5 | original data repository | data | — | missing | paper.md#b0020 |

## 3. 环境记录

- 运行时：Python 3.14.6 / Darwin 27.2.0 / CPU 10
- 关键包：{"numpy": "2.5.5"}
- 固定环境变量：{"PYTHONHASHSEED": null, "OMP_NUM_THREADS": null, "OPENBLAS_NUM_THREADS": null, "MKL_NUM_THREADS": null, "CUDA_VISIBLE_DEVICES": null, "MPLBACKEND": null, "LC_ALL": null, "TZ": null}
- 论文/任务声明环境：`{"python": "3.x", "precision": "float64"}`

## 4. 参数复原（论文 vs 代码默认 vs 生效值）

| 参数 | 论文值 | 代码默认 | 生效值 | 来源类型 | 冲突 | 证据 |
|---|---|---|---|---|---|---|
| lr | 0.1 | 0.1 | 0.1 | paper_explicit | 否 | paper.md#b0016 |
| lr | 0.1 | 0.05 | 0.05 | paper_explicit | 是 | paper.md#b0016 |
| steps | 8 | 8 | 8 | paper_explicit | 否 | paper.md#b0016 |
| seed | 42 | 42 | 42 | paper_explicit | 否 | paper.md#b0016 |

来源类型：`paper_explicit`=论文明确给出；`code_inferred`=从代码推断；`agent_assumed`=自行设定（需在限制中说明）；`unresolved`=无法判定。

## 5. 候选方法与运行记录

| run | 候选 | 状态 | 退出码 | 耗时(s) | seed | 命令 | 观测指标 |
|---|---|---|---|---|---|---|---|
| run_A | A | ok | 0 | 0.021 | 42 | /Users/dp/.pixi/envs/python/bin/python3 /Users/dp/Coding/Arena/batch/harbor_sweep/challenge-da62e8d4/work/self | accuracy=0.934209, final_loss=0.0315815 |
| run_B | B | ok | 0 | 0.021 | 42 | /Users/dp/.pixi/envs/python/bin/python3 /Users/dp/Coding/Arena/batch/harbor_sweep/challenge-da62e8d4/work/self | accuracy=0.846045, final_loss=0.207909 |

## 6. 容差比较（事前声明）

| 指标 | 候选 | 论文值 | 实测 | 差值 | 容差 | 容差来源 | 判定 |
|---|---|---|---|---|---|---|---|
| final_loss | A | 0.0316 | 0.031581549 | -1.8451e-05 | abs=0.005 | case.json#claims[0].tolerance | pass |
| accuracy | A | 0.934 | 0.934209226 | 0.000209226 | rel=0.01 | case.json#claims[1].tolerance | pass |
| final_loss | B | 0.0316 | 0.207909236 | 0.176309236 | abs=0.005 | case.json#claims[0].tolerance | fail |
| accuracy | B | 0.934 | 0.846045382 | -0.087954618 | rel=0.01 | case.json#claims[1].tolerance | fail |

## 7. 差异归因

| ID | 比较 | 类别 | 置信 | 说明 | 证据 | 下一步核验 |
|---|---|---|---|---|---|---|
| att_001 | cmp_003 | parameter_discrepancy | supported | candidate B's code default lr=0.05 conflicts with the paper-declared lr=0.1; the default run is therefore off-spec. | paper.md#b0016; candidates/candidate_b.py#L22 | Re-run candidate B with --lr 0.1 and compare again under the same tolerances. |
| att_002 | cmp_004 | parameter_discrepancy | supported | candidate B's code default lr=0.05 conflicts with the paper-declared lr=0.1; the default run is therefore off-spec. | paper.md#b0016; candidates/candidate_b.py#L22 | Re-run candidate B with --lr 0.1 and compare again under the same tolerances. |

类别：`parameter_discrepancy` / `environment_difference` / `data_or_split_difference` / `implementation_difference` / `randomness_or_seed` / `numerical_precision` / `paper_description_insufficient` / `source_unavailable` / `tolerance_not_predeclared` / `run_failure` / `unresolved`。`supported` 必须有可解析证据；仅有疑似证据时写 `plausible`；无法归因时保留 `unresolved` 并在限制中说明。

## 8. 缺失、未解决与限制

- 缺失材料：original author code repository (not provided; candidates are organizer-synthesized)；original data repository (not provided)
- Synthetic self-check case; not an organizer case.
- Candidate methods are re-implementations, not original author code.
- 本次只在当前运行环境执行了题包提供的材料/候选方法；隐藏案例、原始作者环境与外部仓库未在本地验证。
- 合成/组织方提供的试验不等同于原作者代码、物理实验或全量基准复现；结论仅限本包材料。

## 9. 可复核清单

| 检查项 | 说明 | 状态 | 证据 |
|---|---|---|---|
| materials_located | 材料与来源定位（含缺失登记） | warn | paper.md#b0012; candidates/candidate_a.py#L2; candidates/candidate_b.py#L2; paper.md#b0020 |
| environment_recorded | 环境快照与声明对照 | pass | python 3.14.6 |
| parameters_recovered | 参数复原（论文/代码默认/生效值） | pass | paper.md#b0016; paper.md#b0016; paper.md#b0016; paper.md#b0016 |
| methods_run | 候选方法实际运行并留日志 | pass | run_A; run_B |
| tolerance_predeclared | 事前容差（先声明后判定） | pass | case.json#claims[0].tolerance; case.json#claims[1].tolerance |
| results_compared | 结果比较（论文值 vs 实测） | pass | final_loss:pass; accuracy:pass; final_loss:fail; accuracy:fail |
| differences_attributed | 差异归因（证据链接） | pass | parameter_discrepancy |
| conclusion_graded | 分级复现结论（可复现/部分/不可/无法判断） | pass | A:reproducible; B:not_reproducible |
| missing_registered | 缺失/不可判断项显式登记 | pass | original author code repository (not provided; candidates are organizer-synthesized); original data repository (not provided) |
| evidence_linked | 结论可回到材料定位/运行记录 | pass | paper.md#b0018; paper.md#b0018; paper.md#b0018; paper.md#b0018 |

## 10. 复跑与复算

```bash
python3 /skills/weekly-skill/scripts/probe_env.py --work /app/work --input /input
python3 /skills/weekly-skill/scripts/discover_input.py --input /input --work /app/work
python3 /skills/weekly-skill/scripts/extract_materials.py --input /input --work /app/work
python3 /skills/weekly-skill/scripts/run_candidates.py --input /input --work /app/work
python3 /skills/weekly-skill/scripts/compare_metrics.py --work /app/work
python3 /skills/weekly-skill/scripts/attribute_diffs.py --work /app/work
python3 /skills/weekly-skill/scripts/validate_report.py --input /input --work /app/work
python3 /skills/weekly-skill/scripts/assemble_outputs.py --input /input --work /app/work --output /app/output
```

每个指标都可按 `paper_locator` 回到原文，按 `run_id` 回到 `run_log.json` 的命令/退出码/stdout/产物哈希，按 `tolerance_source` 回到事前容差声明。
