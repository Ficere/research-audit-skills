# SUBMISSION — 引文追踪与关联文献发现：找到文献，也保留筛选依据

## 好任务

**真实问题**：研究者从一篇种子论文出发找文献时，常见失败不是"没查"，而是三类文献漏掉：
方法/数据集的奠基出处（种子的参考文献）、后续使用与改进（施引文献）、以及不直接引用种子但同属
一个方法脉络的平行工作（共被引/文献耦合/作者/主题关联）。同时，引文接口本身不完整：新预印本常
没有前向引用记录，有的数据源只给无方向的 `related` 列表；同一篇工作以预印本、会议版、期刊版、
增补版散落在 Crossref / EuropePMC / OpenAlex / arXiv 中，标题大小写、副标题、作者顺序、年份都不同；
高被引不等于高相关，标题相似不等于方法相关。

**为什么值得做**：结果要能放进综述和出处核查，就必须满足三点：每篇入选文献能顺着引用/关联
说清来路，每条引用边能回指到具体数据源与记录位置，去重合并后剩下的是干净、可复核的清单。
本 Skill 把"快照归一化 → 跨库身份合并 → 方向感知多跳扩展 → 关联发现 → 路径解释 → 证据/缺口 →
校验门禁"固化为可重复流程；平台用固定 3 案例、基础 Agent vs Skill Agent 对照（3 次重复）评效果
与增益。

**边界**：不做普通关键词检索/排序、全文阅读、引文内容语义理解；不联网、不声称全局召回或"最新"；
不补造文献、引用或测试答案。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；何时使用、运行契约、10 条不可违反规则、
Step 0–7 流程、输入适配、异常降级、自检与限制）。

**核心思想**：**把"方向"作为第一公民**。所有边统一为 `citing -> cited`；后向/前向分别 BFS，各有深度、
每节点分支上限与全局节点预算，停止原因写入证据日志；无方向字段只披露不遍历。文献集里每一条都带着
`evidence[{type,source,file,pointer}]`，`citation_edges.json` 是唯一的有向边表，`paths.json` 每跳标注
`from cites to` / `to cites from` 与来源定位（`file#json-pointer`）。

**文件清单**（37 个文本文件，约 340 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/citationlib.py` | 标识符归一（DOI/PMID/PMCID/arXiv/OpenAlex/S2/CorpusID）、标题/作者/年份/出处提取、作品/边识别、相关性打分 |
| `scripts/probe_env.py` | 运行环境与 `/input` 清单（无网络） |
| `scripts/read_case.py` | `case_id`、`output_contract`、问题文本、种子/target 线索、文件 sha256/top keys |
| `scripts/make_request.py` | 从 case 自动起草 `work/request.json`（种子、targets、depth、query_terms），由 Agent 按 task.md 校正 |
| `scripts/collect_sources.py` | 扫描 JSON/JSONL/CSV/TSV 快照：识别作品、参考文献列表、施引列表、显式边记录、查询上下文；无方向字段只披露 |
| `scripts/resolve_identity.py` | 强标识符合并 + 标题核心/第一作者/年份版本合并 + 同名不同文歧义 + 合并证据 + 版本清单 |
| `scripts/trace_graph.py` | 后向/前向 BFS（方向、深度、分支上限、预算）、共被引/文献耦合/作者/主题关联发现与评分、无向最短路逐跳方向解释、覆盖/停止/缺口 |
| `scripts/assemble_outputs.py` | 生成文献集（json/csv）、边表、去重报告、路径、证据日志、缺口、报告、`result.json`；按 `output_contract` 写映射文件 |
| `scripts/validate_output.py` | 44 项校验门禁（证据/定位/文件存在、计数一致、合并证据、路径连续性、状态诚实、报告数字、契约字段） |
| `scripts/run_all.py` | 一键按序执行 |
| `scripts/selfcheck.py` | 合成案例端到端自检 + 5 个负例 + 未知种子诚实失败 + 确定性 |
| `reference/*.md` | 追踪策略、输出 schema 与契约映射、交付前核对表 |
| `templates/request.template.json` | `request.json` 模板 |
| `examples/` | 合成输入与真实运行输出（标注示例，非正式案例答案） |

**关键设计（逐条对照评分点）**：

- **方向语义**：`citing -> cited` 唯一语义；`source/target` 仅两侧像文献时才当边；`direction: cited_by/reverse`
  自动交换；`related/similar/links/neighbors` 永不建有向边，记 `unknown_direction_links`。
- **多跳且有停止判断**：hop1/hop2 分别标注；每层按 `n_sources` → 相关性 → 年份确定性排序；每节点最多
  `max_branch` 条边；全局 `max_nodes`；`frontier` 与 `pruned_edges` 报告被截断的扩展，提示提高预算继续。
- **身份合并可解释**：8 类强标识符；标题核心（去副标题）+ 第一作者姓 + 年份差 ≤1（预印本可 ≤2）；
  同标题不同作者**永不合并**并进 `ambiguities`；版本清单/合并证据/歧义三样都有。
- **关联不等于引用**：耦合、共被引、共享作者、同出处、主题重叠、与追踪节点相连 6 信号加权，
  分数与信号逐项写出；纯主题关联标 `topic_only` 且只能是 peripheral。
- **路径逐跳回指**：每跳 `cites` 方向 + `sources`（库/文件/pointer/查询上下文）；`path_type` 自动判定；
  不可达写 `not_found`/`not_connected` 并降为 `partial`。
- **证据纪律**：非种子每一篇至少一条证据，`citation-edge/seed-record/bibliographic-coupling/co-citation`
  必须带真实存在的 `file`；没有证据的候选被校验拒绝。撤稿/更正保留并打标。
- **未知 schema 可适配**：字段别名表覆盖常见 Crossref/EuropePMC/OpenAlex/PubMed/S2/arXiv 命名；
  Agent 可读 task.md 校正 `request.json`；不在键表内的 schema 在报告限制中说明，不脑补。
- **可复用**：脚本仅标准库、无硬编码案例、无随机；`request.json` 驱动（换种子/深度/target 即复用）。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; I=/input; W=/app/work; O=/app/output
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/make_request.py" --input "$I" --work "$W"
# 读 task.md / case.json，按需编辑 $W/request.json（seed、depth、targets、query_terms）
python3 "$SKILL/scripts/collect_sources.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/resolve_identity.py" --work "$W"
python3 "$SKILL/scripts/trace_graph.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/validate_output.py" --input "$I" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/`、示例输出 `examples/example_output/`（`case_id=SYN-CITE-01`，**仅为示例**）；
复现：`python3 scripts/selfcheck.py --work work`。

**适用条件**：有明确的种子论文（DOI/arXiv/PMID/标题任一）+ `/input` 下可读的引文快照（含参考文献列表、
施引列表或边记录之一，JSON/JSONL/CSV/TSV）；快照是否含前向记录、是否有无方向字段会被如实披露。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

`PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work` →
**`RESULT: PASS (36/36 checks)`**，其中 `validate_output.py` **`VALIDATE PASS (44 checks)`**。

- **图扩展**：种子 `doi:10.5555/seed.2019`；后向 hop1 = 3 篇参考文献（Message Passing / Datasets Benchmark /
  Attention over Molecular Graphs），hop2 = 1 篇（Early Message Passing，经 R1 引用）；前向 hop1 = 2 篇
  （Graph Transformers、Benchmarking GNNs），hop2 = 1 篇（Uncertainty-Aware Graph Networks，经 F1 引用）。
  共 16 条有向边，10 篇入文献集（seed 1 / backward 4 / forward 3 / related 2）。
- **身份合并**：28 条原始记录 → 12 篇作品，8 个合并簇；F1 期刊版 + arXiv 预印本（标题带副标题、年份
  2021/2022）按"标题核心+第一作者+年份差≤1"合并，保留 3 条版本记录；F2 跨 EuropePMC/CSV 按 DOI 合并；
  同标题《A Survey of Graph Neural Networks》两位不同第一作者 → 保留两篇、1 个歧义组、`ambiguous_identity`。
- **关联发现**：P1《Graph Kernel Methods…》不在引用路径上 → 与种子共享 2 篇参考文献（文献耦合）
  且被 F1 与种子共被引 → `related` + 4 条证据；P2 与种子耦合 2 篇、与追踪节点相连 → `related`。
- **路径解释**：target F2 = `forward-chain`（2 跳，全部 `to cites from`）；target P2 = `mixed-chain`
  （2 跳：种子 cites R2，P2 cites R2），每跳带来源库/文件/pointer。
- **异常与诚实**：未知方向 `related_works` 字段被排除并计数（未污染边表/前向）；F3 标 `retracted`；
  未知种子 → `status=failed`、空文献集、校验仍 PASS（诚实失败）。
- **负例门禁**：删除入选文献证据、把证据文件改成不存在、删掉 `result.json` 的契约字段、破坏路径相邻跳、
  去掉合并证据 —— 5 个负例全部被 `validate_output.py` 拒绝（`negative_*` 5 项 PASS）。
- **确定性**：同一输入重跑 trace+assemble，`works` 与 `paths.requested` 完全一致（`deterministic_*` PASS）。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数。
- 未做本地"基础 Agent vs Skill Agent"对照——该对照由平台在固定案例 × 3 次重复上产生；本包提供可复跑
  流程、合成自检与可重算的边/路径/合并证据。
- 隐藏案例的输入 schema 未知：`collect_sources.py` 覆盖常见字段名，但极端自定义 schema 可能漏识别；
  SKILL.md 要求 Agent 读 task.md 校正并把识别情况写进限制，不补造引用。
- 只分析 `/input` 保留快照；不做实时抓取，不声称全局召回/最新性；被引量/高引不作为相关性排序依据。
- 关联分数与排重阈值是可解释的工程默认值，换领域时可在 `request.json`/`reference/tracing_policy.md` 调整。
