# 查询规划与关键词扩展（Query planning & term expansion）

## 1. 概念拆解

把研究问题拆成 **2–5 个概念**；每个概念是能独立检索的「对象 / 干预 / 结局 / 人群 / 方法 / 限定」。
优先级：case.json 的 `concepts` > case.json 的 `keywords`/`synonyms` > 脚本派生。

脚本派生（`read_case.derive_concepts`，无模型、确定性）：
1. 在介词/连词/疑问词/常见动词处切分问题（of/on/in/for/to/between/and/does/what/how/reduce/effect…）；
2. 每段保留内容词（去掉停用词与元词），段内 ≤3 个词 → 组成一个概念短语（如 `blood pressure`、`older adults`）；
   更长的段拆成相邻二元组；
3. 去重、保序、最多 8 个概念。

例子：「Does supervised exercise reduce blood pressure in older adults, and what is the dose-response?」
→ `supervised exercise` / `blood pressure` / `older adults` / `dose-response`。
派生不完美时，**在 `$W/case_brief.overrides.json` 里写正确的 `concepts`**（推荐的正式做法）。
每个概念应至少有 3–8 个检索词；太宽的概念（如 `older`）要限定为短语（`older adults` 等）。

## 2. 关键词扩展（`query_expansion.json`）

对每个概念的每个词自动生成并可核查：
- 单复数（多词只变最后一个词）；连字符 ↔ 空格（`dose-response` ↔ `dose response`）；
- 英美拼写（ise ↔ ize）；
- `case.json` / 词表文件（文件名含 synonym/lexicon/concept/terms 等）中的同义词、缩写/全称；
- 手工补充：在 `case_brief.overrides.json` 的 `synonyms` 写 `{"term": ["variant1", "variant2"]}`
  （term 用**小写**，匹配概念里的词或词内子串），或直接改 `concepts[].terms`。

**同义词归到正确概念**：`hypertension` 应归 `blood pressure`；`elderly`/`seniors` 归 `older adults`；
错放会虚高概念覆盖或造成漏检。扩展后可打开 `query_expansion.json` 抽查。

## 3. 多轮查询

| 轮次 | 目标 | 构造 |
|---|---|---|
| R1 核心 | 精确召回核心文献 | 每概念取主词 2–3 个，概念间 AND、概念内 OR |
| R2 扩展 | 提高召回 | 每概念扩展到最多 8 个同义词/变体；必要时加入更宽的近义词 |
| R3 缺口 | 补覆盖缺口/关键词 | 去掉最窄的概念（放宽）；附 `next_round_terms.json`（audit 产生的缺口词或 seed 标题） |
| R4 seed | 定点找关键文献 | 按关键文献的完整标题/DOI 构造查询；命中后可用其参考文献/被引扩展 |

**停止规则**（写进 `query_plan.stop_rules`）：
- 某库一轮新增的 unique included < 5%；
- 最近一轮新增 included = 0；
- 所有概念组各 ≥3 条 included 或查询预算用完；
- 超过 `max_queries` 时把未执行查询标为未执行（`coverage_audit.planned_but_not_executed_round1`）。

## 4. 各库查询语法与端点

| 库 | 端点 | 核心语法 | 备注 |
|---|---|---|---|
| OpenAlex | `https://api.openalex.org/works` | `filter=title_and_abstract.search:(A AND B),from_publication_date,to_publication_date; per-page; select` | 用 `title_and_abstract.search` 保精度；召回不足再加 `fulltext.search` |
| Crossref | `https://api.crossref.org/works` | `query.bibliographic=<terms>; rows; filter=from-pub-date,until-pub-date` | 模糊检索；用 `select` 限字段；`cursor=*` 翻页 |
| Europe PMC | `https://www.ebi.ac.uk/europepmc/webservices/rest/search` | `query=(A OR B) AND (C); format=json; pageSize; resultType=core` | `TITLE_ABS`/`FIRST_PDATE` 字段；`cursorMark` 翻页 |
| PubMed | `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi` | `term="A"[Title/Abstract] AND ...; retmax; retmode=json` → `esummary`/`efetch` | 3 req/s；先 esearch 拿 PMID 再取题录/摘要 |
| Semantic Scholar | `https://api.semanticscholar.org/graph/v1/paper/search` | `query; year; limit; fields=...` | 限流紧；429 退避重试，失败记录 |
| arXiv | `http://export.arxiv.org/api/query` | `search_query=all:"A"+AND+all:"B"; max_results` | 预印本（非同行评审），类型标 preprint |
| 运行时 web/browser | 工具的查询接口 | 纯查询串 | 把工具返回原文/JSON 存到 `$W/results/`，写 `queries.json`（db/query/file/round） |

各库语法差异（字段名、布尔词、日期过滤、返回结构）决定了不能把同一串查询原样复制到所有库；
`plan_queries.py` 按库生成 `query` 与 `url`，`syntax` 字段给出对应语法。

## 5. 执行与记录（存储 vs 实时）

- `execution_mode=stored_results`：已有保存结果；计划是"应然"查询策略，实际查询以 `evidence_log.json`
  为准；**不声称执行过实时查询**。
- `execution_mode=live_retrieval_required`：没有保存结果；用运行时工具执行并保存每个响应：
  - 推荐：工具返回内容写入 `$W/results/<db>_<n>.json`（任意记录列表/API 原始响应均可）；
    同时写 `$W/results/queries.json` = `[{"db": "openalex", "query": "...", "file": "openalex_1.json", "round": 1}]`；
    然后 `python3 search_collect.py ...`（不带 `--fetch`）归一化。
  - 或 `python3 search_collect.py ... --fetch`（仅当运行时可联网）：按 `query_plan.json` 的 URL 取数，
    成功响应/失败错误都保存到 `$W/results/fetch_<db>_<n>.json`，再重跑不带 `--fetch` 的采集。
  - 失败/无权限/超时：保留错误记录，写进 `limitations.md`，不补假结果；继续其他库/查询。
