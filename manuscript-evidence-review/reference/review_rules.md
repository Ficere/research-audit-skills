# 审查规则（manuscript-evidence-review v1.0.0）

## 1. 块锚定与引文
- 稿件归一化后按空行切成块（超长段落按句切 ≤1000 字符），每块 `B0001…` 带 section、字符起止、行号；引用参考段单独标 `is_reference`。
- finding 的 `location.block_id` 必须真实存在；`location.quote` 必须 ≥6 字符且是**该块文本的逐字子串**（空白/大小写/标点归一化后校验；中文标点同样归一）。
- 建议直接复制原句（10–200 字符）；短引文只在如 `p = 0.04` 这类可唯一定位的统计记号时使用。
- 绝对字符偏移（`char_start/char_end`）由 `validate.py` 计算并写入 `evidence.json`；如 Agent 填了 `char_start` 但与实际不符，只警告并记录实际值。
- 禁止编造引文/数字/参考文献；引文只来自稿件原文。

## 2. facet 与 coverage
- facet 优先级：`case.json` 的 `review_facets`/`facets`/`review_checklist`/`review_requirements` 等；没有则用默认 7 个：`citation_support`, `numeric_consistency`, `statistics_reporting`, `methodology`, `logical_consistency`, `reporting_norms`, `data_integrity`。
- 每个 facet 必须有 `coverage`：`{"checked": true|false, "notes": "实际检查了什么/结果/核对了哪些信号"}`。
- facet 状态（由 findings 与 checked 推导，不由 Agent 自填）：
  - `not_checked`：`checked=false`（即使有 findings 也报错 `findings_in_unchecked_facet`）；
  - `issues`：checked 且有非 needs_review 的 finding；
  - `needs_review`：checked 且只有 needs_review finding；
  - `pass`：checked 且无 finding。
- 有 finding 的 facet 不能 `checked:false`；`coverage` 不能有未定义的 facet（`unknown_coverage_facets`）；缺 facet 报 `facet_missing_in_coverage`。
- `notes` 为空只警告；强烈建议写「查了什么 + 核对了哪些预检信号 + 未采纳原因」。

## 3. finding 类型 / 严重度 / 必备字段
| type | 何时用 | 必备 |
|---|---|---|
| `fact_error` | 文本内可直接证伪的事实/数字错误（与原文/参考/计算矛盾） | quote, issue, evidence, suggested_revision |
| `citation_mismatch` | 引用标记/作者-年份与参考条目不符、引用不支持主张（仅基于稿件自身参考列表与正文） | 同上 |
| `statistics_issue` | 统计报告问题：缺检验名/统计量/df/效应量/CI、n 不一致、数字矛盾、多重比较/缺失数据处理未报告 | 同上 |
| `method_gap` | 设计/随机化/盲法/样本量/对照/分析计划未报告或不足 | 同上 |
| `insufficient_evidence` | 主张超出所给证据（如仅温室却称田间推广） | 同上 |
| `logical_gap` | 推理跳跃、因果过度、内部自相矛盾 | 同上 |
| `norm_issue` | 规范/披露缺失（数据可得性、资助、利益冲突、伦理/知情同意、图表 caption 等） | 同上 |
| `suggestion` | 纯改进建议（非错误） | 同上 |
| `needs_review` | 文本内无法确认、需要人/作者判断 | quote, issue, evidence, **question**；revision 可选 |

- severity：`critical`（可证实且可能推翻结论/重大真实性问题）、`major`（需实质修改）、`minor`（小修）、`info`（提示/待确认）。
- 每条必备：`finding_id`、`facet`、`type`、`severity`、`location{block_id,quote}`、`issue`、`evidence`；除 needs_review 外必须 `suggested_revision`（可执行：改哪句/补什么/怎么改）；`needs_review` 必须 `question`。
- 可选：`related_blocks`（存在才可）、`confidence` [0,1]、`suggested_revision`（needs_review）。
- **不得**：编造未出现内容；把“没写”写成“伪造”；把 needs_review 写成确定错误；把预检信号不经验证直接写成 finding；为凑数硬造问题（0 条 findings 合法）。

## 4. 预检信号（`checks.py`，不是 findings）
| kind | 含义 | 建议 finding type |
|---|---|---|
| `abstract_number_not_in_body` | 摘要百分比/数字在正文找不到 | statistics_issue / fact_error |
| `abstract_sample_size_not_in_body` | 摘要 n= 与正文不一致 | statistics_issue |
| `p_value_without_test` / `p_value_without_test_statistic` / `p_value_without_uncertainty` | p 值缺检验名/统计量/CI-效应量 | statistics_issue |
| `significance_without_uncertainty` | 用 significant 但无 p 值/CI | statistics_issue |
| `citation_marker_without_reference` | `[n]` 无参考条目 | citation_mismatch |
| `reference_never_cited` | 参考条目未被引用 | citation_mismatch / minor |
| `citation_marker_author_year_mismatch` | 正文 Name (Year) 与 [n] 的参考不符 | citation_mismatch |
| `figure_or_table_ref_without_caption` / `caption_never_referenced` | 图表引用与 caption 不对应 | norm_issue |
| `missing_disclosure` | 数据可得性/资助/利益冲突/伦理/局限性缺失 | norm_issue |
| `allocation_blinding_not_reported` | 有分组但未提随机化/盲法 | method_gap |
| `duplicate_sentence` | 长句重复 | data_integrity / suggestion |

用法：逐条回原文核实；真实且属于本题 facet → 写 finding（引文与信号一致）；误报/不在范围 → 不写，在 facet notes 写「已核对 Sxxx：…」。信号的 `numbers`（百分比/n/p 值/引用标记/参考 id/图表提及与 caption）可用于 coverage notes 与报告。

## 5. 状态与输出
- `result_status`：有未查 facet → `partial`；否则有非 needs_review findings → `issues_found`；否则仅 needs_review → `needs_review`；否则 `pass`。
- `summary`：`n_findings`、`by_severity`、`by_type`、`by_facet`、`n_needs_review`、`n_unchecked_facets`、各状态 facet 数。
- 契约字段映射见 `reference/data_model.md`；如契约有 `status` 字段，其值=review status（pass/issues_found/needs_review/partial），运行状态仍在 `run_status`（complete/partial）。
- 报告 `review_report.md` 必含：稿件来源与 sha、状态、facet 覆盖表、逐条 findings（位置/引文/issue/evidence/revision）、needs_review、未查/限制、预检信号说明、可复现。
