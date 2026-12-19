# 时间口径、阶段划分、代表作与主题归并规则

## 1. 时间口径（`time_basis`）

先看 `corpus.json.records[].years` 实际有哪些年份字段：`year`（发表年）、`online_year`（在线优先）、
`print_year`（见刊年）、`preprint_year`（预印本上线）。没有字段时只能按 `year` 并写明来自记录/材料。

选择规则：
1. 优先选择**输入明确声明**的口径（case.json 的检索协议常写 `date_range`/`year_basis`）；
2. 否则选覆盖最完整、与检索范围一致的字段（通常是 `year`）；
3. `alternate_fields` 列出其余字段，并在 `caveats` 说明：换成它会把哪些记录移到哪一年
   （`stats.year_field_discrepancies` 列出 `moved_records` 和 `years_with_different_counts`）；
4. 预印本与正式发表并存时：同一工作不要在语料中重复计数，除非输入明确是两条独立记录；在 caveats 说明。

**不能做**：把不同口径混在一个年度计数里；跳过缺失年份不说；把「在线年 vs 见刊年」的差异说成产出变化。

## 2. 阶段划分（`periods`）

- 依据来自数据或研究史：年度计数的平台期/抬升、关键技术或事件（需材料证据）、主题首现/消失年份；
- 边界必须首尾相接、覆盖全部有记录年份、每段至少 1 条记录（校验门禁）；
- 每段写 `rationale`（≥5 字）说明「为什么在这里切」；不要按等距年份机械切分而不给依据；
- ≥4 个不同年份且 ≥6 条记录时至少 2 段；≤3 个年份或极少记录时 1 段并在 limitations 说明；
- 段数与语料规模匹配：小语料（<20 条）2–4 段；>50 条可到 5–6 段；>6 段会提示 W_PERIODS_MANY。

## 3. 主题归并（`term_map`）

- 目标是「**同一概念的不同写法**」：同义词、缩写（MAS = marker-assisted selection）、单复数、拼写变体、
  中英译名；同一 canonical 的变体列表包含 canonical 自身也可以（脚本会并入）。
- 归并证据：输入的同义/别名表、记录摘要/关键词中明示等价、领域公认缩写。不要因为两个词**共现多**
  就把它们合成一个主题（共现多可能是不同概念的组合，`stats.merge_candidates` 仅是候选）。
- 合并/分裂的证据写进报告：`topics[].variants`、`merge_candidates`（cooccurrence/Jaccard/记录）；
  术语漂移（旧词→新词）在 `analysis.topics` 的归并表与报告中说明「何时换词、依据什么说等价」。
- 未归并的原始标签保留在 `unmapped_terms`，并在限制中说明可能偏差；太泛的词（如 `rice`、`review`）
  可放 `ignore_terms`，但不要忽略掉真正的主题信息。

## 4. 代表作口径（`representative_stages[].representatives[]`）

不用「总被引前几名」代替代表作。每条至少 2 个口径，且至少 1 个非被引口径：

| 口径 | 含义 | 何时用 |
|---|---|---|
| `first_topic` | 该主题（或作品核心贡献）在语料中的首次出现 | 里程碑/概念/方法首创 |
| `method_originality` | 新方法、新装置、新协议（材料/摘要有证据） | 方法首创，即使被引低 |
| `dataset_or_benchmark` | 公开数据/基准/资源 | 被后续大量复用 |
| `review_of_stage` | 阶段综述/共识/框架 | 代表阶段图景 |
| `long_tail` | 低被引但提供独特证据/边界的重要工作 | 防止漏掉长尾；全篇至少 1 条 |
| `boundary_shift` | 把结论推到新对象/尺度/条件（室内→田间、单点→多点） | 阶段转折 |
| `high_citation` | 阶段内被引高（仅作事实参考，不能单独使用） | 与其它口径并用 |
| `other_non_citation` | 其它非被引依据（写清在 reasons） | 领域特定理由 |

- 选之前看 `stats.representative_stages[].candidates`：含 `citation_rank_in_stage`、`is_top_cited`、
  `first_year_topics`、`topics`、`type`、`citations`（缺被引为 null）。
- 每个阶段写 `coverage_note`：覆盖了哪些类型/子方向，**没覆盖什么**（例如「预印本未覆盖」「仅覆盖英文记录」）。
- 被引数据缺失时不要编造，`citation_rank_in_stage` 仅按有数据的记录排序并在报告/限制里说明。

## 5. 主题状态分类（脚本自动，描述性）

`stats.topics[topic].status`：
- `total < 3` → `sparse`；
- ≥2 个阶段时比较首阶段与末阶段计数：首 0 末 >0 → `emerging`；末 0 首 >0 → `declining`；
  末 > 首 → `growing`；末 < 0.6×首且 total≥5 → `declining`；否则 `stable`；
- 1 个阶段时用年份跨度中点分前后两半，同规则。
这是经验规则，不是统计显著性或领域定论；报告中必须称「按统一规则分类」，并列出 `status_reason`。

## 6. 趋势/拐点表述

- 只写「年度计数」「首末差」「阶段差」「年均」等可复算量；`changepoint_candidates` 是**候选切分年**
  （比较前后期年均），不是已证明的拐点；小语料下必须在报告中标注「描述性，未做检验」。
- 因果语言（「因为 A 导致 B」）除非材料给出直接证据，否则写成推断并放进 `facts_vs_inference.inferences`。
- 「产出增加」要区分真实增长与口径/检索范围变化：对照 `time_basis.caveats`、`year_field_discrepancies`、
  `scope.exclusion_rules` 后再说。
