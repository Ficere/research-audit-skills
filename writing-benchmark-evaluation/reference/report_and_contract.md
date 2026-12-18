# 交付物、result.json 契约与门禁（reference）

## 1. `/app/output` 文件

| 文件 | 内容 |
|---|---|
| `evaluation_report.md` | 题集、参考答案摘要、锚点表、双评一致性与裁定、逐题评分（得分/证据/失败类型/建议）、总体得分、失败类型与改进、复现记录、限制 |
| `items.json` | 题集（设计逐字保留） |
| `reference_answers.json` | 参考答案（primary + acceptable_variant） |
| `anchors.json` | 本次评分使用的锚点（版本固定） |
| `anchor_revisions.json` | 由 `anchor_ambiguity` 裁定生成的下一版锚点修订（不回溯本次分数） |
| `submissions.json` | 评分提交（`provided` 原样 + 可选 `calibration`） |
| `ratings.json` | rater A / rater B / final 全部评分 + 裁定列表 + 最终档位规则 |
| `agreement.json` | 精确/相邻一致、平均绝对差、二次加权 kappa（维度+总体）、主要/轻微分歧、裁定计数 |
| `scores.json` | 逐题×提交档位与得分、题均分、提交总体均分、维度平均档位、确定性摘要、公式 |
| `failure_analysis.json` | 失败类型次数（双评合计）、逐题主导失败类型与建议、总体建议 |
| `evidence_map.json` | 每条最终评分的锚点现象、A/B 档位、双方引文（已验证逐字）、失败类型与裁定理由 |
| `change_log.json` | 题集/参考答案/锚点/双评/裁定/锚点修订/失败驱动改进的变更摘要与版本 |
| `reproducibility.json` | 输入文件哈希、关键输出文件哈希、命令、环境、权限、预算、两次确定性打分摘要、限制 |
| `status.json` | `status`、题数/提交数/评分数/一致率/分歧/裁定/锚点修订、completed/not_completed、limitations |
| `result.json` | `case_id` + 每个 `output_contract` 字段（相对路径）+ summary/deliverables/sources/uncertainty/limitations/run |

## 2. `result.json` 契约映射

| 字段关键词 | 映射文件 |
|---|---|
| `deliver` / `benchmark` / `itemset` / `items` / `taskset` / `题集` / `题面` | `items.json` |
| `reference` / `answer` / `参考答案` | `reference_answers.json` |
| `anchor` / `rubric` / `锚点` | `anchors.json` |
| `score` / `rating` / `评分` / `得分` | `scores.json` |
| `report` / `评测报告` / `报告` | `evaluation_report.md` |
| `evidence` / `证据` | `evidence_map.json` |
| `change` / `log` / `修改` / `记录` | `change_log.json` |
| `reproduc` / `复现` | `reproducibility.json` |
| `agreement` / `consistency` / `一致性` | `agreement.json` |
| `fail` / `失败` | `failure_analysis.json` |
| `status` / `状态` | `status.json` |
| 其他 | `contract_extra/<key>.json`（deliverables 索引） |
| `case_id` | 原样字符串 |

## 3. 门禁（`validate.py`）

**设计门禁（`check_design.py`，`build_report` 会先调用）**：
- 题集：数量（`item_count` / provided / ≥2）、provided `item_id` 全覆盖、每项 `must_include`
  ≥2 且逐字证据、`input_refs` 存在、`acceptable_variants`/`forbidden_errors` 非空、
  `completion_rule`/`source_fidelity` 非空；
- 参考答案：每题至少一份 primary、覆盖 must_include 全集、引用逐字、变体说明与实质错误
  非空、数字守卫（材料外数字拒绝）；
- 锚点：版本、刻度一致、维度集合一致、每档可观察现象 + 示例、分歧/修订政策；
- 提交：provided 原样保留（文本一致、`source=provided`）、无官方提交时每题 ≥2 份校准
  提交、`item_id` 合法、文本 ≥40 字符。

**评分门禁（`compare_ratings.py` + `validate.py`）**：
- 双评键集完全一致（每个提交 × 所属题 × 全部维度）、`blind_to_other=true`、档位在刻度内、
  每条有提交逐字引文、失败类型与档位一致（`<max` 非 none，`==max` 为 none）、非执行类
  失败有 note；
- 一致性统计（各维度/总体）与从 A/B 重算的一致；主要分歧列表一致；
- 每个主要分歧已裁定；裁定字段齐全（final_level/rationale/evidence/cause），
  `anchor_ambiguity` 必有 `anchor_revision`；裁定 pair 必须是真实分歧且不重复；
- `final_ratings.json` 与重算一致且无未解决档位；`scores.json` 的逐题/提交/维度得分
  与重算一致；`failure_analysis.total_failure_counts` 与双评失败类型计数一致；主导失败
  类型有建议；`anchor_revisions` 数量 = `anchor_ambiguity` 裁定数、`old_observable` 来自
  本次锚点、`revised_observable` ≥30 字符。

**输出门禁（`validate_outputs`）**：
- 15 个必需文件存在；`items/reference_answers/anchors/anchor_revisions/submissions/
  agreement/scores/failure_analysis` 与已校验 work 版本字节一致（导出后篡改会被发现）；
- `evaluation_report.md` 含每个题 id、每个题均分（`xx.x%`）、每个题×提交得分（`xx.x%`）、
  每个提交总体得分（`xx.x%`）、总体精确一致率（`xx.x%`）、逐题主导失败类型字符串；
- `ratings.json.final` 数量 = `final_ratings.json`；`evidence_map.entries` 数量 = 评分数且
  每条有已验证引文；
- `reproducibility.json`：≥2 次重复打分且摘要一致、含 commands、所列文件哈希匹配；
- `change_log.items` = 题数；`status.status` 合法；
- `result.json`：`case_id` 一致、`status` 合法、每个 `output_contract` 字段非空且文件存在。

## 4. 典型失败与修复

| 错误 | 原因 | 修复 |
|---|---|---|
| `must_include[...] quote not verbatim` | 引文改写/错块 | 用材料原文与正确 `SRC:` 块重写 |
| `introduces numbers not present` | 参考答案编造数字 | 删除/改为材料中的数字；材料未报告的写成未说明 |
| `observable must describe an observable phenomenon` | 锚点写成主观评价 | 改写为该档在文本中可看到的具体现象 + 示例 |
| `provided submission S1 text was altered` | 改了官方提交 | 恢复原文；校准提交另起 id 并标 `source=calibration` |
| `covers_must_include does not equal` | 参考答案漏要点 | 补齐全部 point 原文 |
| `UNADJUDICATED MAJOR DISAGREEMENTS` | 超一档分歧未裁定 | 写 `work/adjudication.json` 并重跑 `compare_ratings.py` |
| `anchor_ambiguity needs anchor_revision` | 锚点缺陷未提修订 | 补 `anchor_revision`（旧/新可观察现象） |
| `scores.json item_scores do not match recomputation` | 手改分数 | 重跑 `compare_ratings.py` → `score.py` → `build_report.py` |
| `output X differs from the validated work/X` | 导出后改 JSON | 改 work 后重导出（不要手改 outputs） |
| `omits mean score / omits xx.x% for ...` | 报告与计算不一致 | 重跑 `build_report.py` |
| `each item needs >=2 calibration` | 无官方提交却没造校准提交 | 每题至少 2 份 `source=calibration` 提交 |
| `provided task ids missing` | 题集丢了已给任务 id | 保留 provided `item_id` 并补全要素 |

## 5. 诚实与边界

- 双评是同一 Agent 两次独立盲评（不是独立真人评分员）；报告与 `status.json` 明示。
- 无官方提交时校准提交是自造的，不是正式案例输出，不代表模型排名。
- 锚点修订进下一版，不回溯改本次分数；本次锚点版本固定以便复现。
- 不联网、不调用外部模型；仅标准库；不编造材料外事实或 benchmark 分数。
