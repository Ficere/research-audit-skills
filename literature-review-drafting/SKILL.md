---
name: literature-review-drafting
description: 从一批真实文献生成可回链的综述草稿：先写定筛选标准并逐条筛选（处理重复、低相关、只有摘要无全文的记录），从纳入文献的方法/对象/结论分歧中归纳主题与子主题（不套用“背景/方法/挑战/展望”通用框架），建立带逐字引文与定位的证据表，把每条论断绑定到证据与段落，按证据强度区分“已证明/提示性/仍有争议/未知”的措辞，并列呈现冲突证据并把研究空白落到具体证据缺口，最后渲染带引用键的综述草稿 draft.md。适用于「写文献综述/综述草稿」「归纳主题」「做证据表」「把主张回链到原文」「写冲突与空白」等请求；输出 criteria、screening、themes、evidence_table、claims、paragraph_map、conflicts、gaps、draft、report 与符合 output_contract 的 result.json。
---

# 文献综述生成：综合证据，也说明边界

把一批真实文献做成一篇**每一句都能指回具体文献具体位置**的综述草稿。流程是四步而不是
“把摘要连起来”：按先写定的标准筛选 → 从文献实际分布归纳主题（不是套背景/方法/挑战/展望）→
建可定位的证据表与论断—证据对应 → 渲染带引用键的草稿，并把冲突与空白如实写出。不编造文献、
引文、数据或效应量；不把推断写成已被证明；不把矛盾结论抹平。

## 何时使用

- 「帮我写一篇关于 X 的文献综述 / 综述草稿」「把这几篇文献的主题归纳出来」「做一张证据表」
  「每条结论都标出引用出处」「哪些研究结论冲突/空白在哪」「区分已证明、提示性证据和仍有争议」。
- 输入：`/input/case.json`（研究问题、候选记录/已有检索结果、可能的标准、`output_contract`）与
  `/input/task.md`、`/input` 下题录/摘要/全文材料。
- 输出（默认 `/app/output`）：`criteria.json`、`screening.json/csv`、`themes.json/csv`、
  `evidence_table.json/csv`、`claims.json/csv`、`paragraph_map.json`、`conflicts.json`、
  `gaps.json`、`uncertainty.json`、`draft.md`、`audit_report.md`、`report.md`、`result.json`
  （并满足案例 `output_contract` 字段与文件名）。

**不适用**：单篇文献精读/翻译、语言润色、投稿选刊、事实层面的学术审查（这些由相邻技能承担）；
不做在线数据库接入/全局检索；不代替人工双筛或专家评审。

## 不可违反的规则

1. **标准先于写作**：先写 `criteria.clauses`（≥1 include + ≥1 exclude，含 id/可判定规则/
   operationalisation/优先级/硬约束/冲突策略/应用顺序），再逐条 `screening`；排除必须给条款 id
   或词表 reason code；不得在筛选途中放宽标准。
2. **全量筛选、处理边界**：每条输入记录都有 screening 条目；重复/预印本/同研究多篇报道逐条判断
   并合并为同一工作参与主题/证据计数（canonical 优先正式发表版），但不丢记录；低相关按条款排除
   并写理由；只有摘要无全文的，按摘要能确认的程度判断，无法确认就 `maybe`（不写进正文证据）；
   无摘要 → `maybe` + `no_abstract`。include 必须有摘要/来源中的逐字引文。
3. **主题从文献里长出来**：主题来自纳入文献的方法/对象/人群/结论分歧，不是通用框架标签；
   每个主题必须有 `name`、`definition`、`inclusion_rule`、`boundary_note`、`member_records`；
   名称不得是 `Background/Methods/Challenges/Future directions/背景/方法/挑战/展望` 之类通用词；
   多主题共享文献必须用 `overlaps_with` 声明；每篇纳入工作至少归入一个主题。
4. **证据表可定位**：每篇代表纳入工作 ≥1 条 evidence 行，字段完整（design/population/
   intervention/comparator/outcomes/key_finding/limitations；缺的写 "not reported"，无对照写
   "not applicable"），`evidence_strength ∈ strong/moderate/weak`，`quote` 逐字 + locator。
5. **每条论断回链**：`claims` 每条是完整陈述句；除 `type=unknown & strength=insufficient` 外至少
   1 条 evidence（纳入记录 + 逐字 quote + locator）；`type ∈ fact/inference/unknown`，
   `strength ∈ strong/moderate/weak/insufficient`，`stance ∈ supports/contradicts/mixed/neutral`；
   `weak/insufficient` 不得用 proves/demonstrates/confirms/establishes/causes/证明/证实/确证/
   毫无疑问 等强断言；`inference` 用可能/suggests/may/提示 等措辞。
6. **段落—论断—证据一一对应**：`sections` 定义章节（顺序/标题/主题）；`paragraphs` 定义段落
   （所属 section/theme、topic、claim_ids）；每条 claim 恰好属于一个段落且 theme 与段落一致；
   每个段落/章节非空；脚本据此渲染 `draft.md`——段落里每句都带 `[record_id]` 引用键。
   论断 `contradicting_evidence` 非空必须建 `conflicts` 且引用该 claim_id。
7. **冲突并列、空白有据**：`conflicts` ≥2 侧（各带纳入记录+立场+逐字引文），不取平均不选边；
   未解决写 explanation/data_needed；已解释写 explanation。`gaps` ≥1 条，具体到主题/证据缺口，
   写 `kind` 与 `what_would_fill`；不能写“需要更多研究”套话。
8. **只认输入**：候选文献、研究问题、标准、来源文本都来自输入；不编造文献、引文、数据或效应量；
   不声称在线检索/全局完备/人工双筛（除非输入明确提供）。输入 fixture/冲突 opinions 不当标准
   答案，冲突按规则留痕。
9. **诚实状态**：有限快照；`status=ok`（有纳入）/`partial`（无纳入）；缺摘要/缺全文/缺元数据
   分别写明；不确定项进 `uncertainty`；`maybe` 不进正文证据。
10. **文本输出**：最终输出全部为 `.json/.md/.csv/.txt`；不写平台分数/未发生的对照；不写凭证。

## 默认原因码（输入另有规定以输入为准）

`wrong_population`、`wrong_intervention`、`wrong_design`、`wrong_outcome`、`wrong_setting`、
`out_of_scope`、`not_primary`、`duplicate`、`no_fulltext`、`language`、`date`、
`abstract_only_unverifiable`、`no_abstract`、`other`、`in_scope`、`included`、
`method_reference`、`background`、`conflict`、`superseded_version`、`not_retrieved`、
`no_outcome`、`wrong_comparator`、`off_topic`（也可直接用条款 id）。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`（研究问题、记录/查询、标准、`output_contract`）、`/input/task.md`、`/input` 材料 |
| 工作目录 | `/app/work`（`analysis.json` 全部结构化判断；校验/运行说明） |
| 输出目录 | `/app/output`（最终交付；全部文本） |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出完整可回链结果再改进 |
| 资源限制 | 文本文件 ≤50 个、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅 Python 3 标准库 |
| 输出 | 见上；`result.json` 必含 `case_id` + `output_contract` 每个字段（输出目录内相对路径） |
| 状态 | `ok`（有纳入）/ `partial`（无纳入或材料不可读），由脚本按实情填写 |

脚本只用 Python 3 标准库；PDF 优先 `pdftotext`，其次 PyMuPDF/pdfplumber/pypdf；无法解析的文件
记入 inventory，不编造内容（可用运行时 PDF 工具转文本后重跑）。

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"       # 可选
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

读 `work/schema_report.md`、`work/input_model.json`、`work/criteria.json`、
`work/queries.json`、`work/contract.json`：确认 case_id、研究问题、记录数、输入给的标准、
`output_contract` 字段/文件名。**task.md 另有要求（字段/格式/主题/语言）时以 task.md + case.json
为准，并在 criteria/report 写明来源。**

### Step 1 — 抽取来源文本与定位

```bash
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
```

得到 `work/source_text.json`（`文件#bNNNN` 块）与 `work/source_inventory.md`；确认每篇记录有
哪些可读文本、哪些只有摘要/没有摘要。

### Step 2 — 生成工作清单与 `analysis.json` 模板

```bash
python3 "$SKILL/scripts/make_analysis.py" --work "$W"
```

读 `work/worklist.md` 的逐条 record card。`work/analysis.json` 是空结构化模板：`criteria`、
`screening`（每条记录一项，保持 record_id）、`themes`、`evidence`（每条记录一行空模板）、
`claims`、`sections`、`paragraphs`、`conflicts`、`gaps`、`draft_metadata`、`limitations`。

### Step 3 — 填写 `work/analysis.json`（可按节增量编辑）

1. **criteria**：≥1 include + ≥1 exclude；`{id,type,rule,operationalisation,priority,hard}`；
   `conflict_policy`（硬排除优先/含糊→maybe）；`application_order`（同一套标准用于所有记录）；
   `version`。
2. **screening**（每条记录一项）：`decision ∈ include/maybe/exclude`；`reason` 具体句；
   `reason_codes`（条款 id/词表，exclude 必填）；`quote` 驱动判断的摘要/来源逐字句（include 必填）；
   `locator` 可选；`notes`。重复/预印本同内容也判断并加 `duplicate`；无摘要 → maybe + `no_abstract`。
3. **themes**（≥2 个，若纳入工作 ≥2）：`{theme_id, name, definition, inclusion_rule,
   boundary_note, member_records:[record_id...], subthemes:[...], overlaps_with:[theme_id...]}`。
   - 名称是领域具体的主题（不是 Background/Methods/Challenges/Future/背景/方法/挑战/展望）；
   - `member_records` 用纳入记录（含重复版本可；但每篇纳入工作/代表记录必须在至少一个主题）；
   - 多主题共享文献 → 至少一侧 `overlaps_with` 声明；边界写清“不包含什么”；
   - 主题归纳依据来自 methods/objects/populations/findings 分歧，在报告中可解释。
4. **evidence**（仅代表纳入工作，即合并组 canonical；模板里其他记录可留空，若填了 duplicate
   记录会被拒）：每行 `{record_id, theme_id, design, population, intervention, comparator,
   outcomes, key_finding, limitations, evidence_strength, quote, locator}`；
   `theme_id` 必须包含该记录；`evidence_strength ∈ strong/moderate/weak`；所有文本字段填全
   （缺的写 "not reported"，无对照写 "not applicable"）；`quote` 逐字支持 key_finding。
5. **sections**：`[{section_id, heading, theme_id, order}]`，顺序与叙事线；每个 section 有 ≥1 段。
6. **paragraphs**：`[{paragraph_id, section_id, theme_id, topic, claim_ids:[...]}]`；topic 写
   段落主题；claim_ids 非空；theme 与 section/claims 一致。
7. **claims**：`{claim_id, claim, theme_id, paragraph_id, type, strength, stance, evidence:
   [{record_id,quote,locator}], contradicting_evidence:[...]}`；claim 是完整陈述句（会直接进草稿
   正文，写法应与综述一致）；每条恰好属于一个段落；`type=unknown & strength=insufficient`
   可无 evidence；`contradicting_evidence` 非空 → 建 conflict 引用该 claim_id。
8. **conflicts**：`{conflict_id, claim_id, description, sides:[{record_id, position, quote}],
   unresolved, explanation, data_needed}`；≥2 侧、各带逐字引文。
9. **gaps**：`{gap_id, theme_id, gap, kind, what_would_fill, evidence_ids}`；≥1 条；
   kind ∈ no_studies/indirect_only/method_limited/population_missing/inconsistent/measurement_gap/other。
10. **draft_metadata**：`title`（≥4 字）、`audience`、`scope_statement`（≥10 字，写清基于给定
    文献集/范围/限制）、`abstract_summary`、`limitations`。
11. **limitations**：≥1 条具体局限（≥8 字，会进草稿“局限”节）。

### Step 4 — 校验与构建（硬门禁）

```bash
python3 "$SKILL/scripts/build_lr.py" --work "$W"
echo "exit=$?"
```

失败时读 `work/validation_report.json` 的 `errors` 逐条修 `analysis.json` 再跑：常见为漏记录、
include 缺引文、exclude 缺原因码、主题名泛化、纳入工作未归入主题、主题重叠未声明、证据字段缺失/
引文不逐字、论断无证据/措辞过强、claim 不在段落或重复归属、反证无 conflict、gap 无主题/空泛。
通过后 `work/` 生成 criteria/screening/themes/evidence_table/claims/paragraph_map/conflicts/gaps/
uncertainty。

**复核**：看 `themes.json.coverage` 是否全覆盖；`paragraph_map.json` 是否每条 claim 都在且只在一个
段落；`draft.md`（Step 5 生成）读起来是否语句通顺、引用/强度标注合理；不需要的自由文本由脚本
渲染，不要另写一份冲突的草稿。

### Step 5 — 渲染草稿并组装最终输出

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

再次门禁并渲染 `$O/draft.md`：标题 + 范围 + 引言 + 各章节段落（每句带 `[record_id]` 引用、
弱证据/分歧标注、反证标注）+ 冲突/空白/局限 + 论断—证据对照表；同时写 `criteria.json`、
`screening.json/csv`、`themes.json/csv`、`evidence_table.json/csv`、`claims.json/csv`、
`paragraph_map.json`、`conflicts.json`、`gaps.json`、`uncertainty.json`、`audit_report.md`、
`report.md`、`result.json`（含 `case_id` + 全部 contract 字段；未知字段生成指针）。

### Step 6 — 交付前自检

```bash
python3 - <<'PY'
import json, os
r = json.load(open('/app/output/result.json'))
assert r.get('case_id')
contract = json.load(open('/app/work/contract.json'))['items']
for c in contract:
    f = c['field']
    assert f in r and os.path.getsize(os.path.join('/app/output', r[f])) > 0, f
print('CONTRACT CHECK PASS', len(contract))
PY
ls -l "$O"
```

读一遍 `$O/draft.md`：主题标题是否来自文献（非通用框架）、每句是否有引用键、弱证据/冲突/未知是否
如实标注、空白是否具体。**不要**把平台分数或未做的对照写成已完成。

## 异常处理

| 情况 | 处置 |
|---|---|
| 候选集为空 | `screening` 空、`themes/claims` 空、`draft.md` 仍生成（说明无纳入文献）、`status=partial`、contract 字段仍写全 |
| 低相关/离题记录 | 按排除条款 exclude + reason code + 理由；不进主题/证据/草稿 |
| 重复文献/预印本/同研究多篇 | 全部逐条筛选（内容相同加 `duplicate`）；合并组只选 canonical 做证据行与主题归并；报告写合并组 |
| 只有摘要无全文 | 按摘要可确认的条款判断；metadata 不足/无法确认 → maybe；不声称读过全文，不把摘要未报告的细节写进证据字段（写 not reported） |
| 缺摘要 | maybe + `no_abstract`；不凭标题编造设计/结果；不进草稿正文结论 |
| 结论冲突/方法互斥 | 不抹平；conflicts 并列 ≥2 侧带逐字引文；论断用 mixed/weak 或矛盾证据；未解决写数据需求 |
| 主题天然重叠/跨主题 | 允许成员重叠但必须 `overlaps_with` 声明；或在 boundary_note 写清归属规则 |
| 输入给了现成标准/主题框架 | 标准优先用输入的（在 criteria 写明来源）；若输入强制通用主题框架，按输入执行但在报告注明它与“从文献归纳”的冲突并说明如何落地子主题 |
| 输入 fixture/冲突 opinions | 保留 flags；不把 fixture 当标准答案；相关判断留痕/进 uncertainty |
| 契约未知字段 | 自动生成指针 json（列全部规范输出）；不要删字段 |
| PDF/权限异常 | 只用可读文本；来源解析失败记入 sources/uncertainty；相关记录按缺失信息处置 |

## 质量自检清单

- [ ] `criteria` 在 `screening` 之前写定（≥1 include + ≥1 exclude + 冲突策略）；排除均有条款/原因码。
- [ ] 每条记录都有 screening；include 有逐字引文；重复/预印本合并计数但全部筛选。
- [ ] 主题 ≥2（纳入工作 ≥2 时）、名称非通用框架、有定义/纳入规则/边界/成员/重叠声明；所有纳入工作被覆盖。
- [ ] 每篇代表纳入工作至少 1 行 evidence，字段完整、strength 合法、quote 逐字可定位。
- [ ] 每条 claim 有 evidence（除 unknown/insufficient）、强度与措辞一致、属于且仅属于一个段落、theme 一致。
- [ ] 反证必有 conflict 引用；冲突 ≥2 侧带引文；gaps ≥1 且具体到主题与缺口。
- [ ] `draft.md` 每句有引用键；有力/无力的措辞与强度匹配；冲突/空白/局限齐全。
- [ ] `result.json` 有 case_id + 全部 contract 字段且文件非空；`status` 诚实。
- [ ] 输出全文本；无平台分数/未做对照/凭证。

## 参考文件

- `reference/screening_and_standards.md` — 标准写法、边界记录（重复/低相关/仅摘要/无摘要）、筛选留痕。
- `reference/themes_and_evidence.md` — 主题归纳方法与边界、证据表字段与强度、论断—证据—段落对应。
- `reference/drafting_and_claims.md` — 论断措辞与强度、冲突/空白写法、草稿渲染结构与自检。
- `reference/schema.md` — `analysis.json` 与各输出字段/枚举。
- `reference/quality_checklist.md` — 交付前检查与常见失败。
- `templates/analysis.template.json` — 空白结构化模板。
- `examples/synthetic_case/`、`examples/example_output/` — 合成示例（非正式案例答案）。

## 限制

- 只基于输入文献集做筛选、归纳、证据组织与草稿生成；不执行在线检索、不保证全局覆盖/新颖性；
  未做人工双筛或领域专家评审。
- 主题归纳与论断强度是结构化判断 + 门禁校验，仍需人复核；证据只覆盖输入摘要/可读全文。
- 草稿由结构化论断渲染（保证引用回链与措辞—强度一致），文采/风格有限；不改写输入事实。
- 平台评分/对照由平台产生，本 Skill 不输出任何平台分数。
