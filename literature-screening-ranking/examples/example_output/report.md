# 文献筛选与智能排序报告

- case_id: `SYN-SELFCHECK-01`
- 研究问题: In adults with active ulcerative colitis, does faecal microbiota transplantation increase clinical remission compared with placebo or sham, in randomised controlled trials?
- 输入记录数: **8**（有限快照；未查询在线数据库，不声称全局召回，也未编造人工筛选）
- 决策分布: include **4** · maybe **2** · exclude **2**
- 层级分布: core 2 · method 1 · background 1 · none 4
- 合并组: 1 组发生合并（8 条 → 7 组）
- 人工复核队列: **1** 条

## 1. 排序结果（用户真正会先看的 top-k）

k = **3**（case input）。排序键（稳定、可复核）：`decision(include<maybe<exclude) -> score desc -> tier(core<method<background<none) -> confidence desc -> year desc -> source_rank asc -> record_id asc`

| top-k rank | canonical record | group | tier | score | members | title |
|---:|---|---|---|---:|---|---|
| 1 | `pub-1` | G006 | core | 99.75 | pub-1, preprint-1 | Faecal microbiota transplantation for ulcerative colitis: a randomised sham-controlled trial |
| 2 | `method-1` | G005 | method | 60.0 | method-1 | Reporting standards and risk-of-bias appraisal for trials of microbiota-directed therapies |
| 3 | `bg-1` | G001 | background | 19.5 | bg-1 | Global epidemiology of inflammatory bowel disease: a narrative review |

完整 include 顺序（按 canonical id）：`pub-1` > `method-1` > `bg-1`

## 2. 方法（为何可复核）

- **两阶段判断**：先按研究问题/对象/方法/证据/时间范围逐条判定 `include/maybe/exclude` 与 `core/method/background` 层级；再在同一套分数上排序。
- **相关性判断不靠标题关键词**：判据来自摘要/来源文本中的对象、设计、证据；标题有词但对象/方法不匹配 → 排除（见 §7 keyword traps）；标题没词但摘要直接对题 → 纳入并前移。
- **分数公式**（由结构化判断确定性计算，不手填总分）：`score = 14*directness(0-3) + 10*object_match(0-2) + 8*method_fit(0-2) + 6*evidence_strength(0-2) + 5*recency_fit(0-1) + 5*confidence(0-1)`，范围 0–100。
- **平局处理**：decision(include<maybe<exclude) -> score desc -> tier(core<method<background<none) -> confidence desc -> year desc -> source_rank asc -> record_id asc。
- **版本/重复合并**：strong identifier match (DOI / arXiv / PMID / PMCID) -> same work；same normalised title AND compatible first author or year -> same work；same title but different first authors without shared identifier -> NOT merged; ambiguity queue；agent hint (version_of / duplicate_of) honoured only with title similarity >= 0.55 or shared identifier；canonical = peer-reviewed published version > preprint > more complete metadata > better source rank > record_id。合并后一个 group 只占一个排位，canonical 优先正式发表版本。
- **冲突处理**：输入的互相矛盾标注/意见不取平均、不擅自裁定；默认升级人工复核（`maybe` + `needs_human_review`）；要覆盖必须写 `override_reason` 并给出证据。
- **每条理由可核验**：`evidence_log.json` 中每条 include 至少一句逐字引文 + 定位（`文件#bNNNN` 或 title/abstract），并记录命中的纳排条款与 reason codes。

## 3. 逐条筛选依据

| record | decision | tier | score | conf | reason codes | evidence quote (locator) | title |
|---|---|---|---:|---:|---|---|---|
| `pub-1` | include | core | 99.75 | 0.95 | direct_evidence, key_paper | “At week 8, clinical remission occurred in 24% of the FMT group versus 5% of the sham group” (sources/pub-1.txt#b0002) | Faecal microbiota transplantation for ulcerative colitis: a randomised sham-controlled trial |
| `preprint-1` | include | core | 93.0 | 0.8 | duplicate_version | “Randomised sham-controlled trial in adults with active ulcerative colitis; remission 24% v” (title/abstract) | Faecal microbiota transplantation for ulcerative colitis: a randomised sham-controlled trial |
| `method-1` | include | method | 60.0 | 0.8 | method_reference | “We present consensus reporting standards, a six-domain risk-of-bias appraisal checklist” (title/abstract) | Reporting standards and risk-of-bias appraisal for trials of microbiota-directed therapies |
| `bg-1` | include | background | 19.5 | 0.7 | background | “summarises the global incidence and prevalence of inflammatory bowel disease” (title/abstract) | Global epidemiology of inflammatory bowel disease: a narrative review |
| `trap-1` | exclude | none | 4.5 | 0.9 | wrong_population, wrong_outcome | “In dextran-sulfate-sodium-induced colitis in mice, donor microbiota transplantation reduce” (title/abstract) | Microbiota transplantation and remission in colitis: evidence from a mouse model |
| `maybe-1` | maybe | none | 58.0 | 0.4 | abstract_missing, metadata_incomplete | — | Microbiota transfer in ulcerative colitis: a pilot randomised study |
| `conflict-1` | maybe | none | 83.75 | 0.55 | conflicting_annotations | “FMT did not increase steroid-free remission at week 12 compared with placebo (18% vs 15%, ” (title/abstract) | Faecal microbiota transplantation in adults with ulcerative colitis: a second randomised trial |
| `cite-1` | exclude | none | 14.0 | 0.8 | wrong_method, not_primary_study | “We review mechanisms linking diet and gut microbiota to mucosal immunity in ulcerative col” (title/abstract) | Diet, microbiota and mucosal immunity in ulcerative colitis: a review |

逐条理由原文（`reason`）与全部引文见 `evidence_log.json` / `screening.json`。

## 4. 版本合并与重复导出

- **G006** canonical `pub-1` ← members `pub-1`(primary), `preprint-1`(preprint_version)；依据：metadata identifiers + title/author/year rule

## 5. 冲突与人工复核队列

- `conflict-1` (container `search09`, flags -) — conflict=True, decision=maybe, needs_human_review=True, queue=human_review；输入意见：[('R1', 'include'), ('R2', 'exclude')]

## 6. 缺失、不确定与遗漏说明

- Finite supplied snapshot only: every supplied record was screened; no live database queries, global recall, or fabricated human review is claimed.
- 元数据缺失：`maybe-1`(abstract)
- 待定（信息不足或冲突，留人工）：`maybe-1`, `conflict-1`
- 排除理由分布：not_primary_study=1; wrong_method=1; wrong_outcome=1; wrong_population=1
- 未检索范围：No records outside the supplied snapshot were retrieved; absence from this list is not evidence of absence in the literature.

## 7. 标题关键词偏差检查（仅用于报告，不参与打分）

- 标题与问题词面重叠≥2 但被排除（keyword traps）: `trap-1`, `cite-1`
- 标题词面重叠≤1 但被纳入: `bg-1`

## 8. 输入、范围与复核

- 输入提供了 criteria/annotation 相关字段（已保存到 `criteria_input`）：`searches[1].results[0].opinions[0].label`, `searches[1].results[0].opinions[1].label`, `eligibility_criteria`, `file:appraisal-guideline.md`
- 输入实际查询（未改写、未补造）：
  - `search01`: faecal microbiota transplantation AND ulcerative colitis AND randomised
  - `search09`: duplicate/conflict fixture (explicitly synthetic)
- 复跑：`python3 scripts/screen_rank.py --work /app/work && python3 scripts/assemble_outputs.py --input /input --work /app/work --output /app/output`；同一 judgments + 输入 → 同一排序（分数确定、平局键固定）。
- 局限：只筛选输入快照；未做在线检索/全文获取/人工双筛；`maybe` 与 `needs_human_review` 需要人确认；判断依据是输入摘要与来源文本，摘要缺失时标 `maybe` 而非武断排除。

