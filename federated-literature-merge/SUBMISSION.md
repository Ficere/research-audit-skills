# SUBMISSION — 多数据库联合检索：找到文献，也保留筛选依据

## 好任务

**真实问题**：同一个科研问题要查 Crossref、Europe PMC、PubMed、OpenAlex、Semantic Scholar、arXiv
等多个库。各库字段、论文身份（DOI/PMID/PMCID/arXiv/OpenAlex/S2）、返回格式、覆盖范围都不同。
基础 Agent 的典型做法是把同一条查询原样复制到每个库，拿回结构各异的响应直接拼接：同一篇论文
以不同标识符重复出现，作者/期刊写法不一，年份/卷期/DOI 语义不完全等价；合并后既说不清一共
找到多少篇不同论文，也说不清每条记录来自哪个库、哪个字段被哪个库覆盖；某个库限流/失败会被
静默吞掉，覆盖盲区被"每个库都查过"的表面假象掩盖。本 Skill 解决的就是这条合并链路：
**多源解析 → 字段归一 → 可解释去重 → 字段级合并与冲突消解 → 覆盖/遗漏/失败降级 → 逐条回溯**。
输入明确（响应/导入状态 + 库集合 + 研究问题）、输出明确（合并记录集 + 来源映射 + 覆盖报告），
且评分维度强调正确性、完整性、可核验性与失败处理——适合做成可运行、可复跑、可复核的 Skill。

**边界**：不负责绕过限流/权限、不把未授权数据汇总、不做单篇全文阅读、不做相关性排序打分；
没有提供响应时不编造结果。

## 好作品

**一句话**：把"库—查询—原始响应—字段映射—去重—合并"做成确定性流水线，任何一条合并记录都能
沿文件 + JSON 指针 + 查询回放到原始响应，任何一次字段取值都能说出"来自哪个库的哪条记录"。

**调用方式**（Skill 在 `/skills/weekly-skill`，输入 `/input`，输出 `/app/output`）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output
python3 "$SKILL/scripts/probe_env.py" --input /input --output "$O" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input /input --work "$W"          # 契约/研究问题/库/文件分类
python3 "$SKILL/scripts/normalize.py" --input /input --brief "$W/case_brief.json" --work "$W"
python3 "$SKILL/scripts/plan_queries.py" --input /input --brief "$W/case_brief.json" --work "$W"
python3 "$SKILL/scripts/dedupe_merge.py" --input /input --brief "$W/case_brief.json" --work "$W"
python3 "$SKILL/scripts/assemble.py" --input /input --work "$W" --output "$O"
```

**关键流程/资源**：

1. **`read_case.py`**：读 `case.json`/`task.md` 与材料，分类为 response / existing import state /
   query log / reference graph / text，发现研究问题、库集合、约束、契约；输出假设。
2. **`normalize.py`**：自动识别 Crossref `message.items`、Europe PMC `resultList.result`、PubMed
   `result.uids/result[uid]`、OpenAlex `results`（`abstract_inverted_index` 还原）、Semantic Scholar
   `data`、arXiv Atom、JSONL 分页、CSV 与通用记录列表；统一为 30+ 字段规范记录（含 `missing[]`、
   `provenance{file,pointer,query}`）；错误/限流载荷记为 `error`，空响应记为 `empty`，**不产出假记录**；
   输出 `parse_report.json`。
3. **`plan_queries.py`**：按各库语法生成查询式（Crossref `query.bibliographic`、Europe PMC
   `TITLE_ABS/FIRST_PDATE`、PubMed `[Title/Abstract]`、OpenAlex `title_and_abstract.search`、
   Semantic Scholar `year/fields`、arXiv `search_query`），按约束分配每库配额，给 3 轮扩召回与
   停止规则；有存储响应时明确 `execution_mode=stored_responses`（不声称执行过计划）；无响应时
   给实时检索模式与"每次请求/响应都记录、失败也记录"的要求。
4. **`dedupe_merge.py`**（核心）：
   - 标识符（DOI/PMID/PMCID/arXiv/OpenAlex/S2）精确匹配 → 合并；
   - 标题相似度（SequenceMatcher + token 交并/包含）+ 作者重叠 + 年份差 → 自动合并阈值 0.92/0.96/0.90；
   - `0.82–0.92` 边界对 → 进 `arbitration_queue.json`，**不自动合并**；
   - 字段按来源优先级（publisher/crossref > pubmed/europepmc > openalex > s2 > arxiv > 其他 >
     existing_state）取值；标题变体、年份、DOI、期刊、作者、类型不一致写入 `conflicts`（保留全部值）；
     摘要取最长干净一条；引用数按来源保留不相加；每条合并记录带 `field_sources`、`provenance`、
     `merge_reasons`、`state_status(new/updated/existing_only)`；
   - 覆盖：每库/每字段、重叠矩阵、单库独有作品、失败/缺失源、reference graph 命中与遗漏；
   - 输出 `merged_records.json`、`dedup_report.json`、`arbitration_queue.json`、`conflicts.json`、
     `coverage_report.json/.md`、`provenance.json`、`query_log.json`。
5. **`assemble.py`**：映射 `output_contract` 每个字段到产物（`merged_records`/`provenance`/`coverage`/
   `dedup_report`/`conflicts`/`query_log`/`status`…），生成 `merged_records.csv`、`db_config.json`、
   `field_mapping.json`、`search_report.md`、`limitations.md`、`contract_fields/*` 与 `result.json`；
   失败源/边界对导致 `status=partial` + `degraded` + `needs_review` + `unresolved`，不隐藏。
6. **可复用**：字段映射表、去重规则、覆盖口径、查询语法模板、4 个 JSON 模板、5 份 reference；
   Python 3 标准库；无案例硬编码；仅文本输出、无凭据。

**适用条件**：输入含各库响应（或可重跑的响应快照）与库集合/研究问题/契约；输出文本类结果集与报告。
**异常处理**：限流/5xx/空响应/解析失败/字段缺失/标识符冲突/撤稿/增量状态/无实时访问 —— 都有明确状态、
产物与 `limitations.md` 处置（见 `reference/coverage_and_limitations.md`）。

## 好效果

**本地自检（真实执行，合成自备响应，非平台隐藏案例）**：

```bash
cd batch/harbor_sweep/challenge-5c918ff0
PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work
# -> RESULT: PASS (43/43 checks)
```

- 合成输入：Crossref 6 条、Europe PMC 2 条、PubMed 2 条、OpenAlex 2 条（含 inverted abstract）、
  Semantic Scholar **429 失败载荷**、2 条 organizer-local 既有导入记录、reference graph（3 篇）、
  查询日志。
- 端到端：14 条原始记录 → **9 篇唯一作品**（重复移除 5；簇大小 `{1:6, 2:2, 4:1}`）；A 跨
  crossref/europepmc/pubmed/existing 四源合并（DOI+PMID+2 作者，`state=updated`），C 仅通过 PMID
  连接后从 Europe PMC 补到 DOI，B 的卷/页取自 OpenAlex，E 的 OpenAlex 倒排摘要还原成功；
  `crossref×openalex` 重叠=1；单库独有 6 篇；`pmid` 覆盖 2/9、`doi` 9/9；reference graph 2/3 命中、
  1 篇遗漏列出；限流库进入 `missing_dbs`/`failed_sources`；边界对（标题相似 0.885 的 G/H）进
  仲裁队列且保持两簇；`result.json.status=partial` 且 `degraded=true`；**两次运行输出字节一致**。
- **单元测试**：标识符相同即使年份冲突也合并并记录 year conflict；无关标题不合并；同标题+作者+年
  自动模糊合并；边界对（0.885）不自动合并；`title_sim` 阈值行为符合规则。
- **负例在自检中逐项断言**：失败载荷被记录而非静默丢弃；无 DOI 的 PubMed 记录经 PMID 合并；
  既有状态记录参与去重且不被重复输出；输出全为文本、无凭据；契约字段全部存在且非空。

**相对基础 Agent 的改善机制（平台做公平对照；本包不预置案例答案）**：
1. 正确性：标识符优先 + 可解释模糊规则 + 边界人工队列，避免"同篇多条"与"错并"；字段级来源与冲突
   记录让每个取值可核对。
2. 完整性：覆盖报告显式列出单库独有、缺失字段、失败/缺失库、reference 遗漏；失败不被当成"无结果"。
3. 效率与可验证：一条命令重跑全链路，输出字节一致；对照报告（去重率、覆盖率、重叠矩阵）可直接
   比较加载 Skill 前后的差异；`selfcheck.py` 用合成数据证明规则真的会触发。

**尚未验证/限制**：
- 未在平台隐藏案例上运行，无平台分数；
- 自动字段映射基于各库常见响应结构，非标准字段需按 `parse_report.json` 与原始响应校正；
- 标题相似度是词面级，不做语义/跨语言匹配；跨语言同一作品主要靠标识符或人工仲裁；
- 不做相关性排序/筛选；实时检索取决于运行时工具与授权，本 Skill 不绕过限制、不伪造结果。
