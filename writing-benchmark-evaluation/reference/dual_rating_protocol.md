# 双评、一致性、裁定与失败类型协议（reference）

## 1. 两次独立盲评（同一 Agent 内的可执行双评）

1. **Pass A**：读题面、锚点、提交文本；按维度逐档对照锚点可观察现象；给每档写提交中的
   **逐字引文**证据与失败类型；写入 `work/rater_a.json`（`pass_order:"first"`）。
2. **Pass B**：从头按锚点重评，**不复制** A 的档位/理由/note；可以更严格或更宽松，但每个
   档位都必须有引文证据；写入 `work/rater_b.json`（`pass_order:"second"`）。
   - 若环境支持，可用新的子会话 / 另一个模型做 B 以增强独立性（在 `independence_note` 说明）。
   - 两份文件都必须 `blind_to_other: true`；A 与 B 的评分键集完全一致。
3. 这是**同一 Agent 的两次盲评**，不是独立真人评分员；一致性统计用于检验锚点可操作性、
   发现锚点缺陷与定位分歧来源，不等同于人工标注一致性（在报告中声明）。

## 2. 一致性指标（`compare_ratings.py` → `agreement.json`）

- 精确一致（exact）：A=B 的比例；
- 相邻一致（adjacent/≤1 档）：|A−B|≤1 的比例；
- 平均绝对差（mean_abs_diff）与最大差；
- **二次加权 Cohen's kappa**（权重 `(i−j)²/k²`，`k = max−min`）；无方差时返回 null 并注明；
- 按维度 + 总体；列出主要分歧（|A−B|≥2）与轻微分歧（=1）；
- 记录 `adjudicated_pairs`、`unadjudicated_major`。

## 3. 裁定协议（`work/adjudication.json`）

| 步骤 | 要求 |
|---|---|
| 触发 | 每个主要分歧（|A−B|≥2）都必须裁定；轻微分歧可选 |
| 证据 | `resolution.evidence` 至少一条提交逐字引文 |
| 结论 | `resolution.final_level` 在刻度内；`resolution.rationale` ≥25 字符、依据原文与锚点 |
| 原因 | `cause` ∈ prompt_ambiguity / reference_gap / anchor_ambiguity / execution_error / rater_error / other |
| 锚点缺陷 | `cause=anchor_ambiguity` → 必须有 `anchor_revision {dimension, level, issue, revised_observable}` |
| 原则 | **锚点缺陷改锚点（下一版），不改本次分数**；题面缺陷改题面；参考答案缺陷补变体/错误；执行缺陷归到候选稿并反馈 |
| 之后 | 重新运行 `compare_ratings.py`（通过后写 `final_ratings.json`）→ `score.py` → `build_report.py` |

**常见 cause 判定**：
- `prompt_ambiguity`：两名评分员对“格式/引用/必需要点是否要求”理解不同（题面没写清）；
- `reference_gap`：参考答案只给一种写法，评分员无法判断另一种合法写法是否可接受；
- `anchor_ambiguity`：同一份答案按锚点该档的文字可以落在两档（现象描述重叠/不可观察）；
- `execution_error`：候选稿确实缺要点/错事实，分歧来自一方看漏；
- `rater_error`：评分员误用锚点或引文找错；
- `other`：需说明。

## 4. 锚点修订（`anchor_revisions.json`）

- 来源：`cause=anchor_ambiguity` 的裁定中的 `anchor_revision`；
- 内容：`revision_id`、`dimension`、`level`、`issue`、`old_observable`（来自本次
  `anchors.json`）、`revised_observable`、`evidence_pair`（A/B/最终档）、
  `status: proposed_for_next_anchor_version`；
- 版本：`anchors_version_used` = 本次锚点版本；`proposed_version` = `anchors-v2-proposed`；
- 不回溯：本次 `anchors.json` 与本次分数保持不变（可复现）。

## 5. 失败类型与改进建议（`failure_analysis.json`）

| failure_type | 中文 | 改进方向（输出到报告/建议） |
|---|---|---|
| `none` | 无失败 | — |
| `prompt_ambiguity` | 题面缺陷 | 改题面：补输入/格式/字数/引用/必需要点/完成判定 |
| `reference_gap` | 参考答案缺陷 | 补可接受变体与不可接受错误清单 |
| `anchor_ambiguity` | 评分锚点缺陷 | 把该档写成可观察现象并修订锚点（下一版） |
| `execution_error` | 执行/写作失败 | 候选稿问题：按题面与锚点反馈，保留失败样本 |
| `rater_error` | 评分员错误 | 评分员校准/复核证据引用 |
| `other` | 其他 | 人工复核后归入四类之一 |

- 评分档位 `< max` 必须给非 `none` 失败类型；`== max` 必须 `none`；
- 非 `execution_error` 的类型必须写 `note`；
- `score.py` 统计双评合计次数、逐题主导失败类型与总体建议；
- 报告逐题给出得分、证据引文、失败类型与建议，并给出总体失败类型表。

## 6. 评分公式与示例

`score_percent = Σ_d weight_d·(level_d − min) / (Σ_d weight_d·(max − min)) × 100`

默认 5 维度等权、刻度 0–3：全 3 档 = 100%；某档 2 分则少 `1/15×100 = 6.67%`。
自检示例：W1 的 S1（3,2,3,3,3）= 93.33%，S2（2,1,1,1,2）= 46.67%，题均分 70.0%。
