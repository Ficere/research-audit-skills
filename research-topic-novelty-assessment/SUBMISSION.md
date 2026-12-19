# SUBMISSION — 科研选题与创新性评估（research-topic-novelty-assessment）

## 好任务

**真实问题**：科研人员立项、投稿、申报前都要判断一个设想值不值得推进，但这件事常被
含糊处理：研究问题写得不可检验、把「检索没找到」说成「尚无人研究」、把已有方法的
场景迁移包装成方法创新、比较矩阵里混入不可直接比较的文献、可行性只写一句「技术路线
可行」而不核对数据/算力/时间/人员前提，冲突证据被忽略。这些含糊会让后续实验设计、
经费申请与论文写作返工。评估真正要回答的是：**问题能不能被检验、别人做到哪一步、
自己的增量与被覆盖的边界在哪、现有条件能不能做成**。

**为什么值得做**：一份能进入真实决策的评估必须满足：四项交付（问题定义、已有工作
比较、创新点识别、可行性）相互一致；每条创新点都能对照到最近工作的任务/方法/数据/
评价/结论；「给定记录范围内未发现」与「全球首创」严格区分；可行性每个前提的状态有
证据或被明确标为假设；冲突证据与反例并列保留。本 Skill 把这套判断固化为「抽取记录/
协议/约束 → 写可检验问题七要素 → 逐条筛选与比较矩阵 → 创新点四类四态判定 → 三态
可行性 + 约束逐条处理 → 冲突/空白/六类覆盖 → 门禁 → 组装」的可复跑流程；平台在固定
3 案例上比较基础 Agent 与加载本 Skill 的效果与增益。

**边界**：只评估 `/input` 给定记录与材料，不做联网全库检索并宣称穷尽，不运行实验，
不撰写论文正文；隐藏案例与正式白板未在本地运行。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、不适用情形、
运行契约、Step 0–5 可复制命令、判定口径、六类覆盖、异常与降级、资源说明）。

**文件清单**（31 个文本文件，约 260 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/probe_env.py` | 环境快照（Python/平台/工具/关键包） |
| `scripts/discover_input.py` | 输入清单、case 结构（问题/设想/记录/协议/约束/冲突/契约）、task.md 关键句线索 |
| `scripts/extract_sources.py` | `[bNNNN]` 块锚定全文、case 叶子/表、规范化记录/来源/协议/约束/冲突线索、记录候选块定位 |
| `scripts/validate_assessment.py` | 硬门禁：筛选全覆盖、比较矩阵字段、最近邻、创新点类型/状态/范围/绝对措辞、可行性前提与结论一致性、约束逐条处理、冲突/空白/六类覆盖/不确定性、证据定位解析、`supported` 证据 |
| `scripts/assemble_outputs.py` | 生成报告与 10 个 JSON；按 `output_contract` 映射；计算 `status` |
| `scripts/assesslib.py` | 读写/哈希/JSON 叶子/引用解析（块、行、case 路径） |
| `scripts/selfcheck.py` | 合成案例端到端自检 + 9 个负例门禁 |
| `reference/assessment_schema.md` | `assessment.json` 字段与证据引用格式 |
| `reference/judgement_rules.md` | 问题拆解、筛选、比较矩阵、创新点四类四态、可行性三态、冲突与空白、不确定性规则 |
| `reference/quality_checklist.md` | 对照评分维度的自查清单 |
| `templates/assessment.template.json` | 可复制模板（占位，不含案例答案） |
| `examples/synthetic_case/` | 合成输入：case.json（6 条记录/协议/3 约束/冲突）、task.md、2 个源文献节选 |
| `examples/example_output/` | 合成示例输出（含 `example_assessment.json`） |
| `examples/README.md` | 示例说明与手动复跑命令 |

**关键设计（针对评分点）**：

- **问题定义可检验**：`question_decomposition` 七要素（对象、变量、比较基线、预期结论、
  可证伪条件、范围、可检验陈述）在门禁中逐项必填；不是把原问题换个说法。
- **筛选与比较有据**：`screening.decisions` 必须覆盖 `records.json` 中每条记录（缺一条
  就拒绝）；理由对应给定协议；比较矩阵五字段缺一写 `not_reported`；不可比必须写
  `why_not`；`nearest_works` 至少一个并写 overlap/difference。
- **创新点不越界**：类型/状态枚举 + `covered/partially_covered` 必须有 `covered_by`；
  `not_covered_in_scope` 必须有范围措辞与 `search_coverage` 证据；**门禁主动拒绝**
  陈述中的绝对新颖措辞（`first to`、`no prior work`、`首创`、`尚无人研究` 等）——
  设想原文里的「We are the first」不会被原样接受，必须改写成范围内陈述。
- **可行性有状态**：前提四态（supported 必须有可解析证据；assumed 必须有说明并进条件），
  结论三态与前提一致（有 assumed/missing/blocked 不得判 feasible；conditionally 必须
  有条件；infeasible 必须有阻断）；`case.json` 每条约束都必须被前提/条件/阻断处理到；
  至少覆盖 3 类前提。
- **冲突与空白**：输入声明对立/冲突证据时 `conflicts` 必须非空；每条冲突要写处置
  （并列保留/择优/证据不足）、理由与定位；`gaps[]` 带证据与范围说明，报告明确
  「检索未命中 ≠ 全球首创」。
- **六类覆盖自检**：问题拆解、检索覆盖、证据回链、冲突证据、综合结论、研究空白每类
  `covered/partial/missing` + 证据，报告逐项展示。
- **可复核与可复用**：所有 locator 在门禁中解析（`文件#块号`/`文件#L行`/`case.json#路径`）；
  无案例硬编码；脚本仅用标准库。

**最小调用示例**（合成，非正式案例）：

```bash
I=$PWD/examples/synthetic_case; W=/tmp/topic-demo; O=$W/output
mkdir -p "$W" "$O"
python3 scripts/probe_env.py --work "$W" --input "$I"
python3 scripts/discover_input.py --work "$W" --input "$I"
python3 scripts/extract_sources.py --work "$W" --input "$I"
# 读 records.json / materials.txt → 写 $W/assessment.json
python3 scripts/validate_assessment.py --work "$W" --input "$I"
python3 scripts/assemble_outputs.py --work "$W" --input "$I" --output "$O"
```

示例输入 `examples/synthetic_case/`、示例输出 `examples/example_output/`
（`case_id=SYN-TOPIC-01`，**仅为示例**）；一键自检：
`python3 scripts/selfcheck.py --work /tmp/topic-selfcheck`。

**适用条件**：case 给出研究问题、研究设想/创新声明、可枚举的文献记录（JSON 列表或
可抽取的文本材料）、筛选协议与约束；记录字段名不同时按 `raw` 与材料人工映射并保留
路径定位。PDF/DOCX 需先用运行时工具提取文本。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 outputs/scripts/selfcheck.py --work work/selfcheck` →
   **`RESULT: PASS (46/46 checks)`**：
   - 发现/抽取：case_id、6 条记录、协议、3 条约束、冲突线索；2 个源文献节选的块定位；
   - 评估内容：6 条记录全部筛选（4 include / 1 maybe / 1 exclude），5 条进入比较矩阵、
     4 条最近邻；创新点 3 条判定为 `covered`（数据）/`partially_covered`（方法）/
     `not_covered_in_scope`（场景迁移，范围措辞）各 1；可行性
     `conditionally_feasible`（GPU 与标注时间 `assumed`，其余 `supported` 有证据），
     3 条条件；冲突 1 条 `kept_as_conflict`；空白 2 条；六类覆盖全 `covered`；
   - 门禁与组装：`validate_assessment.py` PASS；`result.json` 状态 `ok`，9 个
     `output_contract` 字段全部映射；`evidence_matrix.json` 覆盖全部记录；报告含
     问题定义/比较矩阵/创新点/可行性/冲突/空白/覆盖六节；重复运行的覆盖与创新点 JSON
     内容一致；
   - 负例门禁（每个都被拒绝）：删掉 R3 的筛选决定 → `records without a decision`；
     把创新点写成 "We are the first to propose hybrid screening." → `absolute novelty
     wording`；`supported` 前提去掉证据 → `supported requires evidence_ref`；有 assumed
     前提却判 `feasible` → `contradicts assumed/missing/blocked`；删掉 research_gap 覆盖 →
     `coverage.research_gap missing`；比较行 locator 指向不存在的文件 → `does not
     resolve`；`not_covered_in_scope` 不带范围措辞 → `must state the scope`；有冲突线索
     但 `conflicts` 为空 → `competing/opposing evidence`；筛选理由为空 → `reasons empty`；
     新增一条 `case.json` 约束未处理 → `case constraint`。
2. **确定性**：同一 `assessment.json` 重复组装，`coverage.json` 与
   `novelty_claims.json` 的评估内容一致（仅时间戳变化）。
3. **反「检索未命中=首创」**：设想原文含 "We are the first to deploy hybrid screening in
   materials science."，本地自检的评估把它改写为「在给定记录范围内未发现……仍需全库
   检索核实」，并保留范围措辞与检索覆盖证据；未加范围限定即被门禁拒绝。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数。
- 未做本地「基础 Agent vs Skill Agent」公平对照——该对照由平台在固定案例 × 3 次重复上
  产生；本包提供可复跑流程、合成自检与可复算的证据链。
- 隐藏案例的记录/协议/约束 schema 未知：映射由 Agent 读材料完成；SKILL.md 要求用
  `records.json` 的 `raw` 与 `materials.txt` 对照，不凭标题猜内容。
- 评估不包含联网全库检索（运行时若提供检索工具，其检索式/日期应由 Agent 额外记录并
  注明）；也不运行新实验，可行性是基于给定约束的判断。
- 创新点判定是证据基础上的判断，`partially_covered` 与 `not_covered_in_scope` 的边界
  取决于记录质量；没有充分记录时须标 `unclear` 并写入不确定性。
