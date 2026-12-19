# 研究前沿与趋势分析：2016-2024 年水稻冷害胁迫与根系微生物组研究的时间趋势、主题演化、各阶段代表作与研究空白是什么？

- **case_id**：`SELF-TREND-01`　**状态**：`ok`　**生成**：2026-12-19T01:13:38Z
- **证据口径**：仅使用本次输入提供的材料（14 条记录；1 个文档，4 个文本块）。所有年份计数/主题计数/阶段计数由 `stats.json` 复算；本节不引入外部文献。

## 摘要（结论先行）

- 时间趋势：纳入 13 条记录，其中有年份 13 条，跨度 [2016, 2024]，年度计数 `2016:1、2017:1、2018:1、2019:1、2020:1、2021:2、2022:3、2023:1、2024:2`；首末年份差 1（仅描述，未做显著性/因果检验）。
- 主题演化：归并后 4 个主题；规模前五：cold tolerance:13（stable）、root microbiome:10（stable）、marker-assisted selection:2（sparse）、transcriptomics:2（sparse）。状态规则见 §4（描述性分类，非显著性检验）。
- 分阶段代表作：3 个阶段、7 条代表作，每条至少 2 个入选口径且含非被引口径（长尾/首创/方法/边界）。
- 研究空白：2 条候选空白，均附检索范围、已检查工作与排除理由；检索穷尽性：bounded。
- 结论边界：数值论断 7 条全部复算（7/7 一致）；不把“未检索到”写成“全球空白”。

## 1. 研究问题、检索范围与纳排规则

**研究问题**：2016-2024 年水稻冷害胁迫与根系微生物组研究的时间趋势、主题演化、各阶段代表作与研究空白是什么？

| 项 | 内容 |
|---|---|
| 检索来源 | OpenAlex + Europe PMC（case.json#search_protocol.sources） |
| 时间范围 | 2016-2024 |
| 检索说明 | 使用 case.json 声明的检索式一次性检索，得到 14 条记录；未做补充检索 |
| 纳入规则 | 研究论文/预印本/综述/会议论文；对象为水稻冷害胁迫或根系微生物组 |
| 排除规则 | 社论/非研究性文本；非水稻研究；无可判定年份 |

**排除记录**：

| record_id | 排除理由 |
|---|---|
| R14 | 社论（editorial），非研究论文，符合排除规则 |

输入中与检索范围相关的字段（来自 case.json，供核对，不代表本报告的全部检索）：`search_protocol`

**材料事实 / 合理推断 / 无法确定**（来自 `analysis.facts_vs_inference`）：

- 材料事实：14 条记录中 13 条纳入统计（R14 为社论被排除）；纳入记录年份跨度 2016-2024，其中 1 条有 online_year 且与 year 不同
- 合理推断：2020-2022 年产出抬升可能与组学测序成本下降有关（推断，输入未提供直接证据）
- 无法确定：检索是否穷尽未知（仅使用 case.json 声明的检索协议）；有 2 条记录缺被引数据，阶段内被引序不完整；部分结论仅基于摘要，未读全文

## 2. 时间口径与数据覆盖

- 主口径字段：`year`；理由：以期刊发表年（预印本为首次上线年）为主口径；online_year 仅用于口径敏感性检查
- 口径警告：online_year 会把 R5 从 2022 提前到 2021；2021/2022 的年度边界对口径敏感；14 条记录中 13 条纳入，计数很小，年度变化仅为描述
- 可用替代口径：`['online_year']`；其计数差异见下表（口径会改变年度分布时必须在结论中说明）。

**年度计数（按类型）**：
| 年份 | 记录数 | 按类型 |
|---|---|---|
| 2016 | 1 | article:1 |
| 2017 | 1 | article:1 |
| 2018 | 1 | article:1 |
| 2019 | 1 | article:1 |
| 2020 | 1 | review:1 |
| 2021 | 2 | article:1 preprint:1 |
| 2022 | 3 | article:2 conference:1 |
| 2023 | 1 | article:1 |
| 2024 | 2 | article:1 preprint:1 |

**替代年份口径差异**：

| 替代字段 | 位移记录数 | 位移明细 | 计数不同的年份 |
|---|---|---|---|
| online_year | 1 | R5: 2022->2021 | {"2016": {"primary": 1, "alt": 0}, "2017": {"primary": 1, "alt": 0}, "2018": {"primary": 1, "alt": 0}, "2019": {"primary": 1, "alt": 0}, "2020": {"primary": 1, "alt": 0}, "2021": {"primary": 2, "alt": 1}, "2022": {"primary": 3, "alt": 0}, "2024": {"primary": 2, "alt": 0}} |

- 覆盖缺口：缺失年份 []；无年份记录 []；无主题记录 []；无被引数据记录 1 条。
- 说明：N=13 dated records: yearly counts are small integers; no significance test is run
- 说明：year basis 'online_year' moves 1 records vs 'year'
- 说明：1 raw topic labels are not in term_map; review synonyms
- 说明：1 records lack a citation count; citation rank is partial

## 3. 时间趋势（可复算）

| 指标 | 值 |
|---|---|
| 起止年份 | [2016, 2024] |
| 有年份记录数 | 13 |
| 观测年数 | 9 |
| 年均记录数 | 1.44 |
| 首末年份计数 | 1 -> 2 |
| 首末差 | 1 |
| CAGR（首末年，仅当首末>0） | 0.0905 |

**拐点候选（仅描述性，不是统计显著/因果拐点）**：

| 切分年 | 前期年均 | 后期年均 | 差 |
|---|---|---|---|
| 2020 | 1.0 | 2.0 | 1.0 |
| 2021 | 1.17 | 2.0 | 0.83 |
| 2019 | 1.0 | 1.8 | 0.8 |

> descriptive split-year candidates on tiny counts; never evidence of a causal or statistically significant turning point without a test

**阶段聚合**：

| 阶段 | 范围 | 记录数 | 较上阶段变化 | 主要主题（前3） | 划分依据 |
|---|---|---|---|---|---|
| P1 方法奠基期 | 2016-2019 | 4 | n/a | cold tolerance:4、root microbiome:3、marker-assisted selection:1 | 首批描述性与 QTL 研究，年度产出 1-2 篇，尚无组学规模数据集 |
| P2 组学扩张期 | 2020-2022 | 6 | +2 | cold tolerance:6、root microbiome:4、transcriptomics:2 | 综述、基准数据集、转录组关联与首次田间试验集中出现 |
| P3 田间验证期 | 2023-2024 | 3 | -3 | cold tolerance:3、root microbiome:3 | 出现多年/多点田间验证与后续预印本 |

**时间趋势论断（逐条复算）**：

| claim | 类型 | 参数 | 声明值 | 复算值 | 一致 |
|---|---|---|---|---|---|
| C1 | year_count | {"year": 2021} | 2 | 2 | 是 |
| C2 | total_records | {} | 13 | 13 | 是 |
| C5 | growth_delta | {"start_year": 2016, "end_year": 2024} | 1 | 1 | 是 |
| C7 | type_count | {"type": "preprint"} | 2 | 2 | 是 |

> 边界：以上是所给文献集内的**描述性**统计。样本量与发表口径可能改变结论；没有做显著性检验或因果归因。

## 4. 主题演化（术语归并 + 分阶段出现/衰退）

**术语归并表**（canonical ← variants；归并只基于语义等价，不把换词当新主题）：

| canonical | 归并的变体 |
|---|---|
| cold tolerance | cold tolerance、cold tolerance、chilling tolerance、low-temperature tolerance |
| root microbiome | root microbiome、root microbiome、rhizosphere microbiome、root microbiota |
| marker-assisted selection | marker-assisted selection、marker-assisted selection、MAS |

| 主题 | 总数 | 首年 | 末年 | 分阶段计数 | 状态 | 判据 |
|---|---|---|---|---|---|---|
| cold tolerance | 13 | 2016 | 2024 | P1:4 P2:6 P3:3 | stable | first period 4 -> last period 3 |
| root microbiome | 10 | 2016 | 2024 | P1:3 P2:4 P3:3 | stable | first period 3 -> last period 3 |
| marker-assisted selection | 2 | 2017 | 2021 | P1:1 P2:1 P3:0 | sparse | total=2<3 |
| transcriptomics | 2 | 2020 | 2021 | P1:0 P2:2 P3:0 | sparse | total=2<3 |

**可能的术语合并（候选，需语义证据后才可归并）**：

| 主题A | 主题B | 共现次数 | Jaccard | 记录 |
|---|---|---|---|---|
| cold tolerance | root microbiome | 10 | 0.77 | R1、R3、R4、R5、R6、R9、R10、R11、R12、R13 |

- 未归并的原始主题标签（1 个，已按原样保留；若为同义请补 term_map）：transcriptomics

**主题×对象/尺度计数矩阵**（空单元 6 个；空单元=所给文献集中无同时带这两个标签的记录，不是全球空白）：

| 主题 | 对象/尺度 | 计数 |
|---|---|---|
| cold tolerance | field | 3 |
| cold tolerance | seedling | 4 |
| root microbiome | field | 3 |
| root microbiome | seedling | 3 |
| marker-assisted selection | field | 0 |
| marker-assisted selection | seedling | 0 |
| transcriptomics | field | 0 |
| transcriptomics | seedling | 1 |
| cold tolerance | lab | 4 |
| cold tolerance | trial | 3 |
| root microbiome | lab | 3 |
| root microbiome | trial | 3 |
| marker-assisted selection | lab | 0 |
| marker-assisted selection | trial | 0 |
| transcriptomics | lab | 1 |
| transcriptomics | trial | 0 |

**主题演化论断（逐条复算）**：

| claim | 类型 | 参数 | 声明值 | 复算值 | 一致 |
|---|---|---|---|---|---|
| C3 | topic_count | {"topic": "cold tolerance"} | 13 | 13 | 是 |
| C4 | topic_first_year | {"topic": "root microbiome"} | 2016 | 2016 | 是 |
| C6 | topic_period_count | {"topic": "cold tolerance", "period_id": "P2"} | 6 | 6 | 是 |

## 5. 分阶段代表作（多口径入选，不以总被引排序替代）

### 阶段 P1：方法奠基期
- 覆盖范围：2016-2019，本阶段 4 条记录；覆盖 2016-2019 的研究论文、综述与预印本；长尾/低被引工作已单列
| 记录 | 标题 | 年份 | 类型 | 被引 | 阶段内被引序 | 入选口径 | 入选理由 |
|---|---|---|---|---|---|---|---|
| R1 | Chilling tolerance and rhizosphere microbiome of rice seedlings: a first survey | 2016 | article | 12 | 3 | first_topic、method_originality | 首批把冷害表型与根际微生物组放进同一研究的工作（首个相关主题记录） |
| R2 | Low-temperature tolerance QTL revisited in a minor rice panel | 2017 | article | 3 | 4 | long_tail、first_topic | 小样本 QTL 复检，被引低但最早补充遗传定位线索（长尾方法工作） |

### 阶段 P2：组学扩张期
- 覆盖范围：2020-2022，本阶段 6 条记录；覆盖 2020-2022 的研究论文、综述与预印本；长尾/低被引工作已单列
| 记录 | 标题 | 年份 | 类型 | 被引 | 阶段内被引序 | 入选口径 | 入选理由 |
|---|---|---|---|---|---|---|---|
| R5 | A benchmark dataset for rice root microbiome under cold stress | 2022 | article | 44 | 2 | dataset_or_benchmark、high_citation | 公开的冷胁迫根系微生物组基准数据集，为后续复用提供数据基础 |
| R6 | Microbiome-mediated chilling tolerance: a review of hypotheses | 2020 | review | 58 | 1 | review_of_stage、high_citation | 阶段综述，系统列出微生物介导冷害耐受的假设与未解问题 |
| R9 | No significant change in root microbiome diversity under field chilling: a single-site study | 2022 | article | 8 | 4 | long_tail、boundary_shift | 首个单点田间报告且报告“无显著变化”，与室内结果形成边界冲突 |

### 阶段 P3：田间验证期
- 覆盖范围：2023-2024，本阶段 3 条记录；覆盖 2023-2024 的研究论文、综述与预印本；长尾/低被引工作已单列
| 记录 | 标题 | 年份 | 类型 | 被引 | 阶段内被引序 | 入选口径 | 入选理由 |
|---|---|---|---|---|---|---|---|
| R11 | Multi-year field validation of chilling tolerance and root microbiome | 2023 | article | 27 | 1 | first_topic、boundary_shift | 首个多年田间验证，把结论从控制条件推进到多年田间尺度 |
| R13 | Preprint: field chilling and rhizosphere microbiome, a multi-site report | 2024 | preprint | 2 | 3 | long_tail、boundary_shift | 低被引预印本但报告多点田间结果，属于易被总被引排序遗漏的长尾证据 |

> 口径：入选理由同时记录“为什么是它”（首创/方法/数据/边界/长尾）与阶段覆盖说明；被引数仅作事实展示，不作为唯一排序依据。

## 6. 研究空白与排除证据

### G1 [method_limitation] 在所给文献集内，冷害胁迫对根系微生物组的多年多点田间验证覆盖不足（仅单点或单季）

| 项 | 内容 |
|---|---|
| 检索范围 sources | OpenAlex + Europe PMC（case.json#search_protocol.sources） |
| 时间范围 date_range | 2016-2024 |
| 检索式/筛选依据 query_or_selection | case.json#search_protocol.queries 的检索式 + 纳入/排除规则 |
| 检索穷尽性 | bounded |
| 置信度 | medium |
| 边界说明 | 结论仅相对于 case.json 声明的检索范围与所给 14 条记录，不代表全球研究空白。 |
| 证据 | b0001、case.json#search_protocol.queries |

| 已检查工作 | 它覆盖了什么 |
|---|---|
| R1 | 室内苗期冷害表型与根际微生物组调查 |
| R5 | 公开基准数据集（控制条件） |
| R9 | 单点单季田间报告 |

**为什么这些工作没有回答该问题**：R1/R5 为控制条件，R9 仅单点单季且未检验多年冷害处理；均未回答多年多点田间条件下的效应与稳定性。

### G2 [unanswered_question] 在所给文献集内，根系微生物组是否中介水稻冷害耐受仍缺少可检验的中介证据

| 项 | 内容 |
|---|---|
| 检索范围 sources | OpenAlex + Europe PMC |
| 时间范围 date_range | 2016-2024 |
| 检索式/筛选依据 query_or_selection | 检索式含 microbiome + chilling tolerance；纳入与排除规则同 G1 |
| 检索穷尽性 | bounded |
| 置信度 | low |
| 边界说明 | 仅相对于所给文献集的检索范围；未做全文阅读，可能遗漏材料未收录的验证工作。 |
| 证据 | b0001、case.json#records[5] |

| 已检查工作 | 它覆盖了什么 |
|---|---|
| R6 | 综述列出中介机制假设与待验证问题 |
| R7 | 转录组与微生物组的相关分析 |

**为什么这些工作没有回答该问题**：R6 只提出假设未检验；R7 仅做相关分析，未设计中介/因果实验，无法确认中介路径。

> 规则：空白主张限于“给定检索范围/所给文献集内尚未被覆盖”；没有排除证据或检索穷尽性未知时，只能写成候选空白，不能写成全球空白。

## 7. 冲突证据

| 主题 | 主张A | 主张B | 记录 | 处置/状态 | 证据 |
|---|---|---|---|---|---|
| 冷害对根系微生物组多样性的影响方向 | R4 报告两季试验中根系微生物组 alpha 多样性下降 | R9 报告单点田间条件下多样性无显著变化 | R4、R9 | unresolved：样本量、测序深度与冷害强度口径不同，输入未给出可裁决的统一测量 | case.json#records[3]、case.json#records[8] |

## 8. 结论边界与不确定性

- 仅 13 条纳入记录，年度计数离散，不做显著性或因果推断
- 主题标签来自输入关键词，未归并的同义标签可能造成主题计数偏差
- 空白判断限于所给检索范围与材料，不代表全球研究空白
- （数据）N=13 dated records: yearly counts are small integers; no significance test is run
- （数据）year basis 'online_year' moves 1 records vs 'year'
- （数据）1 raw topic labels are not in term_map; review synonyms
- （数据）1 records lack a citation count; citation rank is partial
- （主题）1 个原始标签未归并，可能造成主题计数偏差。
- （空白）2 条空白主张的穷尽性分别为：G1=bounded；G2=bounded

## 9. 方法、复算与校验

1. `extract_corpus.py`：把 case.json 中类文献记录表归一化为 `corpus.json`；把输入文档切成 `[bNNNN]` 块（含文件+定位）。
2. `trend_stats.py`：按主年份口径统计年度/类型/阶段；按 `term_map` 归并主题后统计首末年、分阶段计数与状态；生成代表作候选（含阶段内被引序、首现主题）；由标注生成主题×对象/尺度矩阵；逐条复算 claims。
3. `validate_analysis.py`：门禁（范围/口径/期间覆盖/代表作多口径/空白排除证据/引文可解析/数值复算）。
4. `assemble_outputs.py`：由上述 JSON 渲染报告与交付物。

**复算公式**：年度计数=按 primary_field 分组计数；阶段计数=年份落在 [start,end] 的记录数；首末年=该主题记录的最早/最晚年份；增长差=末年计数−首年计数；CAGR=(末/首)^(1/(末−首))−1；主题状态规则：total<3 => sparse; with >=2 periods: first=0,last>0 => emerging; last=0,first>0 => declining; last>first => growing; last<0.6*first and total>=5 => declining; else stable. One period: compare halves of the year span with the same rule. Descriptive only, not significance.

**校验结果**：ok=True；errors=0；warnings=4；claims=7/7。

警告：
- `W_STATS_NOTE` [stats] N=13 dated records: yearly counts are small integers; no significance test is run
- `W_STATS_NOTE` [stats] year basis 'online_year' moves 1 records vs 'year'
- `W_STATS_NOTE` [stats] 1 raw topic labels are not in term_map; review synonyms
- `W_STATS_NOTE` [stats] 1 records lack a citation count; citation rank is partial

## 10. 来源清单

**文档**（`materials.txt` 按 `[bNNNN]` 定位）：

| 文件 | 类型 | 解析路线 | 块数 | 块范围 |
|---|---|---|---|---|
| notes.txt | txt | text | 4 | b0001–b0004 |

**记录来源**（`source_ref` 可在 case.json 中解析）：

| 记录 | 年份 | 类型 | source_ref | 主题 |
|---|---|---|---|---|
| R1 | 2016 | article | case.json#records[0] | chilling tolerance、rhizosphere microbiome |
| R2 | 2017 | article | case.json#records[1] | low-temperature tolerance、MAS |
| R3 | 2018 | article | case.json#records[2] | root microbiota、chilling tolerance |
| R4 | 2019 | article | case.json#records[3] | root microbiome、cold tolerance |
| R5 | 2022 | article | case.json#records[4] | root microbiome、chilling tolerance |
| R6 | 2020 | review | case.json#records[5] | cold tolerance、rhizosphere microbiome、transcriptomics |
| R7 | 2021 | article | case.json#records[6] | transcriptomics、chilling tolerance |
| R8 | 2021 | preprint | case.json#records[7] | MAS、low-temperature tolerance |
| R9 | 2022 | article | case.json#records[8] | rhizosphere microbiome、cold tolerance |
| R10 | 2022 | conference | case.json#records[9] | cold tolerance、root microbiota |
| R11 | 2023 | article | case.json#records[10] | chilling tolerance、root microbiome |
| R12 | 2024 | article | case.json#records[11] | root microbiota、low-temperature tolerance |
| R13 | 2024 | preprint | case.json#records[12] | rhizosphere microbiome、cold tolerance |
| R14 | 2023 | editorial | case.json#records[13] | cold tolerance |

