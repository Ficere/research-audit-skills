# SUBMISSION — 文献综述生成：综合证据，也说明边界

## 好任务

**真实问题**：文献综述不是把摘要连起来。科研人员在一批真实文献上要依次完成四件事：按标准
筛出该读的文献，把文献归并成有依据的主题，把证据组织成能逐条回链的结构，最后写出每一句都能
指回具体文献的草稿。现有 Agent 常见的问题正是断在这四步之间：任务边界不清（输入是 PDF 还是
题录没有约定）；主题按通用框架（背景、方法、挑战、展望）硬套，与该领域文献实际分布无关；
引用与论断脱节，句子读起来通顺但引的那篇文献并不支持这句话；反面证据和结论分歧被抹平，综述
只剩一条平滑的叙事线；结果一旦出错，无法定位是筛选错了、归纳错了还是引用错了。

**为什么值得做**：判断综述是否做对，不看生成多少字、引了多少篇，而看三件事——筛选标准是否
先于写作写明并被一致执行；每条实质论断能否指回具体文献的具体位置；主题划分与研究空白是不是
从这批文献里长出来的而不是套上去的。把“标准→筛选→主题→证据表→段落映射→带引用草稿”做成
Agent 可稳定调用、每步留痕的 Skill，能直接进入真实综述写作流程，也让“引用是否支持这句话”
变得可机器复核。

**边界**：本作品聚焦文献筛选、主题归纳、证据组织与草稿生成；不负责单篇精读/全文翻译/语言
润色/投稿选刊/事实层面的学术审查；不做在线数据库抓取或全局检索；不替代人工双筛/专家评审。
平台固定 3 个案例、基础 Agent 与加载 Skill 的 Agent 的对照由平台完成。

## 好作品

**入口**：`SKILL.md`（合法 YAML `name`/`description` frontmatter；触发条件、运行契约、不可
违反的规则、默认原因码、Step 0–6 可直接复制的命令、异常处理、质量自检、限制）。Agent 读取后
可独立从输入走到 `/app/output`。

**文件清单**（36 个文本文件，<400KB，无二进制/符号链接，脚本仅 Python 3 标准库）：

| 路径 | 作用 |
|---|---|
| `SKILL.md` | 主流程、规则、工作流、异常处理、自检 |
| `scripts/discover_input.py` | 递归发现记录数组、输入查询/标准/`output_contract`；规范化全量记录（含容器、来源定位、opinions/fixture 标记） |
| `scripts/extract_sources.py` | 把 `/input` 全部文件抽为 `文件#bNNNN` 块（PDF/DOCX/JSON/CSV/MD…），链接记录↔来源 |
| `scripts/make_analysis.py` | 生成逐条 record card 与**空** `analysis.json` 模板（screening/themes/evidence/claims/paragraphs 结构） |
| `scripts/build_lr.py` | **硬门禁 + 确定性构建**：条款、全量筛选、逐字引文定位、主题归纳（非通用名、定义/纳入规则/边界/重叠/覆盖）、证据表、论断回链、段落—论断唯一归属、冲突两侧、空白；合并/去重计数 |
| `scripts/assemble_outputs.py` | 再门禁后渲染 `draft.md`（每句带引用键+强度/冲突标注+反证+冲突/空白/局限节+论断证据表）与全部 PDF 以外的文本产物、`result.json`；`output_contract` 映射（CSV/MD/JSON 适配；未知字段指针） |
| `scripts/selfcheck.py` | 合成案例端到端 + 10 个负例（35 项检查） |
| `scripts/probe_env.py`、`scripts/litlib.py` | 可选环境探测；共享规范化/引文匹配/契约解析库 |
| `reference/*.md` | 标准与筛选、主题归纳与证据表、草稿/冲突/空白、schema、交付检查 |
| `templates/analysis.template.json` | 空白结构化模板 |
| `examples/` | 合成输入与完整示例输出（含 `draft.md`；明确标注，非正式案例答案） |

**关键流程**：`discover_input` → `extract_sources` → `make_analysis` → Agent 填 `analysis.json`
（标准、逐条筛选、主题、证据、章节/段落/论断、冲突、空白、草稿元数据、局限）→ `build_lr` 门禁
构建 → `assemble_outputs` 渲染草稿并组装 → 交付自检。

**针对评分点的设计**：

- **筛选标准先于写作**：`criteria` 条款化（含 id/规则/判定方式/优先级/硬约束/冲突策略/应用
  顺序）；排除必须命中条款 id/词表 code；重复/预印本合并计数但全部逐条筛选；低相关按条款排除；
  仅摘要无全文按摘要能确认的程度判断、无法确认留 maybe；无摘要 → maybe，不进正文证据。
- **主题从文献长出来**：主题来自纳入文献的方法/对象/人群/结论分歧；门禁拒绝
  Background/Methods/Challenges/Future 等通用框架名；每个主题有定义、纳入规则、边界、成员、
  子主题与重叠声明；纳入工作覆盖检查；共享成员必须 `overlaps_with`。
- **证据表可定位**：代表纳入工作 ≥1 行；design/population/intervention/comparator/outcomes/
  key_finding/limitations 全填（缺的写 not reported，无对照 not applicable）；strength 三档；
  quote 逐字 + locator；重复版本不单开行。
- **论断回链与措辞强度**：每条 claim 是完整综述句；有纳入证据+逐字引文；`fact/inference/
  unknown` 与 `strong/moderate/weak/insufficient` 分离；weak/insufficient 禁强词（proves/
  demonstrates/证明/证实 等）；CI 跨 0 的证据不能写成“显著降低”；反证必须建 conflict。
- **段落—证据对应**：`sections` → `paragraphs` → `claim_ids`；每条 claim 恰好一个段落、
  theme 一致；`paragraph_map.json` 记录逐句→claim→evidence；`draft.md` 每句带 `[record_id]`
  引用键，弱证据/混合立场/冲突/反证在句中标注；冲突两侧并列带引文与数据需求。
- **冲突与空白**：`conflicts` ≥2 侧、各带立场+逐字引文、未解决写解释/所需数据；`gaps` ≥1 条
  落到主题与证据缺口（kind + what_would_fill），拒绝套话。
- **异常与诚实**：空记录集、低相关、重复、仅摘要、无摘要、结论冲突、主题重叠、输入 fixture、
  PDF 失败、契约未知字段均有处置；`status`/`uncertainty`/报告声明有限快照、未在线检索、未人工
  双筛；不写平台分数。
- **生态与复用**：无案例硬编码；schema 不固定也由 discovery 规范化并保留原字段；模板、细则、
  schema、示例齐全；草稿由结构化数据渲染，换一批文献即可复用。

## 好效果

**已做的本地真实执行（合成案例，非平台分数）**：

- `python3 scripts/selfcheck.py --work /tmp/lr_selfcheck` → **PASS (35/35 checks)**：
  8 条记录全量筛选（include 5 条记录/4 篇独立工作、maybe 1、exclude 2）、预印本与正式版合并
  （canonical=正式版，证据只挂在代表记录）、3 个从文献分布归纳的主题（覆盖全部 4 篇纳入工作，
  `coverage.uncovered=[]`）、4 条证据行（含 strength）、5 条带逐字
  引文的论断、1 个并列冲突（两侧引文）、2 条空白、3 节/3 段映射、13 个 contract 字段全部映射到
  非空文件、未知字段指针、重跑构建与草稿 sha 一致；10 个负例（漏筛、伪造引文、通用主题名、
  纳入工作未归主题、无证据论断、弱证据强措辞、反证无冲突、claim/paragraph 主题不一致、空段落、
  claim 跨两段）全部被门禁拒绝。
- 合成案例上的**对照说明**：如果只按标题词面把文献拼成“综述”，`review-1`（叙述综述）与
  `animal-1`（小鼠）会被混入，预印本会把同一试验算两次；且常被写成“时间限制性进食显著减重”，
  忽略 `null-1` 的 12 个月无差异。本 Skill 把 `review-1`/`animal-1` 按 E1 排除，预印本合并到
  `trial-1`，把 12 周减重（trial-1）与 12 个月无差异（null-1）并列成 X1 冲突并标为
  `weak/mixed`，把 HbA1c 的 CI 跨 0 写成“可能小幅降低”，把机制证据单列为独立主题且限定为
  “提示”，把心血管结局写为 unknown 并落到空白 P1/P2。这只是**合成示例**，不是平台评测结果，
  也不代表正式案例得分。

**真正由平台产生的证据**：平台在 3 个固定案例上用官方 DeepSeek Harness 分别运行基础 Agent 与
加载本 Skill 的 Agent（3 次重复），按实际效果/使用增益/创新增益/可靠体验/生态贡献评分，并固定
白板对照。本包不预置、不冒充任何平台分数或未发生的对照；未写任何凭证/API Key。

**可独立复现**：仅标准库、无网络；`python3 scripts/selfcheck.py --work /tmp/lr_selfcheck`；
合成输入/输出在 `examples/`；正式案例按 `SKILL.md` Step 0–6 执行即可得到 `/app/output`。
