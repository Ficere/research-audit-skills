# SUBMISSION — 学术文献检索：找到文献，也保留筛选依据

## 好任务

**真实问题**：研究者围绕一个问题找文献时，常见失败不是"没查"，而是：
关键词不完整（漏同义词/缩写：hypertension ↔ high blood pressure、older adults ↔ elderly/seniors）、
一条查询原样贴到所有库（各库字段/语法/覆盖不同）、结果相关性不稳定且排序无依据、来源不可追溯
（说不清某条来自哪次查询/哪个文件）、关键文献漏掉却不知道、以及最致命的——凭印象补出"看起来存在"
的论文或 DOI。本 Skill 针对的就是**学术文献检索**：问题拆解→关键词扩展→多轮按库查询→结果归一→
可解释去重/打分/排序→覆盖与关键文献召回审计→下一轮补查。输入明确（研究问题 + 约束 + 可用结果/工具），
输出明确（排序候选 + 每条理由 + 查询记录 + 覆盖/遗漏报告），且任务评分维度（Precision/Recall/nDCG、
元数据准确、来源可核验、公平对照、异常处理、生态复用）正好对应可运行、可复算的流程。

**边界**：不负责多库响应的字段级合并/冲突消解（用合并类 Skill）、不读单篇全文、不做写作润色、
不绕过付费墙/权限、不编造文献或查询。

## 好作品

**一句话**：把研究问题变成"概念 × 扩展词 × 多轮按库查询"，把召回结果变成"带来源与命中依据的
可解释打分"，把检索缺口变成"下一轮具体查询"——每一步都有可复核的产物。

**调用方式**（Skill 在 `/skills/weekly-skill`，输入 `/input`，输出 `/app/output`）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output
python3 "$SKILL/scripts/probe_env.py" --input /input --output "$O" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input /input --work "$W"
python3 "$SKILL/scripts/plan_queries.py" --input /input --brief "$W/case_brief.json" --work "$W"
python3 "$SKILL/scripts/search_collect.py" --input /input --brief "$W/case_brief.json" --work "$W"
python3 "$SKILL/scripts/rank.py" --brief "$W/case_brief.json" --work "$W"
python3 "$SKILL/scripts/audit.py" --input /input --brief "$W/case_brief.json" --work "$W"
python3 "$SKILL/scripts/assemble.py" --input /input --work "$W" --output "$O"
```

**关键流程/资源**：

1. **`read_case.py`**：读 `case.json`/`task.md` 与材料；识别契约、研究问题、`concepts`/`keywords`/
   `synonyms`、约束（年份/条数/语言）、以及材料类型（已保存结果 / 关键文献 / 查询日志 / 词表）。
   没有现成概念时从问题派生短语概念（去疑问词/动词，按介词切分，相邻内容词组成如 `blood pressure`、
   `older adults`），并支持 `case_brief.overrides.json` 校正。
2. **`plan_queries.py`**：概念→扩展词（单复数、连字符、英美拼写、词表同义词/缩写）；4 轮查询
   （R1 核心 AND、R2 全扩展 OR、R3 去最窄概念 + 缺口词、R4 seed 定点）；按库生成查询式与 URL
   （OpenAlex/Crossref/Europe PMC/PubMed/Semantic Scholar/arXiv/通用 web），给预算与停止规则；
   明确 `execution_mode=stored_results | live_retrieval_required`（不虚称实时检索）。
3. **`search_collect.py`**：采集 `/input` 保存结果 + `$W/results/`（agent 用运行时工具保存的结果或
   `--fetch` 取回的响应）；自动识别各库结构、通用记录列表、网页搜索式、CSV、JSONL；统一题录字段
   （含 `provenance{file,pointer,query}`、`missing[]`）；查询归因优先按文件→响应内嵌→该库唯一；
   错误/限流/空响应入 `ingest_report.failed_files`，不生成假记录。
4. **`rank.py`**（核心）：标识符+标题/作者/年份去重（边界 0.82–0.92 只进 review 不合并）；可解释打分：
   `concept_cov` 0.58（标题短语 1.0 / 标题全词 0.8 / 摘要短语 0.6 / 摘要全词 0.4）+
   `title_cov` 0.18 + 类型 0.06 + 元数据 0.06 + 年份窗 0.06 + 多查询佐证 0.06；阈值 55/35，
   include 还需 concept_cov ≥ 0.5；每条给 `relevance{score, matched_concepts, missing_concepts, reason}`；
   输出 `ranked.json`、`candidates.json`、`screening_decisions.json`、`dedupe_report.json`。
5. **`audit.py`**：概念覆盖（含 30% 阈值 gap）、查询效果（unique/included/precision proxy）、来源覆盖
   （单源独有）、元数据缺口、年份分布、seed/关键文献逐条命中与 missed（`seed_recall`）、PRISMA-like
   计数、下一轮查询建议（缺口词、missed seed 定点、入选过少放宽）；`next_round_terms.json` 可回喂
   `plan_queries.py` 生成补充轮次。
6. **`assemble.py`**：映射 `output_contract` 每个字段到产物（`candidates`/`evidence_log`/`query_plan`/
   `coverage_audit`/`seed_coverage`/`dedup_report`/`status`…），生成 `candidates.csv`、`search_strategy.md`、
   `search_report.md`（一页可读总览 + Top 候选理由 + 覆盖/缺口 + 如何复核）、`limitations.md`、
   `contract_fields/*`、`result.json`；失败文件/无入选 → `status=partial` + `degraded`/`needs_more_search`/
   `unresolved`。
7. **可复用**：5 份 reference（查询规划、打分与筛选、覆盖与降级、契约、检查清单）+ 4 个模板 + 合成示例；
   Python 3 标准库；无案例硬编码、无凭据、仅文本输出。

**适用条件**：输入含研究问题与（保存的检索结果 或 可用的实时检索工具）；输出文本类候选集与报告。
**异常处理**：429/超时/空响应/解析失败/无结果/无网络/字段缺失/query 无法归因/seed missed/概念 gap/
未执行查询 —— 都有状态与产物处置（见 `reference/coverage_and_limitations.md`），不编造。

## 好效果

**本地自检（真实执行，合成自备数据，非平台隐藏案例）**：

```bash
cd batch/harbor_sweep/challenge-a2909a72
PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work
# -> RESULT: PASS (44/44 checks)
```

- 合成输入：OpenAlex 两个文件（7 条，含剂量-反应论文）、Europe PMC 2 条、PubMed 4 条（含无 DOI 的
  重复）、Crossref 4 条、Semantic Scholar **429 失败**、查询日志（6 条查询，含按文件映射）、关键文献
  4 篇（含 1 篇未召回）、案例 4 个概念（exercise / blood pressure / older adults / dose-response）。
- 端到端：17 条记录 → **14 篇唯一作品**（重复移除 3：A1 跨 OpenAlex/Europe PMC 按 DOI 合并、A3 与 A11
  跨 OpenAlex/PubMed 按标题+作者+年份合并）；include **8** / maybe **4** / exclude **2**；
  离题论文（蛋白结构预测、癌症检测）被排除；剂量-反应论文排第 1；每条候选带打分拆分与理由；
  概念覆盖 exercise/blood pressure/older adults = 100%，**dose-response = 12.5% → gap**；
  5 条已执行查询的 precision proxy 可复核（剂量-反应查询 1.0）；元数据缺口：入选候选中 1 条缺年份、
  1 条缺摘要（未猜填）；**seed 召回 3/4（EXER-HTN 未召回并给出最佳候选）**；下一轮建议覆盖 gap 概念
  与 missed seed；失败文件进入 `status=partial` + `degraded`；**两次运行输出字节一致**。
- **单元测试**：问题→概念派生（保留 `blood pressure`/`older adults`，去掉 `reduce` 等疑问/动词词；
  "effect of exercise on blood pressure" 正确切出）；网页式结果（title/url/snippet/published_date）
  解析出 DOI/年份/摘要；标识符相同不同标题也合并；边界对 0.885 只进 review 不合并；同标题+作者+年
  自动模糊合并；无关记录不合并；打分：全概念 include、零概念 exclude，命中/缺失概念与理由完整。
- **负例/边界在自检中逐项断言**：失败响应不产出记录；无 DOI 的 PubMed 记录经标题+作者+年合并；
  年份窗外只降权不删除（recency 0.2）；查询未执行列入 `limitations.md`；所有输出均为文本类型。

**相对基础 Agent 的改善机制（平台做公平对照；本包不预置案例答案）**：
1. 召回与精度：概念拆解 + 词表/变体扩展 + 多轮按库查询提高召回；命中位置加权 + include 需 ≥50%
   概念覆盖 + maybe/exclude 分流减少低相关结果占位。
2. 可核验：每条候选可回溯到查询、结果文件与指针；每条打分可复算；查询效果、概念覆盖、seed 召回
   可直接对照。
3. 效率与可复现：一条命令重跑全链路、字节一致；`next_round_terms.json`/`next_round_queries.json`
   把"下一步查什么"变成可直接执行的查询；`selfcheck.py` 44 项断言证明规则确实会触发。

**尚未验证/限制**：
- 未在平台隐藏案例上运行，无平台分数；
- 概念匹配为词面级（词表同义词 + 变体），语义同义/跨语言表达会漏，需要补充概念/同义词；
- 排名为确定性规则打分，不做学习排序；`maybe` 需人工复核；
- 覆盖仅针对已采集结果；无 seed 时无法给关键文献召回的绝对值；
- 实时检索取决于运行时工具与授权，本 Skill 不绕过限制、不伪造查询/结果。
