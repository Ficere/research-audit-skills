# SUBMISSION — 科研问题驱动检索：找到文献，也保留筛选依据

## 好任务

**真实问题**：科研人员提出的往往不是一个关键词，而是同时包含研究对象、机制、方法、时间范围和证据
要求的复杂问题。基础 Agent 容易直接套成关键词检索：不拆问题结构、不规划检索顺序，一轮关键词打天下；
重要子问题没被覆盖，术语变体（同义词/缩写/拼写/跨语言）没扩展，多轮检索不收敛，也说不清"什么时候
可以停"。结果是一堆去重不干净、没有纳入/排除理由、不能解释的文献列表；遇到相互矛盾的结论或合成的
冲突意见时，还会悄悄挑一个当答案。

**为什么值得做**：检索结果要能进入证据综合，就必须回答三件事：问题被拆成了哪些可检索子问题、每个
子问题是否找到了足以支撑回答的证据、检索过程能否解释和复现。本 Skill 把"问题拆解 → 受控术语扩展 →
分库查询计划 → 全记录筛选 → 证据映射 → 覆盖/边际收益/停止 → 冲突与人工接管 → 校验门禁"固化为一套
可重复流程；平台用固定 3 案例、基础 Agent vs Skill Agent 对照（3 次重复）评效果与增益。

**边界**：不做单篇精读/全文翻译/论文写作/开放式科研问答；不联网、不声称全局召回或最新性；不补造文献、
元数据、样本量或人工复核结论；不替用户裁决冲突。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；何时使用、运行契约、10 条不可违反规则、
Step 0–7 流程、输入适配、异常降级、自检与限制）。

**核心思想**：**先拆解、再检索；全记录留痕、冲突不裁决**。`research_question.json` 是拆解与约束的唯一
来源；`term_expansion.json` 区分 case 提供（verified）与规则生成（unverified）；`query_plan.json` 原样保留
题目实际的查询输入并叠加可执行的规划模板；`screening.json` 对**每一条**去重记录给出 include/maybe/exclude
与理由码、匹配概念、子问题与来源定位；`evidence.json` 把证据映射回子问题；`coverage.json`/`stopping.json`
给出覆盖、逐轮边际收益与停止/转人工判断；`conflicts.json` 保留双方立场与定位。

**文件清单**（36 个文本文件，约 590 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/searchlib.py` | 标识符/标题/作者/年份/出处提取，study_type/sample_size/stance/claim/fixture 识别，术语匹配 |
| `scripts/probe_env.py` | 运行环境与 `/input` 清单（无网络） |
| `scripts/read_case.py` | `case_id`、问题、概念、实际查询输入、契约、文件 sha256/keys |
| `scripts/decompose_question.py` | 确定性 facet 拆解 → 子问题/约束/假设；受控术语扩展（同义词/缩写/拼写/复数/连字符 + 冲突检测）；分库分轮查询计划 + provided 查询映射 |
| `scripts/collect_results.py` | 扫描 JSON/JSONL/CSV/TSV 与 case 内嵌查询结果；保留全部 provenance/rank；强标识符+标题核心/作者/年份去重合并；记录重复簇、歧义、标注、fixture |
| `scripts/screen_records.py` | 全记录筛选：概念覆盖/标题覆盖/时间窗/设计/known-paper/立场打分；include/maybe/exclude + 理由码；子问题映射与证据角色；抽取样本量/研究类型 |
| `scripts/assess_results.py` | 查询绩效（unique/precision/无命中）、逐轮边际收益、子问题覆盖与缺口/下一轮查询、停止/人工接管决策、定向冲突检测 + case 冲突映射 |
| `scripts/assemble_outputs.py` | 生成 11 个交付文件 + `result.json`；按 `output_contract` 写映射文件；报告渲染 |
| `scripts/validate_output.py` | 61 项校验门禁（契约、计数一致、证据/定位文件存在、提供的查询保留、重复簇证据、覆盖一致、停止枚举、冲突双方与定位、报告数字、状态诚实） |
| `scripts/run_all.py` | 一键按序执行 |
| `scripts/selfcheck.py` | 合成案例端到端自检 + 6 个负例 + 空案例诚实失败 + 确定性 |
| `reference/*.md` | 检索策略、输出 schema 与契约映射、交付前核对表 |
| `templates/search_request.template.json` | case 输入提示模板（供核对/适配） |
| `examples/` | 合成输入与真实运行输出（标注示例，非正式案例答案） |

**关键设计（逐条对照评分点）**：

- **问题拆解**：识别对象/机制/方法/比较/时间/风险/counter 等 facet；case 提供的子问题优先；未给时按确定性
  规则派生并写入 `assumptions`；每个子问题有 `priority`、`min_records`、`evidence_requirement`。
- **受控术语扩展**：case 词表/概念变体（verified=true）+ 规则生成（acronym/复数/英美拼写/连字符，
  verified=false）；概念间碰撞丢弃并记录；不凭常识补缩写/翻译。
- **查询规划**：provided 查询原样保留并映射子问题（声明/词面/core）；planned 按 Round 1 核心 / Round 2 facet /
  Round 3 known-paper 生成，适配 PubMed/arXiv 语法，受 `max_queries` 预算约束；`precision` 与无命中查询如实统计。
- **全记录筛选**：`concept_coverage` + `title_coverage` + 时间窗 + 设计 + known-paper + 立场 + 摘要可得性；
  include/maybe/exclude 阈值固定可解释；每条记录都有 `reasons` 与 `decision_code`；**没有静默丢弃**。
- **证据映射**：include/maybe 必带 `subquestions`（core 优先保留）、`matched_terms`、`evidence_span`（逐字）、
  `locator`；`evidence_role` 区分 direct/method/counter/review/possibly；known paper 单独追踪状态。
- **重复与身份**：重复导出（同 DOI 或同标题核心+同作者+年份兼容）合并成一条并保留全部 query/库/rank 命中；
  同名不同文不合并并进 `ambiguities`；样本量/样本数不从重复行累加。
- **覆盖与停止**：每子问题 covered/partially_covered/gap + `gaps`/`next_queries`；逐轮 `new_unique_records`/
  `marginal_yield`/`executed`；停止决策枚举（stop/continue/escalate_conflict/escalate_budget）；全局
  `stop_with_human_review` 等；预算耗尽后的缺口升级而非隐藏。
- **冲突与 fixture**：定向检测 positive vs negative/null（显式 stance/claim），case 冲突/意见映射；
  双方保留、`status=unresolved`、`auto_resolution=none`、`what_would_resolve`；`fixture=true` 透传且不作金标准。
- **未知 schema 适配**：查询包装/记录字段常见别名覆盖；agent 可读 task.md 校正拆解/术语/计划；异常写限制不脑补。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; I=/input; W=/app/work; O=/app/output
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/decompose_question.py" --input "$I" --work "$W"
# 读工作区 JSON / task.md，按需校正拆解/术语/计划后重跑
python3 "$SKILL/scripts/collect_results.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/screen_records.py" --work "$W"
python3 "$SKILL/scripts/assess_results.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/validate_output.py" --input "$I" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/`、示例输出 `examples/example_output/`（`case_id=SYN-SEARCH-01`，**仅为示例**）；
复现：`python3 scripts/selfcheck.py --work work`。

**适用条件**：有明确研究问题（case/task 中可读）+ 一组实际查询输入或检索结果快照（JSON/JSONL/CSV/TSV，
含 title/摘要/年份等字段）；快照是否含摘要、是否含冲突意见、是否有 fixture 标注都会如实披露。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

`PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work` →
**`RESULT: PASS (45/45 checks)`**，其中 `validate_output.py` **`VALIDATE PASS (61 checks)`**。

- **拆解**：问题"GNN pretraining 是否改善 molecular property prediction，机制是什么"→ 5 个子问题
  （core must / mechanism must / comparison must / methods should / counter should），时间窗 2018–2024 提取正确。
- **术语**：3 个概念共 24 个变体；case 变体 `GNN`/`pre-training` 等 verified=true，规则生成（如复数
  `graph neural networks` 之外的新增）verified=false；1 个碰撞被记录。
- **查询计划**：3 条 provided 查询（q1 openalex / q2 europepmc / q3 pubmed）原样保留并映射到子问题；
  21 条 planned（Round 1 核心 15 + Round 2 facet 6），总数 24 = 预算上限；q1/q2/q3 命中 3/5/4 条唯一记录，
  precision 0.667/1.0/0.75。
- **全记录筛选**：16 条原始命中 → 10 条去重记录（2 个重复簇：一篇论文 6 份导出、一条 fixture 2 份）；
  include 8 / maybe 0 / exclude 2（off-topic 1、wrong_timeframe 1）；每条都有 reasons、provenance 与 locator。
- **覆盖**：5/5 子问题 covered（core 7、mechanism 3、comparison 2、methods 3、counter 3 条纳入）；
  反证记录 3 条（negative/null 立场，含 1 条 fixture）。
- **冲突**：3 个 unresolved 冲突（core：R4 positive vs R8 negative；methods：R1 positive vs R5 negative；
  case-provided fixture：R1 vs fixture opinion），双方记录/定位/证据强度齐全，`auto_resolution=none`；
  停止决策 `stop_with_human_review`，core 子问题 `escalate_conflict_review`，`human_review_required=true`。
- **负例门禁**：include 去掉匹配证据、删掉 provided 查询、覆盖计数改动、冲突少一侧、删契约字段、
  从筛选表删一条记录 → 6 个负例全部被 `validate_output.py` 拒绝；空案例（无问题/无记录）→
  `status=failed` 且校验仍 PASS（诚实失败）。
- **确定性**：同一输入重跑，screening 的 record_id/decision/score/subquestions、coverage、conflicts 完全一致。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例（含 search09 的合成重复导出/冲突意见夹具）上运行，**没有平台分数**；
  本报告不含任何 benchmark 分数。
- 未做本地"基础 Agent vs Skill Agent"对照——由平台在固定案例 × 3 次重复上产生；本包提供可复跑流程、
  合成自检与可重算的筛选/覆盖/冲突证据。
- 隐藏案例 schema 未知：`collect_results.py` 覆盖常见查询/记录字段，极端自定义 schema 可能漏识别；
  SKILL.md 要求读 `task.md` 校正并把识别情况写进限制，不补造记录。
- 子问题自动拆解与概念提取是确定性启发式，缺 case 提示时需要人工核对；规则生成的术语变体可能引入噪声缩写。
- 筛选基于标题/摘要/声称文本（筛查代理），不是全文人工判断；`maybe` 需全文确认；冲突检测依赖显式
  stance/claim 字段，未检测到冲突不等于证据一致。
- 只评估 `/input` 快照与题目自带查询输入；不执行实时检索，不声称全局召回/最新性；输入 fixture 仅作为夹具保留。
