# SUBMISSION — deep-research-literature-evidence（深度研究：综合证据，也说明边界）

作品：**deep-research-literature-evidence**（`SKILL.md` + `scripts/` + `reference/` + `templates/` + `examples/`）
公开链接：https://github.com/Ficere/research-audit-skills/tree/main/deep-research-literature-evidence

## 好任务

**真实问题**：科研人员交给 Agent 的往往不是一个能一次答完的问题，而是多步研究任务：先拆成
可分别检索的子问题，安排查什么/按什么顺序/何时停止，再取回材料，最后组织成有依据、有边界的
结论。现有 Agent 的典型毛病是：问题拆解只把原句改写成关键词；检索计划无依赖、重复查同一批；
工具调用不留参数与返回；证据表与正文脱节，结论句找不到原文段落；冲突结论直接取一方或一句
「尚存争议」；研究空白靠套话。本题评测正是三件事：**子问题拆解、结论回链到具体文献段落、
路径可按记录复跑**。

**为什么值得做**：证据综合要能进入真实科研判断，必须做到——每个子问题可独立检索；每条证据
能回到来源文件的具体分块/页码并逐字核对；每条结论回链到证据；冲突如实呈现并给出处理与边界；
空白区分「检索缺口」与「证据缺口」；建议受案例约束限制并说明不声称什么。本 Skill 把这套流程
固化为可重复、可校验的路径；平台用 3 个固定案例比较基础 Agent 与加载 Skill 的实际结果。

**边界**：不做单篇文献逐句精读、元数据/方法学审查、全文翻译或论文润色；只综合 `/input`
提供的真实材料，不联网补文献、不编造引用；不提供预置答案。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、10 条不变量、运行契约、
Step 0–6 可复制命令、D01–D15 FAIL 修法表、异常/降级表），读后可独立照做。

**文件清单**（提交包全部为文本：md/json/py/csv/html/txt，无二进制、无符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、规则、校验修法、限制 |
| `scripts/probe_env.py` | Python / PDF 路线（pdftotext / PyMuPDF / pypdf / pdfplumber / 内置回退）探测 |
| `scripts/read_case.py` | 研究问题、来源（S1..）、记录清单（R1..，链接 source_id）、纳排标准、约束、契约 |
| `scripts/extract_sources.py` | PDF/HTML/TXT/MD/JSON/CSV/DOCX → 按段落分块（`block_id`，PDF 带 `page`）+ 来源清单 |
| `scripts/grep_sources.py` | 按关键词/正则/来源/记录检索候选原文句，打印逐字句 + `block`/`page` 定位（含 JSON 输出） |
| `scripts/validate_evidence.py` | D01–D15 硬门禁：协议预注册、查询覆盖、全记录筛选、逐字引文+定位、关联一致性、claim 数字核对、冲突双方+处理、synthesis 覆盖、gap 类型+依据、建议逐条约束、纳入记录使用、来源解释、诚实性 |
| `scripts/assemble_outputs.py` | 校验通过后组装报告、子问题、检索计划、筛选台账(JSON/CSV)、证据矩阵(JSON/CSV)、claims/synthesis/conflicts/gaps/proposal、来源清单、validation、run_notes、`result.json`（契约映射） |
| `scripts/common.py` | 通用 I/O、哈希、HTML 文本 |
| `scripts/selfcheck.py` | 合成案例端到端 + 9 个负例；运行时生成简单 PDF 验证 PDF 路线 |
| `reference/*.md` | `analysis.json` schema 与 D01–D15 规则；逐字/强度/冲突/空白/建议政策；前瞻性协议与筛选台账；交付清单 |
| `templates/analysis.template.json` | analysis 骨架 |
| `examples/synthetic_case/` | 自造 4 来源（txt/md/html+PDF）+ 5 记录 + 合成 analysis |
| `examples/example_output/` | 合成案例运行产物（**示例**，非正式案例答案） |

**关键设计（针对评分点）**：

- **六类要点全覆盖留痕**：问题拆解（`subquestions.json`）、检索覆盖（`search_plan.json` +
  `screening_log.json/json.csv`）、证据回链（`evidence_matrix.json`，每行含 quote/locator/
  `quote_match`/direction/strength）、冲突证据（`conflicts.json` 双方 positions + 处理 + bounds）、
  综合结论（`synthesis.json`/`claims.json` 逐子问题状态）、研究空白（`gaps.json` 区分
  evidence_gap/search_gap + basis）。
- **逐字证据**：`validate_evidence.py` 把 quote 在其 locator（block/page）指向的块文本中做
  空白归一化精确匹配（其次大小写/标点宽松匹配），不通过即拒绝；`grep_sources.py` 给出可逐字
  复制的候选句与定位，降低 Agent 改写引文的风险。
- **前瞻性**: `protocol.pre_registered=true` + 纳排标准 + 每个子问题查询（含 scope/order/
  depends_on/stop_condition）；筛选对全部记录逐条 include/exclude + 标准编号 + 具体理由；
  汇总 PRISMA 式计数，可复跑。
- **冲突不糊弄**：必须两侧 claim/证据/positions + resolution（按范围调和/多数/有界未决）+
  推理；`unresolved_bounded` 必须写 bounds。
- **建议有界**：逐条回应 `case.json.constraints`（respected=true + how）；`not_claimed`、
  `uncertainty`、`bounded=true`；证据只引用已验证 claims；约束不满足不提出该建议。
- **异常诚实**：检索为空/子问题无证据 → `no_evidence` + gap；记录缺失 → 回退并写 limitation；
  PDF 无文本 → warning；纳入记录未用、来源未解释均被校验拒绝。

**最小调用示例**（合成输入，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/grep_sources.py" --work "$W" --query "retention 30 days"
# 写 $W/analysis.json（按 reference/schema.md）
python3 "$SKILL/scripts/validate_evidence.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

复现：`python3 scripts/selfcheck.py --work work` → `RESULT: PASS (29/29 checks)`。

**适用条件**：`/input` 有研究问题（`case.json`）与可读来源文件（PDF/HTML/文本/Office），
记录清单可有可无（缺失时按来源回退）；来源 schema 不固定，Agent 写 `analysis.json` 映射；
脚本仅用 Python 3 标准库（XLSX/复杂 PDF 有可用库时自动利用）。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 outputs/scripts/selfcheck.py --work work` → **`RESULT: PASS (29/29 checks)`**。
   合成案例：4 个来源（S1 课堂研究 txt、S2 队列 md、S3 综述 html、S4 随机试验 PDF——
   selfcheck 运行时由文本生成 PDF）、5 条记录（R5 为 R1 的重复会议摘要 → 排除 EC1）、
   3 个子问题、3 条查询、4 条纳入/1 条排除、5 条逐字证据、4 条 claim、1 个冲突、2 个 gap、
   1 个受 3 条约束的建议。
2. 发现：4 来源 / 5 记录全部链接到来源（R4→S4、R5→S1）；纳排标准 3+2、约束 3 条解析成功。
3. 抽取：4 个来源均有块（HTML 仅正文、跳过 head 重复标题）；PDF 由内置回退解析出 1 页 3 块；
   S4 候选句定位为 `page 1`，S1/S2/S3 为 `block b0002` 等。
4. 校验：`validate_evidence.py` D01–D15 全过，5 条引文全部 exact 命中（空白归一化）；
   证据矩阵 5 行、方向汇总 supports=5；筛选台账 `identified=5, screened=5, included=4,
   excluded=1, exclusion_reasons={EC1:1}`；报告含 `[S1 b0002]` 引用与 `p.1` PDF 引用、
   冲突 `X1 reconciled_by_scope`、gap `G1/G2`、建议 3 条约束表。
5. 契约：`result.json` 含 `case_id=SYN-DR-001` 与 10 个契约键，全部指向真实非空文件
   （research_report.md / subquestions.json / search_plan.json / screening_log.json /
   evidence_matrix.json / claims.json / conflicts.json / gaps.json / proposal.json / result.json）。
6. **9 个负例全部被拒**：引文改数字→D05（+D07 数字核对）；假来源→D05（+D06/D13）；漏一条
   筛选→D04；额外纳入记录未被证据使用→D12；冲突只留一侧 position→D08；claim 无证据→D07；
   建议把一条约束标为不满足→D11；gap 类型非法→D10；研究问题与 case 不一致→D14。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；未做本地“基础 Agent vs Skill Agent”
  对照——由平台在固定案例 × 3 次重复上产生；本包提供可复跑流程、合成自检与可复算的校验。
- 隐藏案例的来源数量/格式/记录清单/约束字段名可能不同：`read_case.py` 已做容错（多键名/
  回退），`analysis.json` 仍需 Agent 按 `reference/schema.md` 填写；若记录清单缺失，按来源
  回退为一条记录并在 limitations 写明。
- 证据强度/类型由 Agent 判断；逐字校验只保证引文存在于定位块中，不能证明证据与 claim 的
  语义关联最强（由报告/评审判断）。
- 内置 PDF 回退只覆盖简单文本 PDF；复杂版式/扫描件需外置工具或标注无法核对。
- 本文件与示例输出不含任何隐藏案例内容或 benchmark 分数。
