---
name: deep-research-literature-evidence
description: 面向深度研究 Agent 的证据综合 Skill：把研究问题拆成可独立检索的子问题（含依赖），先写前瞻性检索/筛选协议（纳入排除标准、查询式、来源范围、顺序、停止条件），对每条识别到的记录做纳排判定并留理由，从 PDF/HTML/文本来源抽取**逐字原文+可定位证据**，建立子问题→证据→结论的回链矩阵，如实呈现冲突证据并用「按范围调和/多数支持/有界未决」给出处理与边界，区分检索缺口与证据缺口，输出受案例约束限制的有界建议与不确定项，最后产出研究综述报告、证据矩阵、筛选台账、claims/conflicts/gaps/proposal 与含 case_id 及全部 output_contract 字段的 result.json。适用于「帮我做文献综述/综合这些来源回答研究问题/证据矩阵/系统筛选/冲突结论怎么处理/研究空白与有界建议」等请求。
---

# 综合证据，也说明边界（Deep Research and Literature Evidence）

围绕固定研究问题组织文献证据。判断做得好不好，不看回答多长、调用多少工具，而看三件事：
**问题被拆成了哪些可独立检索的子问题**、**每条结论能否回链到具体文献段落**、**整条路径能否
被他人按记录复跑**。因此本 Skill 把流程固化为：问题拆解 → 前瞻性检索/筛选协议 → 全记录
筛选台账 → 逐字原文证据（带分块/页码定位）→ 结论回链 → 冲突处理 → 有依据的空白 →
受约束的有界建议 → 硬校验门禁 → 组装报告。

## 何时使用

- 「根据这些资料回答研究问题」「做文献综述/证据综合/系统筛选」「拆成子问题并规划检索」
- 「每条结论要能回到原文段落」「这些研究结论互相冲突怎么办」「研究空白/适用范围/不能声称什么」
- 「给一个有边界的建议/方案（在给定约束下）」
- 输入：`/input/case.json`（研究问题、范围、纳排标准、约束、`output_contract` 等）、
  `/input/task.md`，以及来源文件（PDF/HTML/TXT/MD/JSON/CSV/DOCX）与记录清单
  （`case.json.records` 或 `records/papers/library/manifest` 文件）。

**不适用**：单篇文献逐句精读、元数据/方法学审查、全文翻译、论文写作润色；不做新的实验
或数据集分析；本 Skill 只综合 `/input` 提供的真实材料，不联网补文献、不编造引用。

## 不可违反的规则（违反即缺陷）

1. **只认输入**：引用必须来自 `/input` 的真实来源；不编造文献、作者、年份、页码、数字；
   来源里没有的写「证据不足/无法确定」。
2. **逐字证据**：每条 evidence 的 `quote` 必须能在其 `locator`（`block` 或 `page`）定位的
   块文本中逐字找到（空白/弯引号可归一化）；`locator` 必须可解析。
3. **前瞻性协议**：`search_plan.protocol.pre_registered=true`，先写纳入/排除标准再筛选；
   每个子问题至少一个查询（含查询式、来源范围、顺序、停止条件）；查询依赖无环。
4. **全记录筛选**：每条识别到的记录恰好一条判定（include/exclude），带标准编号与具体理由；
   排除理由要对应排除标准；纳入记录必须被至少一条证据使用（否则排除或补证据）。
5. **结论可回链**：每个 claim 至少一条 evidence；evidence 必须挂在存在的 claim 与子问题上；
   `key_numbers` 里的每个数字必须出现在其关联引文中。
6. **冲突如实处理**：冲突必须列双方（支持/反对两方 claim 与证据），并给出处理方式与理由：
   `reconciled_by_scope`（按范围/剂量/时长调和）、`supports_majority`、`contradicts_majority`、
   `unresolved_bounded`（未决必须写明确 `bounds`）；禁止只写「仍有争议」了事。
7. **空白有据**：每个 gap 标明 `type`（`evidence_gap` 证据缺口 / `search_gap` 检索缺口）并写
   依据（引用具体记录/证据/查询或说明检索覆盖）；禁止套话（「需要更多研究」）且无依据。
8. **有界建议**：`proposal` 必须逐条回应 `case.json` 的每个约束（`respected=true` + `how`），
   列出支撑 claims、`bounded=true`、`not_claimed`（不声称什么）和 `uncertainty`；不得越过
   证据范围（未测的窗口/人群/学科不得声称）。
9. **区分三类陈述**：`claim_type` 标 `fact`（来源直接陈述）/`inference`（合理推断）/
   `uncertain`（无法确定）；综合文本不得把推断写成事实。
10. **输出契约与诚实**：`/app/output/result.json` 必含 `case_id` 与全部 `output_contract`
    字段（相对路径、文件真实存在）；校验未过不组装；材料缺失/解析失败写 warning 与
    limitations；不预置答案、不提交。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、来源文件、记录清单 |
| 工作目录 | `/app/work` ｜ 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅用 Python 3 标准库 |
| 输出 | `research_report.md`、`subquestions.json`、`search_plan.json`、`screening_log.json/.csv`、`evidence_matrix.json/.csv`、`claims.json`、`synthesis.json`、`conflicts.json`、`gaps.json`、`proposal.json`、`source_inventory.json`、`validation_report.json`、`run_notes.json`、`result.json` |
| result.json | `case_id` + 每个 `output_contract` 键（相对路径），另含 `status`、`research_question`、`summary`、`sources`、`uncertainty`、`limitations`、`run` |
| 状态 | `ok`（校验通过并组装）｜`partial`（材料/证据不全时在 limitation/uncertainty 写明） |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
```

- 记下 `pdf_routes`、`CASE_ID`、`RESEARCH_QUESTION`、`SCOPE`、`SOURCES`（S1..）、`RECORDS`
  （R1..、对应来源）、`CRITERIA`、`CONSTRAINTS`、`OUTPUT_CONTRACT_KEYS`。
- **完整读 `$I/task.md`**：每案可能给出具体研究子问题/要求的六类要点（问题拆解、检索覆盖、
  证据回链、冲突证据、综合结论、研究空白）与额外契约字段；记下并在 Step 3/4 体现。
- 若 `case.json` 的 `records`/`constraints`/`criteria` 键名不同，`read_case.py` 已做容错；
  在 `$W/case_brief.json` 的 `case_raw` 核对你关心的字段。

### Step 1 — 抽取可定位文本

```bash
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
```

- 产出 `$W/extracted/documents.json`：每来源按段落分块（`block_id`=bNNNN；PDF 块带 `page`），
  记录 `sha256`；`source_inventory.json`、`extraction_report.json`（warnings/route）。
- PDF 自动选路：pdftotext → PyMuPDF/pypdf/pdfplumber → 内置简单 PDF 回退；扫描件无文本时
  写 warning，不编造内容。

### Step 2 — 检索候选原文（取逐字引用与定位）

```bash
python3 "$SKILL/scripts/grep_sources.py" --work "$W" --query "retention 30 days"
python3 "$SKILL/scripts/grep_sources.py" --work "$W" --query "conflict|limitation" --regex
python3 "$SKILL/scripts/grep_sources.py" --work "$W" --source S2 --out "$W/cands_s2.json"
```

- 输出候选句：`source_id`、`block_id`/`page`、命中句与所属段落。**逐字复制**候选句作为
  `quote`，把打印的 `block_id` 或 `page` 作为 `locator`。
- 找不到时换关键词/语言、用 `--regex`，或直接读 `documents.json` 找原句；不要改写引文。

### Step 3 — 写 `$W/analysis.json`（核心）

按 `$SKILL/reference/schema.md` 与模板 `templates/analysis.template.json` 写：

- `research_question`：与 `case.json` 一致（不要改写，校验会比对）。
- `subquestions[]`：`id/text/type/depends_on`；至少覆盖研究对象、机制/方法、时间/范围/比较等
  原问题维度；类型用 `effect/mechanism/method/comparison/scope/time/feasibility/prevalence/other`。
- `search_plan.protocol`：`pre_registered:true`、`screening_stage`、`date`、`registration_note`；
  `queries[]`：`id/subquestion_id/query/scope/order/depends_on/stop_condition`；每个子问题至少
  一个查询；先主干后分支，避免重复查同一批。
- `screening.decisions[]`：覆盖全部 `$W/extracted/records.json` 的记录；`decision`
  `include|exclude`、`criterion`（纳入/排除标准编号或原文，如 `IC1`/`EC1`）、`reason`（具体，
  引用记录特征）、`stage`。标准可复制 `case.json` 的纳排标准到 `screening.criteria`。
- `evidence[]`：每条 `evidence_id/claim_id/subquestion_id/record_id/source_id/quote/locator/
  paraphrase/direction/evidence_type/strength/applies_to/limits`。`direction` 表示证据相对
  其关联 claim 的方向（`supports/contradicts/context`）；`evidence_type`
  `empirical/review/theoretical/protocol/other`；`strength` `high/medium/low`。
- `claims[]`：`claim_id/subquestion_id/text/status/claim_type/evidence_ids/conflict_ids/
  key_numbers`。`status` `supported|partially_supported|contested|unsupported`；
  `claim_type` `fact|inference|uncertain`；`key_numbers` 写要核对的数字字符串。
- `synthesis[]`：每个子问题恰好一条：`subquestion_id/status`（`answered|partially_answered|
  no_evidence`）/`text`/`claim_ids`/`gap_ids`；answered/partially 必须有 claims；no_evidence
  必须挂 gap。
- `conflicts[]`：`conflict_id/subquestion_id/claim_ids/evidence_ids/positions[]/resolution/
  resolution_text/bounds`；`positions` 必须含 `supports` 与 `contradicts` 两侧并指向 claim；
  `resolution` ∈ `reconciled_by_scope|supports_majority|contradicts_majority|unresolved_bounded`；
  unresolved 必须写 `bounds`。
- `gaps[]`：`gap_id/subquestion_id/type`（`evidence_gap|search_gap`）/`statement`/`basis`/
  `linked_evidence_ids/linked_query_ids/linked_record_ids`；basis 要具体（引用编号/说明检索覆盖）。
- `proposal`：`title/audience/actions[]/evidence_claim_ids[]/constraints[]/bounded:true/
  not_claimed[]/uncertainty`；`constraints[]` 必须逐条覆盖 `case.json.constraints`
  （`constraint` 抄原文或明确对应、`respected:true`、`how` 具体说明如何满足）。
- `limitations[]`、`sources_not_used[]`（未用来源须写原因）。

### Step 4 — 校验门禁

```bash
python3 "$SKILL/scripts/validate_evidence.py" --work "$W"
```

必须 `RESULT: PASS`。常见 FAIL 与修法：

| 检查 | 含义 | 修法 |
|---|---|---|
| D01 | 缺顶层键/`analysis.json` 不存在 | 按 schema 补齐 |
| D02 | 子问题 id/type/依赖有误或成环 | 改 id/type/depends_on |
| D03 | 协议未预注册/缺标准/查询未覆盖子问题/缺范围或停止条件 | 补 `protocol`/`criteria`/`queries` |
| D04 | 记录漏筛/重复/标准不对/理由空 | 补齐每条记录判定，理由具体 |
| D05 | 引文与 locator 对不上/来源不存在 | 用 `grep_sources.py` 逐字取句与定位；修 source_id |
| D06 | evidence 关联到不存在的 claim/子问题/未纳入记录/来源不符 | 修 `claim_id/subquestion_id/record_id/source_id` |
| D07 | claim 无证据/缺支持证据/数字不在引文里/claim_type 不合法 | 补证据或改数字/状态 |
| D08 | 冲突缺另一侧/缺 claim 或证据/处理方式或理由不足 | 补双方 positions 与 resolution_text（未决写 bounds） |
| D09 | 子问题没有 synthesis 或状态与 claims/gaps 不匹配 | 每个子问题一条 synthesis |
| D10 | 空白缺类型/依据/关联编号，或套话 | 写 evidence_gap/search_gap + 具体 basis + 关联 id |
| D11 | 建议缺动作/缺约束回应/约束未满足/缺 not_claimed/uncertainty | 按 `case.json.constraints` 逐条补 |
| D12 | 纳入记录没有被任何证据使用 | 补 evidence，或改为 exclude 并写理由 |
| D13 | 来源未被解释/证据引用未知来源 | 加证据、排除其记录或写 `sources_not_used` |
| D14 | 研究问题与 case 不一致/limitations 非列表 | 抄 `case.json` 原文 |

### Step 5 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

- 先跑校验门禁，失败拒绝组装（退出码 1）；通过后写全部 JSON/CSV/MD 与 `result.json`，打印
  `CONTRACT: {...}`。
- 契约键自动映射：report→`research_report.md`、subquestion→`subquestions.json`、
  search/query/protocol→`search_plan.json`、screen/prisma→`screening_log.json`、
  evidence/matrix→`evidence_matrix.json`、claim→`claims.json`、synthesis→`synthesis.json`、
  conflict→`conflicts.json`、gap→`gaps.json`、proposal→`proposal.json`、
  source/inventory→`source_inventory.json`、validation→`validation_report.json`、
  result→`result.json`；文件名提示来自契约值（如 `"report": "review.md"`）；不认识的键写
  `<slug>.json` 摘要。需要重定向写 `$W/contract_overrides.json`（`{"键":"产物.json"}`）。
- 检查：`ls -l "$O"`；`result.json` 含 `case_id` 与全部契约键并指向非空文件；报告中的引文
  与 `evidence_matrix.json` 一致；`evidence_matrix.json` 的 `quote_match` 为 exact/loose。

### Step 6 — 收尾、异常与降级

| 情况 | 处置 |
|---|---|
| 参考文献/来源是 PDF | `probe_env` 路线；解析无文本（扫描件）写 warning，在 limitations 说明并降低证据强度/标注无法核对 |
| 来源是非结构化长文 | `grep_sources.py` 找候选句；读 `documents.json` 段落；逐字复制，不概括成引文 |
| 记录清单缺失 | `read_case.py` 回退为每个来源一条记录（标题=文件名）；在 limitations 说明记录清单来自来源回退 |
| 某记录无对应来源文件 | 该记录必须排除（理由：无全文/无法核对）或 `sources_not_used` 说明；证据不能引用无来源记录 |
| 检索为空/某子问题无证据 | 该子问题 synthesis 写 `no_evidence` 并挂 gap（`search_gap` 或 `evidence_gap`），不要编造证据 |
| 结论互相冲突 | 写 conflict：双方 claim+证据+positions；按范围/剂量/时长/设计调和，或明确有界未决 |
| 约束无法满足 | 该建议不应提出：调整 actions 直到每条约束 `respected=true`；不能声称的写进 `not_claimed` |
| 超长文档/时间不够 | 先保主干：拆解+协议+筛选+至少每个 included 记录/子问题一条证据+冲突与空白 → 校验 → 组装；未覆盖写 limitations |

### 效率建议（64 请求 / 900 秒内）

- Step 0–1 共 3 条命令各一次；`read_case` + `extract_sources` 一次读完所有来源元数据。
- 用 2–4 次 `grep_sources.py` 批量找候选句（可 `--out` 存候选），再读一次 `documents.json`
  补全上下文。
- 写 `analysis.json` 1 次（可先写精简版），`validate_evidence` 失败按表修 1–2 次，`assemble`
  1 次；报告/CSV/矩阵/`result.json` 都由脚本生成，不要手写整份报告。
- 时间接近上限：先写覆盖文件+7 个键的可校验 analysis，跑通 validate→assemble，再改内容重跑。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /app/work
```

用自造合成案例（4 个来源：txt/md/html + 运行时生成的 PDF；5 条记录，1 条重复报告被排除；
5 条逐字证据、4 条 claim、1 个冲突、2 个 gap、1 个受 3 条约束的建议）跑通
发现→抽取→检索候选→校验→组装，并测 9 个负例（改引文、假来源、漏筛选、纳入记录未用、
冲突缺一侧、claim 无证据、约束未满足、gap 类型非法、研究问题不一致）。预期
`RESULT: PASS (29/29 checks)`。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | 探测 Python/PDF 路线与目录 |
| `scripts/read_case.py` | 发现研究问题、来源、记录清单（链接 source_id）、纳排标准、约束、契约 |
| `scripts/extract_sources.py` | 全来源→带 `block_id`/`page` 的段落块 + 来源清单 + 抽取报告 |
| `scripts/grep_sources.py` | 在来源块中检索候选原文句，返回逐字句 + 精确定位 |
| `scripts/validate_evidence.py` | D01–D15 硬门禁（协议/筛选/逐字引文/回链/冲突/空白/建议/诚实） |
| `scripts/assemble_outputs.py` | 组装报告、子问题、检索计划、筛选台账、证据矩阵、claims/synthesis/conflicts/gaps/proposal、来源清单、`result.json` |
| `scripts/common.py` | 通用 I/O、哈希、HTML 文本 |
| `scripts/selfcheck.py` | 合成案例端到端 + 9 个负例（含运行时生成 PDF） |
| `reference/schema.md` | `analysis.json` 全字段与校验规则、输出字段 |
| `reference/evidence_policy.md` | 逐字引文/定位/强度/冲突/空白/建议的判定政策 |
| `reference/protocol.md` | 前瞻性检索与筛选协议写法、PRISMA 式计数、可复跑记录 |
| `reference/checklist.md` | 交付前检查清单与常见 FAIL 修法 |
| `templates/analysis.template.json` | analysis 骨架 |
| `examples/synthetic_case/` | 合成输入（4 来源 + 5 记录 + analysis.synthetic.json） |
| `examples/example_output/` | 合成案例运行产物（**示例，不是正式案例答案**） |

## 限制

- 只综合 `/input` 提供的来源；不联网检索、不补全缺失的文献元数据；记录清单缺失时回退为
  每来源一条记录并在 limitations 写明。
- 逐字引文校验做空白/弯引号归一化；跨段落拼接的引文会被拒绝（需按块引用）。
- 证据强度/类型由 Agent 判断并写入（无自动质量评分）；研究空白依赖检索覆盖与证据不足的
  显式记录，不宣称「全球首次/全面无遗漏」。
- PDF 内置回退只支持简单文本 PDF；复杂版式/扫描件需外置工具或标注无法核对。
- 建议受案例给出的约束限制；未给出的约束不臆造，无法满足时在 `not_claimed`/`uncertainty` 说明。
