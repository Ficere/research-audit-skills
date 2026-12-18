---
name: academic-translation-bilingual
description: 把学术论文/摘要/稿件整篇译为指定语言（默认英→中或中→英），交付可编辑的目标语言稿件、句段级双语对照稿，以及数字、单位、引用、术语与模糊限制语/否定的可复核保留记录；从 /input 术语表或原文抽取并锁定术语（不随意意译），逐段校验数字/单位/引用、术语一致性、否定与限定强度、语言与完整性，未解决的标记必须修正或带理由+人工确认记录，并输出 preserved_facts.json、evidence_map.json、change_log.json、result.json。适用于「把这篇文章译成中文/英文 / 做中英对照 / 统一术语译法 / 核对译文里的数字、单位、引用有没有错 / 不改原意的学术翻译」等请求。
---

# 学术翻译与双语写作：术语稳定、事实保真、句段对齐

把给定稿件译成目标语言，并交付**可直接进入作者修改流程**的成果：可编辑译文、句段级双语
对照、数字/单位/引用/术语/模糊限制语/否定的保留记录、关键论断的来源映射、修改与人工确认记录。
**不增译、不省译、不改数字与单位、不弱化或强化否定与限定、不替换已锁定的术语译法**；无法确定
的地方标出来，交给人工确认，而不是悄悄“顺手”改掉。

## 何时使用

- 「把这篇摘要/论文译成中文（英文）」「做一份中英对照稿」「统一术语译法」「检查译文数字/单位/
  引用有没有错」「保持学术语气，不要翻成宣传腔」「作者—年份引用与 et al. 怎么处理」。
- 输入：`/input/case.json`（`case_id`、`output_contract`、可能的 `target_language`、`source`）、
  `/input/task.md`、稿件（PDF/DOCX/TXT/MD/XML/JSON，常见 `manuscript.*`、`paper.*`、
  `artifacts/…`），以及可能的 `/input/glossary.csv|json`、`terms.csv|json`、`terminology.*`。

**不适用**：改写论文结论或补写原文没有的数据；把参考文献改成另一种格式（除非任务要求）；
根据常识“修正”作者的数字/单位；无来源的长篇领域扩写。**不提交预制答案**——每个案例都从当次
`/input` 运行。

## 不可违反的规则

1. **整篇覆盖**：源稿按 `source_segments.json` 的 21…n 个段落（标题、章节标题、正文句段、参考
   文献、公式、表格）逐段翻译；不能只译摘要/标题。确实不译的段落必须写进 `bilingual.json` 的
   `omissions` 并给出 ≥8 字理由（如「预算表为图片，无可译文本」）；`overview.status` 只能是
   `partial`。
2. **原文不可改**：`bilingual.json` 的 `source_text`（若写）必须与 `source_segments.json` 逐字
   一致；不要“顺手修正”原文的数字/单位/引用。发现原文自相矛盾时保留并写进 `change_log`。
3. **数字实**：源文的每个数字都要在对应译段里出现（数值一致）；不得四舍五入、改范围、把
   `0.50` 写 `0.5` 之外再改值、把 `3 replicates` 写成 `若干`。中文译文**默认保留阿拉伯数字**
   （`92.5%`、`30 min`、`500 USD`）；如期刊/任务要求把数字写成中文词（如「三次重复」），
   必须用 `change_log.acknowledged_flags` 记录（`type: number_missing` 或 `number_added`）并给理由。
   译段不得新增源文没有的数字。
4. **单位实**：`mg/L`、`mg/g`、`%`、`°C`、`min`、`USD` 等单位符号/规范译法（如 `小时`、`分钟`、
   `摄氏度`、`美元`）必须在译文保留；不得把 `mg/L` 写成 `mg/mL` 或省略单位。规范表见
   `reference/translation_rules.md`。
5. **引用保留**：数字引用 `[1]`、`[1,2]`、`[1–3]` 与作者—年份 `(Smith et al., 2019)`
   必须保留（中文可写 `（Smith 等，2019）`，作者姓氏与年份不变）；不得删、不得改编号、不得
   新增。参考文献段落**原样保留**（`translation = source_text`）。
6. **术语稳**：先读 `/input` 的术语表（`glossary_input.json`，锁定）与 `term_candidates.json`，
   写 `$W/glossary.json`（**≥3 条**锁定术语，含输入术语表的全部条目且译法一致）。同一源术语在
   全篇用同一目标术语；标题、正文、图表题注、结论都不换词。确需例外（作者自定译法）只能在
   `bilingual.json` 的 `term_exceptions` 里逐段记录（`segment_id`、`source_term`、≥8 字 `reason`），
   并在 `change_log.term_decisions` 与 `human_confirmations` 写明。
7. **边界清**：否定（not/no/never/without…）与模糊限制语（may/might/could/suggest/indicate/
   likely/approximately… 及中文对应）的强度必须保留；不得把 `may` 译成 `将会`、把 `not
   effective` 译成 `无效/没有效果` 之外改变归属，也不得在源文没有 hedge/否定处新增。校验器对
   每段做启发式比对，产生的 `hedge_*`/`negation_*` 标记必须修译文，或带理由确认（见规则 9）。
8. **claims 与来源**：`$W/claims.json` 至少 1 条关键论断（数字结论、机制判断、否定/限定结论），
   每条带 `segment_id`、`source_quote`（该段逐字原文）、可选 `translation_quote`（该段译文逐字）。
   这是 `evidence_map.json` 的来源。
9. **未确认标记要么修要么确认**：`check_translation.py` 的标记分两类——
   - 结构性、**不可确认**（必须改）：`missing_translation`（缺译/空译）、`language_mismatch`
     （译文语言不对）、`source_mismatch`（改了原文）；
   - 可确认（`number_*`、`unit_*`、`citation_*`、`term_missing`、`hedge_*`、`negation_*`）：
     优先修译文；若确实是有意选择，在 `change_log.acknowledged_flags` 写
     `{type, segment_id, detail?, reason(≥8字)}`，并在 `change_log.human_confirmations` 列人工
     确认项（有确认标记时 `human_confirmations` 不能为空）。术语例外用 `term_exceptions`。
10. **修改记录完整**：`change_log.json` 必须有 5 个列表键：`modifications`（描述 + 原因）、
    `term_decisions`（术语 + 决定/原因）、`acknowledged_flags`、`human_confirmations`、
    `unresolved`（条目 + 原因）。有 `unresolved` 或 `omissions` 时 `overview.status` 不能是 `ok`。
11. **目标语言**：`bilingual.json.target_language` 用 `zh` 或 `en`；默认按 `source_extract.py`
    的 `target_language_hint`（从 task.md/case 推断）；若任务明确要求别的语向，按任务写并把
    依据写进 `overview.summary`。
12. **只交文本**：输出目录只写 `.md/.json/.csv/.txt` 等文本，不生成 PDF/DOCX/PNG；不联网、
    不写凭据。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（含 `SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、稿件（PDF/DOCX/TXT/MD/XML/JSON）、可选 `/input/glossary.*`/`terms.*` |
| 工作目录 | `/app/work` |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；仅 Python 3 标准库 |
| 输出 | `translation.md`（可编辑译文）、`bilingual.md`（句段对照）、`preserved_facts.json`、`evidence_map.json`、`change_log.json`、`report.md`、`run_notes.json`、`result.json`；按 `output_contract` 映射 |
| result.json | **必含 `case_id` + 每个 `output_contract` 字段**；另含 `status`、`status_reason`、`source_language`、`target_language`、`counts`、`flags`、`glossary`、`claims`、`human_confirmations`、`unresolved`、`limitations`、`sources`、`validation` |
| 状态 | `ok`｜`partial`｜`insufficient_evidence`｜`failed`（由 `assemble_outputs.py` 依事实填写） |

脚本只依赖 Python 3 标准库。PDF 优先 `pdftotext`/PyMuPDF/pdfplumber/pypdf，缺失时内置回退；
DOCX 用 zip+XML；XML/HTML 扁平化；TXT/MD 按空行分块并分句。

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察

```bash
python3 "$SKILL/scripts/probe_env.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

读 `/input/task.md`（目标语言、输出形态：纯译文/双语对照/修订标记；术语/格式要求）与
`/input/case.json`（`target_language`、`output_contract` 字段）。看是否提供术语表文件。

### Step 1 — 抽取源稿段落

```bash
python3 "$SKILL/scripts/source_extract.py" --input "$I" --work "$W"
```

输出并阅读：

- `$W/source_segments.json`：`language`（源语言）、`target_language_hint`、`segments[]`（`segment_id`
  `s001…`、`para_id`、`section`、`kind`：`title|heading|paragraph|reference|formula|table`、`text`、
  `source_ref`）；`counts`。
- `$W/source.txt`：可读全文，行首 `[sNNN]`。**逐段读完**——翻译的主要工作量在这里。

打印解读：`SEGMENTS: N | kinds={...}`；`SOURCE_LANGUAGE`/`TARGET_LANGUAGE_HINT`。若 `title`
未识别或标题块被当成 paragraph，可接受（按 segment 翻译即可，不必改 id）。`formula`/`table`
段原样保留或按任务要求处理（公式符号不翻译）。

### Step 2 — 术语准备

```bash
python3 "$SKILL/scripts/glossary_extract.py" --input "$I" --work "$W"
```

输出并阅读：

- `$W/glossary_input.json`：输入术语表（`source_term` → `target_term`，**锁定**；若给了就必须
  沿用其目标译法）。
- `$W/term_candidates.json`：候选术语（缩写、首字母大写短语、重复 n-gram、连字符词、化学式、
  中文重复 n-gram），带出现次数与段号——**检索辅助**，是否入表由你决定。

写 `$W/glossary.json`：

```json
{"terms": [
  {"source_term": "removal efficiency", "target_term": "去除率", "note": "percent metric"},
  {"source_term": "rhodamine B", "target_term": "罗丹明 B", "note": "dye name (input glossary)"}
]}
```

要点：**至少 3 条**；覆盖输入术语表全部条目（译法完全一致，含空格/大小写风格）；优先收
高频、跨段复现、图表题注/结论也会用到的术语；同一目标术语不要对应两个不同源术语（会警告
歧义）；术语一致，不要在同一篇里同时用「去除率/清除效率」「可重复使用性/复用性」。

### Step 3 — 写逐段译文 `bilingual.json`

按 `reference/schemas.md` 写 `$W/bilingual.json`：**每个源 segment 一条**（或把不译的写进
`omissions`）：

```json
{
  "case_id": "…",
  "source_language": "en",
  "target_language": "zh",
  "segments": [
    {"segment_id": "s001", "source_text": "Rapid removal of rhodamine B by TiO2 under visible light",
     "translation": "可见光下 TiO2 快速去除罗丹明 B"},
    {"segment_id": "s003", "translation": "我们报道 TiO2 在 25 °C 下于 30 min 内去除了 92.5% 的罗丹明 B。"}
  ],
  "omissions": [],
  "term_exceptions": []
}
```

翻译要点（对照校验项）：

- **数字**：照抄数值与精度（`92.5%`、`45.2 mg/g`、`0.50 mg/L`、`2019`、`[1,2]`）；范围不改；
  `million/billion`、`万/亿` 换算时数值必须等价（`1.5 million` ↔ `150 万`）。
- **单位**：保留符号（`mg/L`、`mg/g`、`%`、`°C`、`min`、`USD` 等）；中文单位词也可
  （`小时`/`分钟`/`摄氏度`/`美元` → 规范化为同一单位）。
- **引用**：`[1,2]` 原样保留（可 `[1, 2]` 不影响）；`(Smith et al., 2019)` → `（Smith 等，2019）`
  （作者姓氏/年份不变；`et al.`→`等`、`and`→`与`、括号可全角）；不要改编号。
- **术语**：使用 `glossary.json` 的目标术语（包括标题/章节标题/图表题注/结论）；确需例外写
  `term_exceptions`（≥8 字理由）。
- **hedge/否定**：`may/might/could/suggest/indicate/likely/approximately…` → `可能/或许/提示/
  表明/大约…`；`not/no/never/without/no study…` → `未/没有/尚无/并未/不…`；不能丢掉，也不能
  在源文没有时添加（例如不要给普通陈述加「大约」）。
- **语域**：学术书面语，避免口语化/宣传腔；不逐字硬译；不增译结论；不删限定条件。
- **参考文献**：`kind=reference` 的段落 `translation` 写原文（原样保留）；**公式/表格** 段保留
  原始公式/表格文本或按要求给中文表头，不改数字。

### Step 4 — 写 claims、change_log、overview

- `$W/claims.json`：≥1 条关键论断，`{id, claim, segment_id, source_quote, translation_quote?}`；
  `source_quote` 从 `source.txt` 对应段**逐字复制**；`translation_quote` 从该段译文逐字复制。
- `$W/change_log.json`：5 个列表键齐全：
  - `modifications`：`[{segment_id, description, reason}]`（如「把 no significant loss 译为
    '未观察到活性显著损失'，保留否定范围」）；可空。
  - `term_decisions`：`[{source_term, decision, reason}]`（如「TiO2 保留化学式不译」）。
  - `acknowledged_flags`：只用在校验标记确实是有意选择时（`{type, segment_id, detail?, reason}`）。
  - `human_confirmations`：需要作者/编辑确认的事项（有 acknowledged_flags 时必填）。
  - `unresolved`：未解决问题（`{item, reason}`）；非空时 `overview.status` 不能为 `ok`。
- `$W/overview.json`：`{status, summary, limitations}`；`status`：`ok` 只在全部段落已译、
  没有 `omissions`、没有未解决项时；否则 `partial`（或 `insufficient_evidence`）。

### Step 5 — 运行核验

```bash
python3 "$SKILL/scripts/check_translation.py" --work "$W"
```

读 `$W/translation_checks.json`：

- `counts`：`segments_source`/`translated`/`omitted`、`flags_total`/`flags_unacknowledged`/
  `flags_acknowledged`/`by_type`；
- `unacknowledged_flags` 逐条 `[segment_id] type: detail`；
- `term_usage`：每个术语出现段、缺失段、例外段；`glossary_conflicts`。

**先用 `RESULT: PASS` 为目标**（即没有未确认标记）。常见标记与处置：

| 标记 | 含义 | 处置 |
|---|---|---|
| `missing_translation` | 该段没译且未声明 omissions | 补译；不译则写 `omissions` + 理由（状态转 partial） |
| `language_mismatch` | 译文不是目标语言 | 重译该段；不可确认 |
| `source_mismatch` | 改了 `source_text` | 从 `source.txt` 恢复原文；不可确认 |
| `number_missing` / `number_added` | 数字遗漏/多出 | 修正译文数字（保留精度与格式）；确实要中文数字则确认并写理由+人工确认 |
| `unit_missing` / `unit_added` | 单位遗漏/多出/改错 | 保留原单位符号或规范中文单位（`小时`等） |
| `citation_missing` / `citation_added` | 引用丢失/新增 | 恢复原引用标记或作者—年份（`等`） |
| `term_missing` | 锁定术语的目标译法未出现 | 改成 `glossary.json` 的译法；作者自定译法写 `term_exceptions` + 理由 + 人工确认 |
| `hedge_missing` / `hedge_added` | 限定强度变弱/变强 | 补回 `可能/提示/大约…` 或删去多加的；有意的选择需确认 |
| `negation_missing` / `negation_added` | 否定丢失/新增 | 补回否定（`未/没有/尚无/并不`）或删去多加的 |
| `glossary conflicts with input glossary` | 与输入术语表冲突 | 用输入术语表的译法；不要自造变体 |

若某个标记确实不该改（例如 `term_missing` 是作者指定别译、`hedge_added` 是中文表达习惯）：
在 `change_log.acknowledged_flags` 写匹配条目（`type` + `segment_id` 或 `flag_id` + `detail`，`reason` ≥8 字），
并在 `human_confirmations` 写确认项；重跑 `check_translation.py` 确认转入 `acknowledged_flags`。

### Step 6 — 校验门禁与组装

```bash
python3 "$SKILL/scripts/validate_outputs.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

必须 `RESULT: PASS`。常见 ERROR：`flag F# [...] type`（未确认标记）、`glossary has only N term(s)`、
`glossary conflicts with input glossary`、`claims.json missing`、`source_quote not verbatim`、
`change_log.json missing key '…'`、`acknowledged flag needs a reason`、`flags were acknowledged but
change_log.human_confirmations is empty`、`overview.status "ok" but …`、`overview.json missing`。
修完重跑 `validate_outputs.py` → `assemble_outputs.py`。

输出检查：`translation.md`（可编辑译文，段前有 `<!-- sNNN -->` 注释便于回溯）、`bilingual.md`
（原文/译文逐段对照）、`preserved_facts.json`、`evidence_map.json`、`change_log.json`、
`report.md`、`run_notes.json`、`result.json`（`case_id` + 全部契约字段）；**输出目录只有文本**。

### Step 7 — 异常与降级

| 情况 | 处置 |
|---|---|
| task.md 没写目标语言 | 用 `target_language_hint`（源语言相反方向）；在 `overview.summary` 写明所选语向；语向不支持时说明 |
| 输入有术语表 | 必须逐条沿用（冲突会被校验拒绝）；术语表与原文用词不一致时以输入表为准，并在 `term_decisions` 记录 |
| 公式/表格无法翻译 | 原样保留（公式符号不改）；在 `change_log` 说明；表格数字照抄，不重算 |
| 原文数字/单位前后矛盾 | 保留原文两处并在 `change_log.modifications`（或 `unresolved`）说明；不替作者改数 |
| 文本超长 | 先保证每段都有译文（不能漏段），再打磨风格与术语；标题/结论/数字/否定优先核对 |
| 引用格式异常（如 `[1–3]` 展开、`et al.` 变体） | 保留标记本身；`[1–3]` 与 `[1,2,3]` 在数字检查中等价；作者—年份只允许 `et al.`→`等`、括号全角化 |
| PDF 解析失败/扫描件 | 用 harness PDF/OCR 工具读取后写入材料；仍不可读时在 `limitations` 写明，不编造译文 |
| 无法判断的语义/歧义 | 译文用最贴近原文的表述；在 `unresolved` 或 `human_confirmations` 列出 |
| 输入含图片/图表 | 文本中无法读取时在 `limitations` 说明；不编造图内数字 |

### 效率建议（64 请求 / 900 秒内）

- Step 0–2 各一条命令；读 `source.txt` 与术语表是主要阅读成本。
- 先写 `glossary.json` 再逐段翻译（保证术语一次到位，减少返工）。
- `bilingual.json` 一次写全（或分 2 次 write：前半/后半）；`claims/change_log/overview` 各一次。
- 跑 `check_translation.py` 后集中按 `unacknowledged_flags` 修译文（通常数字/否定/术语几处），
  再跑 validate → assemble。
- 时间不够时优先保住：整篇译文（无缺失段）→ 术语表 → claims → change_log/overview 三件套；
  未打磨的风格与待确认项如实写入 limitations/unresolved。

## 本地自检

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /app/work
```

用合成英文稿件（21 段：标题 + 6 个章节标题 + 11 个句段 + 3 条参考文献；含 92.5%、45.2 mg/g、
25 °C、30 min、500 USD、[1,2]/[3]/(Smith et al., 2019)、hedge/否定、输入术语表 3 条）与中文
译文跑通 `source_extract → glossary_extract → check_translation → validate → assemble`，再跑
19 个负例（数字改动、否定丢失、多余 hedge、术语变体未记录、引用丢失、语言错、缺译、改原文、
伪造 claim 引文、术语表冲突/过少、change_log 缺键、未解决项+ok、确认无人工确认/理由过短、
缺 claims/overview）+ 2 个正例（带理由的术语例外、带理由+人工确认的已确认标记）。
预期 `RESULT: PASS (53/53 checks)`。合成案例**不是**隐藏/正式案例。

## 文件分工

| 路径 | 作用 |
|---|---|
| `scripts/skillkit.py` | 标准库工具：JSON/文本、PDF/DOCX/XML 抽取、输入发现、契约映射 |
| `scripts/probe_env.py` | 环境探测 |
| `scripts/discover_input.py` | 输入发现（`case_id`、`output_contract`、清单） |
| `scripts/source_extract.py` | 源稿 → 句子级 `source_segments.json`/`source.txt`（保留标题/章节/参考文献/公式/表格类别） |
| `scripts/glossary_extract.py` | 解析输入术语表 + 抽取候选术语（缩写/短语/n-gram/化学式/中文 n-gram） |
| `scripts/check_translation.py` | 逐段核验数字/单位/引用/术语/hedge/否定/语言；标记与确认匹配；`translation_checks.json` |
| `scripts/validate_outputs.py` | 硬门禁：缺失段/语言/原文篡改、未确认标记、术语表冲突/过少、claims 引文、change_log/overview、状态 |
| `scripts/assemble_outputs.py` | 生成 `translation.md`、`bilingual.md`、`preserved_facts.json`、`evidence_map.json`、`change_log.json`、`report.md`、`result.json` 与契约映射；二进制检查 |
| `scripts/selfcheck.py` | 合成 21 段 EN→ZH 自检（正例 + 19 负例 + 2 确认/例外正例） |
| `reference/input_contract.md` | 输入形态、输出契约映射、`result.json`、状态语义 |
| `reference/schemas.md` | `bilingual.json`、`glossary.json`、`claims.json`、`change_log.json`、`overview.json` 与校验规则 |
| `reference/translation_rules.md` | 术语/数字/单位/引用/否定与 hedge 规则、单位规范表、误判防护 |
| `templates/*.json` | glossary/bilingual/claims/change_log/overview 起写模板 |
| `examples/` | 合成输入与示例输出（**标注示例，非正式案例答案**） |

## 限制

- `source_extract.py` 按空行分块并对英文/中文分句；PDF 的换行与分栏可能使句子/段落边界不理想，
  但 `segment_id` 始终稳定，按 `source.txt` 逐段翻译即可。表格/图片内的数字需从抽取文本核对，
  扫描件需 OCR。
- 术语/数字/单位/引用核验是确定性的**表面保真**检查：能发现遗漏/改动，但不能判断译文在语义上
  是否最优；语义质量由 Agent 的翻译与人工/评审判断。hedge/否定使用启发式词表（中英文），
  可能产生需人工确认的标记，这正是设计目的（标记而非悄悄放过）。
- 数字比较基于数值（`92.5` 与 `92.50` 视为相同）；不判断有效数字位数是否符合期刊要求。
- 单位规范表覆盖常见科研单位与中文对应（见 `reference/translation_rules.md`）；未知单位不报错
  但也不做换算。
- 不做公式/表格结构重建；不改参考文献格式（默认原样保留）；不联网、不调用外部翻译 API。
