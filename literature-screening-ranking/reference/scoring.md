# 打分与排序细则（scoring）

## 1. 公式

```
score = 14*directness + 10*object_match + 8*method_fit + 6*evidence_strength + 5*recency_fit + 5*confidence
```

| 分项 | 范围 | 0 | 1 | 2 | 3 |
|---|---|---|---|---|---|
| `directness` | 0–3 | 完全无关 | 间接/仅背景 | 高度相关但需外推 | 摘要直接回答研究问题（同对象/设计/结局） |
| `object_match` | 0–2 | 对象/人群不匹配 | 部分/相邻对象 | 完全匹配 | — |
| `method_fit` | 0–1→0–2 | 设计不匹配 | 相邻设计 | 正是问题所需设计 | — |
| `evidence_strength` | 0–2 | 无结果/无证据 | 初步/间接/单一小样本 | 有明确结果/对照/统计 | — |
| `recency_fit` | 0–1 | 超范围/无法判断/不适用 | 在输入时间范围内或近期 | — | — |
| `confidence` | 0–1 | 无把握 | … | … | 1=完全有把握；缺摘要/歧义/冲突应低 |

最高 14*3+10*2+8*2+6*2+5+5 = 100。

**职责分离**：`directness`/`object_match`/`method_fit`/`evidence_strength` 描述文献与该问题的关系；
`confidence` 描述“我对这次判断有多确定”（证据不足、摘要缺失、冲突时应低）。不要把 confidence
当成文献质量分。`recency_fit` 在时间范围不适用（如问题不限年份）时给 1。

## 2. 算例（合成示例，不是正式案例）

| 记录 | decision | tier | d | o | m | e | r | conf | score |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| pub-1（成人 UC 的 RCT，有缓解率） | include | core | 3 | 2 | 2 | 2 | 1 | 0.95 | 42+20+16+12+5+4.75 = **99.75** |
| method-1（报告规范/偏倚清单） | include | method | 1 | 2 | 2 | 1 | 0 | 0.80 | 14+20+16+6+0+4 = **60.00** |
| bg-1（流行病学叙述综述） | include | background | 0 | 1 | 0 | 1 | 0 | 0.70 | 0+10+0+6+0+3.5 = **19.50** |
| trap-1（标题有词，但小鼠模型） | exclude | none | 0 | 0 | 0 | 0 | 0 | 0.90 | **0.00** |
| maybe-1（无摘要的 pilot RCT） | maybe | none | 2 | 2 | 1 | 0 | 0 | 0.40 | 28+20+8+0+0+2 = **58.00** |

排序结果：include 组按分数 → `pub-1`(99.75) > `method-1`(60.0) > `bg-1`(19.5)；然后 maybe
（`maybe-1` 58.0、`conflict-1`…）、最后 exclude。`top_k` 仅含 include group（k=3 时即前三）。

## 3. 平局与并列

排序键链（写进 `screening.json.scoring.tie_breaker` 与报告）：

```
decision(include=0 < maybe=1 < exclude=2)
 -> score 降序
 -> tier(core=0 < method=1 < background=2 < none=3)
 -> confidence 降序
 -> year 降序（缺失视为 0）
 -> source_rank 升序（缺失视为极大）
 -> record_id 升序（稳定、确定）
```

分数相同必须能由该链复算；不要临时随机排序或手调次序。若确实希望某篇前移，应修改其结构化
判断（例如 directness/object_match/confidence）并在 `reason` 中解释，而不是直接改顺序。

## 4. k 与 top-k

- 输入有 k 时优先用（`input_model.json` 的 `k` 字段，或 `--k` 参数）；没有则
  `k = min(10, n_include)`。
- `ranking.json.ranked_ids`：所有 include group 的 canonical 顺序。
- `ranking.json.top_k`：前 k 个 include group（rank=1..k）。
- 若 `n_include == 0`：`ranked_ids=[]`、`top_k=[]`、`status="partial"`，报告说明原因（仍交付
  全量 screening 与排除理由）。
- 在报告里注明 `k_basis`（case input / override / default）。

## 5. 结果自检示例（False-negative / False-positive 排查）

- 若一个 include 的 `directness=3` 但 `object_match=0`：自相矛盾（对象不匹配不可能直接回答），
  应改判为 exclude 或降低 directness。
- 若 exclude 的 `directness≥2`：要么理由（wrong_population/outcome）说明是部分匹配，要么改 maybe；
  检查是否为了压待定区而错排。
- 若 include 的 `evidence_strength=2` 但引文只有标题、没有结果句：证据强度最多 1，或改 maybe。
- 冲突记录：`needs_human_review=true` 且 `decision="maybe"`；不要通过拉高 confidence 绕过。
- 预印本/正式版：两条的 decision/tier 应基本一致；不一致时在 reason 里解释（如预印本无结果数据）。
