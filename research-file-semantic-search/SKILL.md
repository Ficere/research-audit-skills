---
name: research-file-semantic-search
description: 对已入库的科研文件库做跨文件语义检索、章节/页码定位、硬过滤执行与证据回链：先盘点文件与权限、抽取带块锚点的全文与元数据、识别重复副本/改名别名/版本链；再按概念（含同义词、缩写、中英写法）检索，把命中落到章节/页码/段落并给出逐字原文、sha256 与可复核定位；年份/项目/批次/类型/版本/权限等条件作为硬约束执行，条件无法满足时如实报告并区分「文件缺失、无权限、无文本层、检索无命中」。适用于「这个体系在哪个项目做过」「当时的缓冲液配方写在哪一版」「找出 2023 年项目 X 的 PDF 里的那一段」等文件库检索/版本核对请求；输出 search_report.md、answers.json、library_index.json、evidence.json、issues.json、operations_log.json 与符合 output_contract 的 result.json。
---

# 科研文件语义检索：找到那一段，并让人能复核到同一段

给一个**已经在本地的科研文件库**（项目文档、实验记录、仪器导出、投稿版本、扫描件、改名副本……），把每个问题回答成「**哪份文件、哪个版本、哪一页/哪一节、哪一段原文**」，并且让另一个人只凭交付物就能逐字复核、重跑出同样的定位。**命中率、定位准确性、回链可靠性**是目标；索引多大、支持多少格式不是。

## 何时使用

- 「这个体系在哪个项目里做过」「缓冲液配方写在哪一版」「哪张图对应哪组数据」「找出 2023 年 batch B2 的 PDF 里的方法段落」「旧版里这个参数是多少」「项目 PRJ-C 2024 有没有相关文档」。
- 输入：`/input/case.json`（`case_id`、`questions`、`output_contract`、别名/版本说明/文档元数据等）与 `/input/task.md`，以及 `/input` 下实际文件（PDF/DOCX/XLSX/PPTX/TXT/MD/CSV/JSON/HTML/XML…，含改名副本、旧版本、扫描件、无权限或损坏文件）。
- **不适用**：开放网络文献检索、论文精读/综述写作、存储系统权限建设、修改/删除原始文件（本 Skill 只读输入，产出只写 `/app/work`、`/app/output`）。

## 不可违反的规则

1. **先盘点再回答**：必须列出全部文件（sha256、大小、权限位、格式、状态）；不得跳过无权限/损坏/扫描件——如实标 `inaccessible`/`needs_ocr`/`unsupported` 并写原因。
2. **只认实际文件内容**：引文、页码/章节、元数据必须来自实际抽取；不按文件名/标签猜内容，不编造文件、页码、引文或数字。读不到就写「未读到」并列入 `issues.json`/`limitations`。
3. **块级定位**：每条证据锚定到 `block_id`（文档 + 段落/行），附 `section`、`page`（PDF 物理页）与 `printed_page`（可识别时）、`quote_start/quote_end`、`quote`（逐字）。章节标题只作定位，不作证据正文。
4. **语义检索靠概念扩展**：把每个问题拆成 concepts（概念/实体/参数）+ 同义词/缩写/中英变体/上位词，写进 `query_plan.json`；用实际读到的文件词汇（材料名、方法名、缩写）扩展。不得只搜文件名。
5. **过滤是硬约束**：项目、年份、批次、文件类型、版本、权限、标签等都是硬约束；**缺字段 = 不满足**（`field_missing`），不得默认通过、不得静默放宽。放宽仅在 `relaxation_preview` 里明确标 `used_as_answer=false` 供诊断，**绝不算答案**。
6. **副本/旧版本不作独立证据**：sha256 相同=副本；同一作品（同 DOI/同标题+作者/显式别名/版本说明/内容高度相似）的旧版本与副本可检索，但标 `independent=false`、共享 `evidence_group=work_id`，只有每个作品的最新可读版本（canonical）计为独立证据；同一段文字出现在多个版本时合并到 `also_in`。
7. **区分未命中的原因**：`not_found` 必须给出 `reason` 与 `filter_blockers`（哪个过滤键排除了多少文件）；通过过滤但没有可检索文本 → `needs_review` 并列出 `unsearchable_after_filter`；约束无法满足时**不改问题、不放宽条件**。
8. **答案有据**：综合答案写在 `answer_plan.json`；每条 claim 必须引用本条问题下真实存在的 `hit_ids`，claim 里的数字必须能在被引原文或问题/过滤条件中找到；跨语言总结要保留原语言的证据片段。
9. **门禁**：`verify_outputs.py` 必须 `VERIFY: PASS`；`compose_outputs.py` 必须 `RESULT: PASS` 才能交付。校验失败先修数据/答案，不要改校验器或伪造通过。
10. **诚实状态**：`status` 只取 `ok/partial/failed`，由脚本按实际情况填写；`partial` 时在 `issues.json`、报告与 `result.json.limitations` 写明缺口。
11. **不预置答案**：3 个隐藏案例各自从真实输入运行；`/app/output` 只放本次运行生成的结果。
12. **最小请求**：30 秒内能跑完的脚本一次批量执行；读文件用一次 read 而不是反复 tail；64 次模型请求 / 900 秒内先产出可交付结果，再迭代。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 挂载 | `/skills/weekly-skill`（本目录） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input` 下文件库（可能含子目录/权限限制/扫描件） |
| 工作目录 | `/app/work`（所有中间产物；可复跑） |
| 输出目录 | `/app/output`（最终交付；`result.json` 含 `case_id` + `output_contract` 全部字段） |
| 运行时工具 | 以 `environment/resources.yaml` 为准：`pdf-text-tool`、`pdf-render-tool`、`ocr-tool`、`office-renderer`、`scientific-python` 等。脚本优先用本地库（PyMuPDF/pypdf/python-docx/openpyxl），没有时用内置 stdlib 抽取（`pdflite.py`、zip+XML）；PDF 仍是扫描件/加密/抽取失败时，用运行时 `pdf-text-tool`/`ocr-tool` 得到文本后存 sidecar（见 Step 7），**不要**把工具缺失当成文件无内容 |
| 依赖 | 仅 Python 3.8+ 标准库；无第三方硬依赖、无网络、无符号链接 |
| 资源限制 | 提交包 ≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB；只收白名单文本扩展名（.md/.json/.py/.txt/.csv/.jsonl/.yaml/.yml/.html/.svg） |
| 输出（默认） | `answers.json`、`search_report.md`、`library_index.json`、`evidence.json`、`issues.json`、`operations_log.json`、`run_notes.json`、`result.json`；并按 `output_contract` 额外映射文件名 |
| 状态 | `ok`（文件已索引、问题都有可复核结果）/`partial`（有缺口、未命中、不可读文件或冲突）/`failed`（无可读文件或无结果） |

## 工作流（按顺序执行；命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
```

记下：`CASE_ID`、`OUTPUT_CONTRACT`（字段→文件名→kind）、`QUESTIONS`、`ALIASES`、`VERSION_NOTES`、`DOCS_META`、`PDF_ROUTE`、`resources.yaml` 位置。**完整读 `/input/task.md`**（问题、过滤条件、交付要求常写在这里）。若 `QUESTIONS` 为空或问题在 task.md 里，下一步把问题补进 `query_plan.json`。

### Step 1 — 盘点 + 抽取（块锚定）

```bash
python3 "$SKILL/scripts/extract_library.py" --input "$I" --work "$W"
```

输出 `$W/library/documents.json`（每文件：sha256、权限、格式、状态、元数据及来源、块数、页数、错误）与 `$W/library/blocks.jsonl`（每行一个块：`block_id/doc_id/page/printed_page/section/kind/text`）。关注 `SUMMARY` 与每个文件的 `!` 错误。

- 支持：PDF（PyMuPDF/pypdf → `pdflite` 回退：ToUnicode CMap、Page tree、文本操作符）、DOCX/XLSX/PPTX（zip+XML，含 docx 标题/表格/批注、xlsx 共享字符串/多表、pptx 幻灯片）、TXT/MD/RST（frontmatter、标题、表格、列表）、CSV/TSV、JSON/JSONL、HTML、XML、YAML。
- `case.json` 中 `documents/files/metadata` 的逐文件元数据（project/year/batch/version/doc_type/permission/tags/authors/title）自动合并并记录 `metadata_provenance`；文件名推断只填缺失项，标 `filename_inferred`。
- 状态：`indexed` / `needs_ocr` / `inaccessible` / `empty_text` / `unsupported` / `parse_failed`。

### Step 2 — 去重、别名与版本链

```bash
python3 "$SKILL/scripts/organize_versions.py" --work "$W"
```

输出 `$W/library/versions.json`：`works[]`（canonical、成员 role/version/independent/supersedes/superseded_by、冲突、版本说明）、`duplicates`、`aliases`、`note_directives`、`unresolved_notes`。检查输出：canonical 是否选对、旧版本/副本是否 `independent=false`、别名是否 resolved、元数据冲突是否记录。

- 解析：sha256 重复；显式 `aliases`/`renames`；`version_notes`/`administrative_notes` 与 note 类文本文件中的「A supersedes B / A is a copy of B / 旧版 / 别名」；文件名版本标记 `vN`/`revN`/`第N版`/`final`/`draft`/`accepted`/`published`；标题+第一作者/DOI 分组；内容 token Jaccard（≥0.85 合并；0.6–0.85 记为近重复）。
- 若分组或元数据错了：写 `$W/metadata_overrides.json`（`{ "library/xx.pdf": {"project":"PRJ-A","year":2023,"version":"2","source":"case.json#documents[3]"} }`），再跑 `extract_library.py --only <path>`（只重抽该文件，保留其他）并重跑 organize/后续步骤。每一步都要有来源，不得凭感觉改年份/版本。

### Step 3 — 读问题、写查询计划（语义扩展）

读 `/input/case.json` 的问题与 `$W/library/documents.json` 的标题/元数据，必要时读 1–2 个候选文件原文（`read`），然后写 `$W/query_plan.json`：

```json
{
  "questions": [{
    "id": "Q1",
    "question": "……（可省略，默认沿用 case.json）",
    "concepts": [
      {"name": "缓冲液配方", "variants": ["buffer recipe", "缓冲液配方", "Tris", "NaCl", "配方", "composition"]},
      {"name": "pH 调节", "variants": ["pH", "HCl", "adjust pH", "调pH"]}
    ],
    "filters": {"project": "PRJ-A", "year": 2023, "file_type": "pdf", "version": "latest", "permission": "readable"},
    "required_aspects": ["buffer components", "pH value"],
    "must_include_all": ["Tris"],
    "candidate_blocks": ["D003:b0003", "D003:b0005"]
  }]
}
```

- **concepts**：每问题 2–6 个概念；每个概念给 2–8 个变体（同义词、缩写、全称、中/英/常见拼写、单位/参数名）；**用你在文件里实际看到的词**（如材料名、方法名、缩写）；不要只写问题原词。
- **filters**：沿用/补充 case.json 的硬约束；`filters` 键同下（`project/year/batch/doc_type/file_type/version/permission/tags/authors/path/language/status/doc_id`）。`version` 支持 `latest`（canonical）/`old`（旧版本或副本）/具体版本号；`permission` 支持 `readable`/`restricted`/具体值；多个条件 AND；列表值对 `tags` 是「全包含」，其他键是「任一」；支持 `*` 通配。
- **candidate_blocks / candidate_docs**：仅当你在抽取结果里读到过该块/文档（语义相关但字面不重合）时填；脚本会加权重但仍要求引文逐字存在。
- `must_include_all`（全部出现）/`must_include_any`（任一出现）为查询级硬过滤；`required_aspects` 用于覆盖率报告。
- 问题缺 `id` 时自动按 `P1/P2` 生成；同文本不同 id 会合并到 case 问题。

### Step 4 — 检索

```bash
python3 "$SKILL/scripts/search.py" --work "$W" --top-k 8
```

输出 `$W/search_results.json`。每个问题含：`status`（`answered/partial/not_found/needs_review`）、`reason`、`filters`、`filter_audit`（每个被排除文档的失败键/原因/original value）、`query`、`hits[]`、`coverage`、`independent_evidence`、`unsearchable_after_filter`，必要时 `filter_blockers` 与 `relaxation_preview`。

- 命中是 block 级：`hit_id`（`Q1-H1`）、`doc_id/path/sha256/version/role/canonical_doc_id/independent/evidence_group`、`page/printed_page/section/block_id`、`quote`（逐字片段）、`quote_start/quote_end`、`first_sentence`、`context_before/after`、`score_breakdown`、`concept_matches`、`also_in`。
- 分数 = BM25（词/中文二元组）+ 概念覆盖 + 章节/标题/短语加成 + candidate 加成；标题块仅作章节定位，不作为证据；同作品重复文本按 canonical 优先合并，`also_in` 列出其他副本/版本。
- 若没有命中：先看 `filter_blockers`（放宽不是答案）、`unsearchable_after_filter`（去 OCR/换抽取路线）、或补 concepts/候选块后重跑；仍无则如实写 `not_found`/`needs_review`。

### Step 5 — 读命中原文，写答案计划

用 `read` 看 `$W/search_results.json` 的命中原句与上下文（必要时回 `blocks.jsonl` 看完整块），确认定位与原文。写 `$W/answer_plan.json`：

```json
{
  "answers": [{
    "id": "Q1",
    "status": "answered",
    "answer": "……（中文或英文的简明结论；只写命中能支持的内容）",
    "claims": [
      {"text": "Tris base 10 mM and NaCl 150 mM were dissolved in deionized water.", "hit_ids": ["Q1-H2"]},
      {"text": "pH was adjusted to 7.5 with HCl and stored at 4 C.", "hit_ids": ["Q1-H1"]}
    ],
    "notes": "可选：限制、跨版本备注"
  }, {
    "id": "Q3", "status": "not_found",
    "answer": "资料库中没有 PRJ-C 2024 年的文件：项目与年份过滤排除了全部文件（见 filter_audit）。", "claims": []
  }]
}
```

- 每个 claim 一条可核验陈述 + 0–3 个 `hit_ids`；`hit_ids` 必须是该问题 `hits` 里的 id。**数字/单位/年份必须出现在被引 quote 里**（或问题/过滤条件本身）。遗漏的要点写进 `missing_aspects`/`notes`，不要把未命中的内容写成已证实。
- 允许 `status` 取 `answered/partial/not_found/needs_review`；没有命中时不得写 `answered`。
- 不为 `not_found` 编造答案；写清是「过滤排除」「无可检索文本（OCR/权限）」还是「检索无命中」，并保留 `relaxation_preview` 给用户自行决定是否放宽。
- 若确实没写 `answer_plan.json`，`compose` 会输出证据摘录（`auto_generated=true`）并在 `limitations` 说明——可用但综合度低。

### Step 6 — 证据门禁

```bash
python3 "$SKILL/scripts/verify_outputs.py" --work "$W"
```

必须 `VERIFY: PASS`。常见 ERROR 与修法：

- `E3_quote_not_verbatim` / `E3_quote_offsets`：引文必须逐字来自块原文（把 `quote` 换成块内原文，必要时重跑 search）。
- `E4_filter_violation`：命中文档不满足硬过滤 → 修 `query_plan` 的 filters 或不要引用该命中；`E4_relaxation_in_answers`：把放宽候选当答案了 → 删除。
- `E5_independent_not_canonical` / `E5_independence_mismatch`：把副本/旧版本标成独立了 → 以 `versions.json` 的 membership 为准（如果分组错，改 overrides 后重跑 organize/search）。
- `E6_claim_bad_hit`：claim 引用了不存在的 `hit_id` → 换成该问题 hits 内的 id。
- `E6_claim_unsupported_number`：claim 里的数字在被引原文/问题/过滤里找不到 → 改 claim 或换引用命中。
- `E1_missing_question`：case 问题没有结果 → 补进 `query_plan.json` 重跑 search。
- `E6_status_without_hits` / `E6_hits_with_notfound`：状态与命中不一致 → 按实际结果改。

### Step 7 — 异常与恢复

| 情况 | 处置 |
|---|---|
| PDF 无文本层/扫描件（`needs_ocr`） | 用运行时 `pdf-render-tool`/`ocr-tool`（或 `pdftotext`/tesseract）得到按页文本，存 `$W/sidecars/<sha256>.json`：`{"pages":[{"page":1,"text":"..."}],"metadata":{...}}`；`python3 scripts/extract_library.py --input /input --work /app/work --only <相对路径>`（只重抽该文件，保留其余），再 `organize_versions.py` → `search.py` → 更新 answer_plan。仍失败则在 `issues.json`/`limitations` 如实说明 |
| 加密/无权限/损坏（`inaccessible`） | 记录 `permission_denied`/`encrypted_no_text`/`parse_failed`；不得编造内容；相关问题的答案与 `limitations` 写明「未读到」；不要尝试绕过权限 |
| 不支持格式/旧 Office | 用运行时 `office-renderer`/`pdf-render-tool` 转换/渲染后把文本存 sidecar；仍无则 `unsupported` 如实报告 |
| 元数据缺失/错误 | 写 `metadata_overrides.json`（带 source/理由）→ `extract_library.py --only` → `organize_versions.py` → search；不要直接手改 documents.json |
| 别名/版本说明没有被解析 | 在 `metadata_overrides.json` 或 `case.json` 基础上写清 `aliases`/`version_notes` 到 `$W/case_notes.json`（可手工补 `aliases` 映射），重跑 organize；无法解析的写进 `issues.json` |
| 过滤过严导致零结果 | 保留 `not_found` 与 `filter_blockers`；可在报告里给出 `relaxation_preview` 供用户决策，但**不作为答案**；不要自动删过滤条件 |
| 抽取/检索脚本异常 | 读报错信息，先用 `--only` 重抽相关文件；仍失败则在 `recovery_log.json`（可选：`[{"action":"...","target":"...","status":"failed","detail":"..."}]`）记录并 `compose` 会并入 operations；`status=partial/failed` 如实写 |
| 超时/请求预算紧 | 先跑 Step 1–2（已产出 `library_index.json` 基础）→ 用默认 concepts 跑 search → compose；之后迭代 query_plan/answer_plan 再 compose 覆盖 |

`sidecar` 也支持 `.txt`（`\f` 分页或 `[page N]` 标记）；`{"blocks":[{"page":1,"kind":"paragraph","section":"...","text":"..."}]}` 形状同样接受。

### Step 8 — 组装交付

```bash
python3 "$SKILL/scripts/verify_outputs.py" --work "$W"
python3 "$SKILL/scripts/compose_outputs.py" --input "$I" --work "$W" --output "$O"
```

必须 `RESULT: PASS`。输出（默认 + 契约映射）：

| 文件 | 内容 |
|---|---|
| `answers.json` | 每问题：状态/原因/答案/claims/过滤审计/覆盖率/独立证据/全部 hits（原文+定位+哈希）/`relaxation_preview` |
| `search_report.md` | 完整报告：范围与方法、清单与抽取状态、版本/副本/别名、逐问题答案+证据表+回链、issues/limitations、operations、复核方法 |
| `library_index.json` | 文件清单（sha256/权限/状态/元数据及来源/块数/页数/路线/错误）+ works/版本链 + duplicates + aliases + 版本说明指令 |
| `evidence.json` | 扁平证据列表（`question_id` + hit 字段），可直接按 `block_id`/`quote` 回原文 |
| `issues.json` | 逐条问题/缺口：不可读/需 OCR/不支持、元数据冲突、未解析版本说明、问题 partial/needs_review/not_found、校验错误（含严重度/处置） |
| `operations_log.json` | 真实操作台账（盘点/抽取/sidecar/别名/版本/检索/组装的时间、动作、对象、状态、细节），身份可复核 |
| `run_notes.json` | 技能/版本/Python/输入/`answer_plan` 是否提供/校验结果/限制/恢复标记 |
| `result.json` | `case_id` + 约定字段（文件名映射）+ `status/summary/outputs/answer_status/library/evidence/issues/limitations/sources/run` |

`result.json` 的约定字段都会以「字段名 → 相对文件名」出现且同名字段文件已写入 `/app/output`（脚本自动映射 `answers/report/library_index/evidence/issues/operations/result` 等）；`outputs` 同时给出映射表。`status`：`failed`（无可读文件/无结果）、`partial`（有不可读/需 OCR/未解决冲突/partial 或 needs_review 答案/校验失败）、`ok`（全部可索引且问题 answered/not_found 有据）。

## 查询计划与过滤语义（速查）

| 过滤键 | 取值 | 说明 |
|---|---|---|
| `project`/`year`/`batch`/`doc_type`/`file_type`/`tags`/`authors`/`language`/`status`/`doc_id`/`path` | 值或列表 | 文档元数据/扩展名；缺字段 → `field_missing`；`file_type` 可用 `pdf`/`docx`/`md`…；`tags` 列表=全包含；其他列表=任一 |
| `version` | `latest` / `old` / `2` / `v2` | `latest`=canonical；`old`=同作品的旧版本/副本（`independent=false`）；具体版本号匹配 |
| `permission` | `readable` / `restricted` / 具体值 | `readable` 排除无读权限或元数据受限文件；`restricted` 要求元数据 permission 受限；缺字段 → `field_missing` |
| 其他键 | 任意 | 若文档元数据有该键则按值比较，否则 `field_missing` |

`filter_audit` 记录 `total_docs/passed/excluded/excluded_by_reason` 与每个被排除文档的 `{filter, required, doc_value, reason}`（`field_missing`/`value_mismatch`/`permission_denied`）。`passed == 0` → `not_found: filters_excluded_all_documents` + `filter_blockers`。

## 本地自检

```bash
python3 scripts/selfcheck.py --work /tmp/selfcheck-139745c7
```

自造 13 文件合成库（MD/CSV/JSON/TXT/PDF/DOCX/XLSX/PPTX + 副本 + v1/v2 + 权限 000 + 无文本层扫描 PDF + 损坏/不支持路径），端到端跑 8 个脚本，并验证正例与 7 个负例（伪造引文、旧版本冒充独立、引用不存在 hit、claim 数字无支撑、缺问题结果、命中违反过滤、无命中却 answered）以及扫描件 sidecar 恢复；预期 `RESULT: PASS (36/36 checks)`。自检在 `/tmp` 下运行，不写提交包。

## 效率建议（64 请求 / 900 秒）

- Step 0–2 一次 batch 命令跑完；Step 3 一次 write 写 `query_plan.json`；Step 4 一次；Step 5 读一次 `search_results.json` 后一次 write `answer_plan.json`；Step 6–8 一次 batch。约 4–6 个模型请求即可出第一版。
- 预算紧时先保 `answers.json`+`library_index.json`+`result.json`（可 `compose` 生成证据摘录答案），再迭代 `answer_plan`。
- 不要逐文件手工打开/逐块复制；用脚本抽取，再读命中原句。

## 局限

- 语义召回依赖 `query_plan.json` 的概念/变体扩展；没有嵌入模型（离线、仅标准库），同义/跨语言召回度取决于变体质量与你在库里读到的词汇。
- 内置 PDF 抽取是回退实现：复杂布局/双栏/加密/扫描件可能失败或只有行级文本；此时用运行时 `pdf-text-tool`/`ocr-tool`/`pdf-render-tool` 走 sidecar（并如实记录路线与限制）。页码是 PDF 物理页；`printed_page` 仅在可识别时给出。
- 版本/别名依赖 case 说明、文件名/元数据与内容相似度；无说明且无版本标记时按标题/内容分组，可能把同名不同作品并在一起（会在 `conflicts`/`unresolved_notes` 留痕，可用 overrides 纠正）。
- 不在线检索、不修改输入、不评估文献质量或结论正确性；只对「已入库文件里到底写了什么、在哪一段」负责。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/probe_env.py` | 环境探测（Python/PDF/DOCX/XLSX/PPTX 路线、运行时工具、resources.yaml） |
| `scripts/read_case.py` | 解析 case.json：case_id、output_contract 映射、问题、语料清单、别名/版本说明/逐文件元数据；写 manifest/questions/case_notes |
| `scripts/skilllib.py` | 文本规范化、quote 定位映射、分词、哈希、IO、契约映射、操作日志 |
| `scripts/pdflite.py` | 无依赖 PDF 回退：对象/对象流/Flate、页树、ToUnicode、文本行与坐标、元数据、批注字典 |
| `scripts/extract_library.py` | 盘点+多格式抽取→块锚定文本；权限/加密/扫描识别；sidecar/OCR 合并；元数据来源与 overrides |
| `scripts/organize_versions.py` | sha256 副本、别名、版本链、作品分组与 canonical、冲突；内容相似度 |
| `scripts/search.py` | query_plan 概念扩展、硬过滤、BM25+概念覆盖、块级命中、证据回链、过滤审计、放宽预览 |
| `scripts/verify_outputs.py` | 证据/答案门禁（E1–E7） |
| `scripts/compose_outputs.py` | 生成全部交付物并按 output_contract 映射；`result.json`；RESULT 门禁 |
| `scripts/selfcheck.py` | 合成库端到端自检（正例+负例+OCR 恢复） |
| `reference/*.md` | 检索协议、证据/引用规范、元数据与版本规则、异常处置、输出契约、质量清单 |
| `templates/*.json` | query_plan / answer_plan / metadata_overrides / result 模板 |
| `examples/` | 合成输入与示例输出（**仅为示例**，非正式案例答案） |
