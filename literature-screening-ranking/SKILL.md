---
name: literature-screening-ranking
description: 候选文献的相关性判断、分层筛选与可解释排序：对给定研究问题与候选文献集逐条判定 include/maybe/exclude 与 core/method/background 层级，按研究对象/方法/证据（而不是标题关键词）打结构化分并稳定排序，合并预印本/正式版/重复导出，把互相冲突的标注升级人工复核，逐条输出可复核的引文与理由。适用于「帮我筛这批文献」「哪些该读/该引」「按相关性排序」「去重并给出优先级」「为什么这篇被排除」等请求；输出 screening、ranking、evidence_log、merge_report、conflicts、omissions 与符合 output_contract 的 result.json。
---

# 文献筛选与智能排序：每条去留可复核，关键文献排前面

把一批候选文献变成**可复核的筛选表 + 可解释的优先级顺序**。判断依据是摘要/原文里研究对象、
研究设计、方法、证据与时间范围，不是标题里有没有关键词；预印本/正式版/重复导出合成一个
排位；互相矛盾的标注不取平均、不擅自裁定，升级人工；每一条去留都能回链到逐字引文与条款。

## 何时使用

- 「从这批候选文献里筛出相关文献并按优先级排序」「哪些是核心证据、哪些只作方法参考/背景」
  「排除不相关的，说明每条为什么」「同一篇文章的预印本和正式版算一篇」「有两位标注者意见
  冲突怎么办」「关键论文被埋在第 40 位以后」。
- 输入：`/input/case.json`（研究问题、实际查询输入、候选文献/各轮检索结果、可能的纳排标准或
  标注词汇、`output_contract`）与 `/input/task.md`，以及 `/input` 下题录/摘要/全文等材料。
- 输出（默认在 `/app/output`）：`screening.json`、`screening.csv`、`ranking.json`、
  `ranking.csv`、`evidence_log.json`、`merge_report.json`、`conflicts.json`、
  `omissions.json`、`audit_report.md`、`report.md`、`result.json`（并满足案例的
  `output_contract` 字段与文件名）。

**不适用**：在线数据库接入与抓取、全文精读/翻译、论文写作、系统综述全文流程（见其他 Skill）；
不做与候选集无关的领域知识补写。

## 不可违反的规则

1. **全量覆盖**：候选集里的**每一条**记录（包括重复导出、缺摘要、标记为 fixture 的记录）都必须
   得到一条 judgment；不得悄悄丢记录。重复/版本变体在筛选表保留、在排序中合并为一个 group。
2. **只认输入**：研究问题、查询、纳排标准、标注词汇、`k`、候选记录都来自输入；输入没给的
   不要编造（例如不要虚构未提供的检索结果、引用、人工筛选结论）。
3. **标题关键词不是相关性**：标题命中关键词但研究对象/人群/设计/结局不匹配 → 排除；
   标题没命中但摘要直接对题 → 纳入并前移。理由里写清依据的是摘要/原文的哪句话。
4. **判断先于排序**：先逐条写 `decision`/`tier`/分项判断与引文，再由脚本按固定公式算分排序；
   不允许直接手填一个总分或凭感觉调顺序。
5. **include 必须有逐字证据**：每条 include 至少 1 条 `evidence_quotes`，引文必须逐字出现在该
   记录的标题/摘要/供给文本或链接到的来源文件（校验会做规范化匹配，找不到即拒收）。
6. **信息不足 ≠ 不相关**：没有摘要、年份/作者缺失、范围模糊、无法确认设计 → `maybe` + 缺失说明
   + `abstract_missing`/`metadata_incomplete` 等 reason code；不要为了降低待定区而猜。
7. **冲突升级人工**：输入里互相矛盾的标注/意见（opinion/reviewer/label 等字段）不取平均、不
   擅自裁定；默认 `maybe` + `needs_human_review=true`。只有写出 `override_reason` 并给证据才
   能覆盖。fixture 里故意制造的分歧不是标准答案。
8. **版本合并有规则**：DOI/arXiv/PMID/PMCID 相同，或规范化标题相同且作者/年份相容 → 同组；
   标题相同但第一作者不同且无共享标识 → 不合并，进 ambiguity 队列。canonical 优先正式发表版。
9. **分数与平局可复算**：分数只由结构化分项按固定公式得到；平局按固定键链处理并写进报告。
10. **诚实状态**：这是有限快照（只筛给定候选集）；没有在线检索/全局召回/人工双筛，不声称做了。
    `result.json` 的 `status` 为 `ok`（有 include 且全量覆盖）或 `partial`（无 include）；材料读不了
    要说明，不补造。

## 默认标签体系（输入另有规定时以输入为准）

| 字段 | 取值 | 判定 |
|---|---|---|
| `decision` | `include` | 与问题直接相关（核心证据）或确有方法/背景价值；有可引用的证据句 |
| | `maybe` | 信息不足（缺摘要/元数据）、范围边界、或存在未解决冲突；交人工复核 |
| | `exclude` | 明确因对象/人群/设计/结局/时间/语言/类型不匹配而排除；写 reason codes |
| `tier`（仅 include） | `core` | 直接回答研究问题、对象与方法都匹配的关键证据 |
| | `method` | 方法/测量/评价工具/报告规范等方法参考 |
| | `background` | 背景、流行病学、机制综述等非直接证据 |
| `tier`（maybe/exclude） | `none` | 必须为 `none` |
| `label`（可选） | 输入给的标注词 | 若输入给了 label 词表，`label` 必须取自该词表；没有可留空，脚本按 tier 填默认 |

**reason_codes 词表**（可多选）：
排除类 `off_topic`、`wrong_population`、`wrong_object`、`wrong_method`、`wrong_study_design`、
`wrong_outcome`、`out_of_time_range`、`wrong_language`、`not_peer_reviewed`、`not_primary_study`、
`duplicate_version`、`no_abstract_unverifiable`、`other`；纳入类 `direct_evidence`、`key_paper`、
`method_reference`、`background`、`no_keyword_title_match`；待定类 `abstract_missing`、
`metadata_incomplete`、`conflicting_annotations`、`ambiguous_scope`、`borderline_population`、
`borderline_method`、`synthetic_fixture`、`duplicate_suspected`。

**边界约定**：同一研究多篇报道 → 都保留在筛选表，不同于版本合并（报告里注 `duplicate_suspected`）；
仅有题录无摘要且标题明显越界（如动物/不同疾病）→ 可 `exclude` + `no_abstract_unverifiable` 并写理由；
否则 `maybe`。预印本与正式版同时出现 → 同组，canonical 正式版，预印本决策随内容（通常同 include，
`duplicate_version`）。

## 打分与排序（确定性，可复算）

```
score = 14*directness(0-3) + 10*object_match(0-2) + 8*method_fit(0-2)
      + 6*evidence_strength(0-2) + 5*recency_fit(0-1) + 5*confidence(0-1)   # 0–100
```

- `directness`：3=摘要直接回答研究问题（同对象/设计/结局）；2=高度相关但需外推；1=间接；0=无关。
- `object_match`：2=研究人群/对象完全匹配；1=部分/相邻；0=不匹配。
- `method_fit`：2=研究设计/方法正是问题所需；1=相邻设计；0=不匹配。
- `evidence_strength`：2=有明确结果/对照/统计；1=初步或间接证据；0=无结果/无证据。
- `recency_fit`：1=在输入时间范围内或近期；0=超范围/无法判断/不适用。
- `confidence`：0–1，对**判断本身**的把握（缺摘要/歧义/冲突应低）。

排序键：`decision(include<maybe<exclude)` → `score` 降序 → `tier(core<method<background<none)`
→ `confidence` 降序 → `year` 降序 → 输入 `source_rank` 升序 → `record_id` 升序。
**合并后一个 group 只占一个排位**（canonical 为正式发表版）；`k` 取输入给的 k/top_k，否则默认
`min(10, n_include)`；`top_k` 只含 include group。exclude/maybe 仍列在 `screening.json` 与排序尾部。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`（研究问题、查询、候选记录、可选标准、`output_contract`）、`/input/task.md`、`/input` 下材料 |
| 工作目录 | `/app/work`（中间结构、`judgments.jsonl`、校验报告） |
| 输出目录 | `/app/output`（最终交付） |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先产出可交付结果再改进 |
| 资源限制 | 文本文件 ≤50 个、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本只用 Python 3 标准库 |
| 输出 | 见上；`result.json` 必须含 `case_id` + `output_contract` 每个字段（值为输出目录内相对路径） |
| 状态 | `ok`（全覆盖且有 include）｜`partial`（全覆盖但无 include 或部分材料不可读）｜失败时用 `run_notes.json` 说明 |

脚本只依赖 Python 3 标准库；PDF 文本优先 `pdftotext`，其次 PyMuPDF/pdfplumber/pypdf；缺失时
该文件文本为空并记入 inventory（不编造内容；可用运行时 PDF 工具先转文本再重跑 `extract_sources.py`）。

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察（1–2 步）

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"        # 可选：打印 python/输入/工具可用性
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

读 `work/schema_report.md`、`work/input_model.json`、`work/criteria.json`、`work/queries.json`、
`work/contract.json`：确认 case_id、研究问题、记录总数、输入给的纳排标准/标注词表、实际查询、
`k`、每个 `output_contract` 字段与目标文件名。**若 task.md 另有要求（如特定输出字段/文件名/
标签词表），以 task.md + case.json 为准，并在 judgments 的 `label` 与报告的映射里体现。**

### Step 1 — 抽取来源文本与定位

```bash
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
```

得到 `work/source_text.json`（`文件#bNNNN` 块）与 `work/source_inventory.md`；确认哪些记录有
全文/摘要来源，哪些没有。若 PDF 未被提取且系统有运行时 PDF 工具，可用它转成 txt 放进 `/app/work/extracted/`
再用 `--input` 重跑（或直接用读取工具看原文并把逐字引文写进 judgments——只要引文能在记录文本
或已链接来源块中找到即可）。

### Step 2 — 生成逐条工作清单

```bash
python3 "$SKILL/scripts/make_worklist.py" --work "$W"
```

读 `work/worklist.md`。每个记录卡片给出：record_id、container、元数据、输入给的 opinions/
fixture 标记、其他供给字段、摘要、链接来源块摘录。`work/judgments.template.jsonl` 是空模板
（每条记录一行，不含答案）。

### Step 3 — 逐条判断，填写 `work/judgments.jsonl`

对**每一条**记录（从 1 到 N，不要跳）读卡片后填写一行 JSON。可用任何文本工具编辑；建议分小批
（20–30 条）写入并复核。字段：

```json
{
  "record_id": "pub-1",
  "decision": "include",
  "tier": "core",
  "label": "",
  "directness": 3, "object_match": 2, "method_fit": 2,
  "evidence_strength": 2, "recency_fit": 1, "confidence": 0.9,
  "reason": "一句话：依据研究问题中的对象/设计/结局，说明为什么纳入/排除/待定",
  "evidence_quotes": ["从摘要/原文逐字复制的证据句（不要改写、不要截断到语义相反）"],
  "criteria_hits": ["population: ...", "design: ..."],
  "reason_codes": ["direct_evidence", "key_paper"],
  "version_of": "", "duplicate_of": "",
  "needs_human_review": false, "override_reason": "",
  "missing_metadata": [], "notes": ""
}
```

填写要点：
- `decision` ∈ include/maybe/exclude；include 时 `tier` ∈ core/method/background；maybe/exclude 时
  `tier`="none"。
- include/maybe 六个分项都必须给数（范围见上）；exclude 可给 0 或按实际给（缺省按 0 计）。
- `reason` 必须具体（≥8 字），写依据而不是“相关/不相关”。`label` 若输入有词表则必须取词表值。
- `evidence_quotes`：include 至少 1 条；maybe/exclude 尽量给（校验允许 exclude 为空）；每条必须
  逐字出现于记录文本或链接来源块。引用数字/结论时保留原文数值和方向。
- 重复/预印本：在两条上分别判断内容，用 `version_of` / `duplicate_of` 指向另一条 record_id
  （指向未知 id 会报错）；即使不填，脚本也会按 DOI/标题规则自动合并。
- 收到带 conflicting opinions/fixture 的记录：不要把它当标准答案；按规则 `maybe` +
  `needs_human_review=true`（或给 `override_reason`+证据后覆盖）。
- `missing_metadata` 列出缺失字段（abstract/year/authors/venue/doi），`notes` 写需要补看什么。

### Step 4 — 校验 + 确定性打分、合并、排序（硬门禁）

```bash
python3 "$SKILL/scripts/screen_rank.py" --work "$W"
echo "exit=$?"
```

- 失败时读 `work/validation_report.json` 的 `errors`，逐条修 `judgments.jsonl` 再跑（常见：漏了
  记录、引文不逐字、include 缺 tier/分项、冲突记录被 include 且无 override_reason、reason 仍为
  DRAFT 占位、reason_code 不在词表）。
- 通过后生成 `work/screening.json`、`ranking.json`、`merge_report.json`、`conflicts.json`、
  `omissions.json`、`evidence_log.json`。
- 快速抽查：include 是否含真正对题的文献（看 `ranked_ids` / `top_k`）；exclude 是否误排了摘要
  对题的文献；maybe 是否只是懒得看（缺摘要才 maybe）。如判断需要修正，改 judgments 并重跑
  （幂等、确定性）。

### Step 5 — 组装最终输出（含 output_contract 映射）

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

再次执行门禁并写入 `$O` 全部规范产物与 `result.json`（含 `case_id` + 每个 `output_contract`
字段指向的真实文件），未知 contract 字段也会生成非空的指针文件并在
`result.output_contract_fields` 列出映射。`run_notes.json` 写入 `work/`。

### Step 6 — 交付前自检

```bash
python3 -c "import json;r=json.load(open('/app/output/result.json'));print(r['case_id'],r['status'],r['counts']);print({k:v for k,v in r.items() if k not in ('outputs','sources','run','output_contract_fields') and isinstance(v,str)})"
ls -l "$O"
python3 - <<'PY'
import json,os
r=json.load(open('/app/output/result.json'))
never = ['case_id']
for k in ['case_id']:
    assert r.get(k), k
# 每个 output_contract 字段都指向存在的文件
import sys
sys.path.insert(0,'/skills/weekly-skill/scripts')
import litlib as L
contract=L.read_json('/app/work/contract.json')['items']
for c in contract:
    f=c['field']
    assert f in r, ('missing contract field', f)
    p=os.path.join('/app/output', r[f])
    assert os.path.exists(p) and os.path.getsize(p)>0, ('empty', f, p)
print('CONTRACT CHECK PASS', len(contract))
PY
```

检查 `report.md`/`audit_report.md` 是否包含：k 与排序键、top-k 表、逐条依据、合并与冲突、缺失与
遗漏、有限快照声明。**不要**把平台分数或未做的对照写成已完成。

## 异常处理

| 情况 | 处置 |
|---|---|
| 候选集为空 / 无记录数组 | 不报假结果：`screening.json` 写 `counts.total_records=0`、`records=[]`、`status=partial`、报告说明“输入无候选记录”，`result.json` 仍写全 contract 字段与 `uncertainty` |
| 缺摘要 / 缺年份 / 缺作者 | 记录缺失字段，按可判断程度决策；信息不足 → `maybe` + `abstract_missing`/`metadata_incomplete`，不猜 |
| 记录文本只有标题 | 可用标题判定明显越界（错误对象/疾病/文献类型）；否则 `maybe` |
| 标注标准互相冲突/多套标准 | 以 task.md + case.json 的最高优先级标准为准，并在报告写明采用的版本与冲突点；涉及具体记录冲突时升级人工 |
| 输入标注意见不一致 | 见规则 7：`maybe`+`needs_human_review` 或 `override_reason` |
| 大量同分 | 固定排序键链已给出；不要随机打乱；报告记录 k 与平局处理 |
| PDF 无法解析 / 权限不足 / 接口异常 | 不编造原文；记录 `sources` 中未能解析的文件与原因；只用已可读文本判断并把相关记录标 `maybe`/说明 |
| 输入有合成 fixture | 照常筛选并保留 `flags`；fixture 中的重复/冲突只当作规则测试，不当答案 |
| 输出契约有未知字段 | 自动生成指针 json（列出全部规范输出）；不要删除该字段 |
| 记录极多（>200） | 先按 container 分批阅读/判断，仍须全量覆盖；优先保证 include 的引文与排除理由，再逐步完善 |

## 质量自检清单（交付前逐项确认）

- [ ] `screening.json` 的记录数 == 输入记录数，每个 record_id 只出现一次。
- [ ] 每个 include 至少一条逐字引文；`evidence_log` 有 locator（`文件#bNNNN` 或 title/abstract）。
- [ ] 排序由公式+固定平局键得出；`top_k` 含且只含 include 组；关键对题文献在前 k。
- [ ] 预印本/正式版/重复导出合并为一组；canonical 为正式发表版；未合并的可疑项在 ambiguities。
- [ ] 输入冲突意见的记录进入 `conflicts.json` 的 human_review 队列；未被静默 include/exclude。
- [ ] `omissions.json` 写明缺失元数据、maybe、排除理由计数、关键词陷阱、未检索范围。
- [ ] `result.json` 有 `case_id` + 全部 contract 字段，指向文件存在且非空；`status` 诚实。
- [ ] 报告没有声称在线检索/全局召回/人工双筛/平台分数。
- [ ] 输出全部为文本（.json/.csv/.md/.txt），无二进制、无符号链接。

## 参考文件

- `reference/screening_schema.md` — 各输出 JSON 字段与枚举、judgment 字段定义。
- `reference/decision_rules.md` — 标签边界、版本合并、冲突升级、平局与 k 的细则。
- `reference/scoring.md` — 分项定义、公式、示例算例与排序键。
- `reference/quality_checklist.md` — 交付前检查与常见失败。
- `templates/judgment.template.json` / `templates/ranking.template.json` — 空白模板。
- `examples/synthetic_case/` 与 `examples/example_output/` — **合成示例**（明确标注，非正式案例答案），
  展示输入形状与完整输出。

## 限制

- 这是候选集内的筛选/排序 Skill；不连接数据库、不做在线检索，也不保证全局召回。没出现在候选集
  的文献不在判断范围（报告里如实写明“未检索”）。
- 判断基于输入摘要/可读来源文本；摘要缺失或截断时只能给出 `maybe` 与人工复核，不替代全文精读。
- 本 Skill 不输出平台评分或对照实验结果；使用增益由平台固定案例与白盒对照产生。
