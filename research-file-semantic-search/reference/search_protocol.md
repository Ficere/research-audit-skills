# 检索协议（search_protocol）

## 1. 输入 → 查询计划

`query_plan.json` 是唯一的语义入口（模板见 `templates/query_plan.template.json`）。每个问题拆成：

| 部分 | 怎么写 | 例子 |
|---|---|---|
| `concepts[]` | 2–6 个概念；每个给 2–8 个变体（同义/缩写/全称/中英/参数名/单位/你读到的专有名词） | `{"name":"缓冲液配方","variants":["buffer recipe","缓冲液配方","Tris","NaCl","composition"]}` |
| `filters` | 硬约束（见 SKILL 速查）；缺字段即不满足；不放宽 | `{"project":"PRJ-A","year":2023,"file_type":"pdf","version":"latest"}` |
| `required_aspects` | 问题要求覆盖的要点（用于报告缺口，不参与硬过滤） | `["buffer components","pH value"]` |
| `must_include_all` / `must_include_any` | 查询级硬过滤（块/章节/标题中必须出现/任一出现） | `["Tris"]` |
| `candidate_blocks` / `candidate_docs` | 你读过的相关块/文档（语义相关但无字面重合时加权重） | `["D003:b0003"]` |

**变体怎么想**：同义词（buffer/缓冲液/配方）、缩写与全称（MTT/3-(4,5-dimethylthiazol-2-yl)-2,5-diphenyltetrazolium bromide）、中英互写、上下位词（acetic acid/乙酸/acetate）、拼写变体、参数/单位（pH 7.5/7.5）、人名/基因/材料名。**先看库里实际用词**：读 `documents.json` 的标题、`blocks.jsonl` 的章节标题和 1–2 个候选文件，再写变体。写不出更具体的变体时，用问题原词 + 常见中英互译兜底。

## 2. 脚本实际算法（可审计）

1. **硬过滤**：对每个文档逐个键比较（`apply_filters`），失败的写 `filter_audit.excluded[]`（`filter/required/doc_value/reason`）。只有通过全部过滤的文档进入检索；`field_missing` 不算通过。
2. **分词**：英文小写词（去停用词、轻量单复数归一）+ 中文二元组/短段单字；概念变体额外生成 `phrase:规范化短语` 以匹配整段短语。
3. **打分**：`score = BM25(块文本) + 3×概念覆盖率 + 1.2×短语加成 + 2×candidate 加权`。BM25 用全库 df/avgdl；覆盖率 = 命中概念数 / 概念总数；短语加成看变体是否出现在块文本/章节/标题。
4. **准入**：非 candidate 块必须 `覆盖率 ≥ 0.34` 或 `短语加成 > 0` 或 `BM25 ≥ 2.0`；标题块（`kind=heading`）只作定位、不作证据。
5. **去重**：同一作品内规范化文本相同（前 400 字）的块合并；优先 canonical/独立/高分；其余写入 `also_in`（含角色、版本、是否独立）。同作品最多 4 条、同文档最多 3 条、总 top-k 默认 8。
6. **片段**：块 ≤480 字整块作 quote；否则取与查询词重叠最高的一句，前后扩展至 ≤420 字且必须逐字出现在块中。记录 `quote_start/quote_end`（块文本内字符区间）。
7. **状态**：
   - 有命中且必需要点覆盖 → `answered`；有命中但要点缺失 → `partial`。
   - 无命中且 `passed==0` → `not_found`，`reason=filters_excluded_all_documents`，`filter_blockers={filter:reason: count}`。
   - 无命中但通过过滤的文档都无块 → `needs_review`（`no_searchable_text_after_filter`）。
   - 无命中且有无文本层/不可读文档 → `needs_review`（`no_match_but_unsearchable_documents_exist`），列出 `unsearchable_after_filter`。
   - 其他无命中 → `not_found`（`no_block_matched_query`）。
8. **放宽预览**：当过滤存在且结果非 answered 时，额外忽略过滤跑 top3，放 `relaxation_preview`（`used_as_answer=false`，带违反的过滤明细）。**它永远不是答案**，报告中单独标注。

## 3. 提高召回/精度的做法

- **召回不足**：补同义/中英变体；把问题里的实体名、材料名、方法名、缩写加入 variants；读 `documents.json` 的标题/元数据看实际写法；必要时读候选文件把关键句的块 id 加 `candidate_blocks`；检查 `filter_audit` 是否误排除了应该匹配的文档（元数据缺失 → 写 `metadata_overrides.json` 并重新抽取，而不是放宽问题）。
- **精度不足**：用 `must_include_all` 加硬词；把泛词（"study","data","analysis"）换成专有名词；`required_aspects` 写具体要点便于识别缺口；缩小 `filters`（项目/年份/批次/类型）；不要靠调高 top-k 解决噪声。
- **跨文件比较**：多个问题可以共享 concept；对「哪一版/哪个项目」类问题加 `version`/`project` 过滤，避免把副本/旧版当独立来源。
- **重复运行**：结果确定性排序（分数→独立→block_id）；相同输入+相同 query_plan 得到相同 hit 顺序与 quote 区间。

## 4. 命中记录字段（每条 hit）

`hit_id`（`Q1-H1`）、`rank`、`doc_id`、`path`、`title`、`sha256`、`ext/file_type`、`work_id`、`version`、`role`、`canonical_doc_id`、`independent`、`evidence_group`、`is_canonical`、`page`、`printed_page`、`section`、`block_id`、`block_kind`、`quote`、`quote_method`（`block_full`/`sentences`/`truncated`）、`quote_start`、`quote_end`、`first_sentence`、`context_before`、`context_after`、`score`、`score_breakdown`（bm25/coverage/phrase_bonus/candidate）、`concept_matches`、`matched_variants`、`also_in`、`provenance`（metadata provenance/extraction route）。

## 5. 例子（合成）

问题：「Which buffer recipe was used for the assay and where is the pH adjustment described?」，过滤 `project=PRJ-A`。

`query_plan` 给两个概念：缓冲液配方（`buffer recipe, 缓冲液配方, Tris, NaCl, composition`）与 pH 调节（`pH, HCl, adjust pH, 调pH`）。命中：`D003:b0005`（Procedure 段："Adjust pH to 7.5 with HCl and store at 4 C."）与 `D003:b0003`（Materials 段："Tris base 10 mM and NaCl 150 mM were dissolved in deionized water."）。报告 quote 逐字、`section=Buffer Recipe > Procedure`、sha256 前 12 位，并说明 canonical 版本与副本关系。
