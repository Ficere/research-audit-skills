# 分析文件 schema 与校验规则

写在 `/app/work/`。

## 1. glossary.json

```json
{"terms": [
  {"source_term": "removal efficiency", "target_term": "去除率", "note": "percent metric"},
  {"source_term": "rhodamine B", "target_term": "罗丹明 B", "note": "input glossary"}
]}
```

- 也接受列表形状（`[{...}]`）与别名键（`source`/`target`/`term`/`translation`）。
- 每条必须有非空 `source_term` 与 `target_term`；同一 `source_term` 只能有一个 `target_term`。
- **输入术语表**（`glossary_input.json`）的条目全部生效且锁定：agent 的 `glossary.json` 若给同一
  源术语不同译法 → `glossary conflicts with input glossary` 错误；不在 agent 文件里写也会生效。
- 有效术语（输入 + agent 新增）**≥3 条**；至少 1 条出现在源文中；未在源文出现的条目只给 warning。
- 同一目标术语对应多个源术语 → warning（歧义）。
- 术语一致性核验：当源段包含 `source_term`（中文按子串、拉丁按大小写不敏感子串）时，译段必须
  包含 `target_term`；例外见 `bilingual.json.term_exceptions`。

## 2. bilingual.json

```json
{
  "case_id": "SELF-TR-01",
  "source_language": "en",
  "target_language": "zh",
  "segments": [
    {"segment_id": "s001", "source_text": "原句（可选；若写必须与 source_segments 一致）",
     "translation": "译文", "notes": "（可选）"}
  ],
  "omissions": [{"segment_id": "s009", "reason": "该段为图片说明，无可译文本（≥8 字）"}],
  "term_exceptions": [{"segment_id": "s014", "source_term": "removal efficiency",
                       "reason": "作者自定译法 '清除效率'，待作者确认（≥8 字）"}]
}
```

- `target_language` ∈ `zh`/`en`；默认 `source_segments.target_language_hint`。
- 每个源 segment 必须出现在 `segments`（非空 `translation`）或 `omissions`（有 ≥8 字理由）；
  缺译且未声明 → `missing_translation`（不可确认，校验失败）。
- `segment_id` 必须存在；未知/重复 → 错误。`source_text` 若出现必须与源段逐字（规范化空白后）一致。
- `term_exceptions` 每条需要 `segment_id`（存在）、`source_term`、`reason` ≥8 字；否则错误。
- 参考文献（`kind=reference`）：`translation` 写原文（原样保留；不查语言/术语/hedge/否定，数字与
  引用仍比对）。
- 公式/表格（`formula`/`table`）：不查语言/术语/hedge/否定，数字/单位/引用仍比对。

## 3. claims.json（必需）

```json
{"claims": [
  {"id": "C1", "claim": "TiO2 removes 92.5% of rhodamine B within 30 min at 25 °C.",
   "segment_id": "s003", "source_quote": "removes 92.5% of rhodamine B within 30 min at 25 °C",
   "translation_quote": "在 25 °C 下于 30 min 内去除了 92.5% 的罗丹明 B"}
]}
```

- 至少 1 条；`id` 唯一；`claim` ≥8 字；`segment_id` ∈ 源段。
- `source_quote` 必须逐字出现在该源段（规范化空白；或去标点后连续子串）；`translation_quote`
  （若写）必须逐字出现在该段译文。
- 这些 claims 进入 `evidence_map.json`（`source_anchor` = `file#sNNN`）。

## 4. change_log.json（必需）

```json
{
  "modifications": [{"segment_id": "s015", "description": "将 no significant loss 译为 …", "reason": "保留否定范围"}],
  "term_decisions": [{"source_term": "TiO2", "decision": "保留化学式不译", "reason": "输入术语表 + 学科惯例"}],
  "acknowledged_flags": [],
  "human_confirmations": [],
  "unresolved": []
}
```

- 5 个键都必须是列表（即使为空）。
- `modifications` 每条：`description`（或 `change`）≥4 字 + `reason` ≥4 字。
- `term_decisions` 每条：`source_term`（或 `term`）+ `decision`（或 `reason`）≥4 字。
- `acknowledged_flags` 每条：`flag_id`，或 `type` + `segment_id`/`detail`；`reason` ≥8 字；
  必须能在 `translation_checks.json` 的 flags 里匹配（`type`+`segment_id`+detail 或 `flag_id`）。
  匹配成功后该标记进入 `acknowledged_flags`，不再阻塞校验。
- 若存在已确认标记 → `human_confirmations` 不能为空（每条 `{item}` 或字符串 ≥4 字）。
- `unresolved` 每条 `{item, reason}` 均 ≥4 字，或字符串 ≥8 字。

## 5. overview.json（必需）

```json
{"status": "ok | partial | insufficient_evidence",
 "summary": "2–4 句：语向、覆盖、术语/数字/引用核验结果、需要确认的事项",
 "limitations": ["…"]}
```

- `summary` ≥10 字；`limitations` 列表。
- `status: ok` 要求：全部源段已译、无 `omissions`、无 `unresolved`、无未确认标记（校验器核对）。
- 有 `omissions`、`unresolved` 或未确认标记时必须 `partial`。

## 6. 脚本生成（不要手改）

| 文件 | 生成者 | 内容 |
|---|---|---|
| `source_segments.json` / `source.txt` | `source_extract.py` | 源段（`sNNN`）与类别 |
| `glossary_input.json` / `term_candidates.json` | `glossary_extract.py` | 输入术语表 / 候选术语 |
| `translation_checks.json` | `check_translation.py` | 标记（总数/未确认/已确认/by_type）、逐段数字单位引用、术语用量、有效术语表、冲突 |
| `validation.json` | `validate_outputs.py` | 硬门禁结果 |
| `translation.md` | `assemble_outputs.py` | 可编辑译文（段落聚合，`<!-- sNNN -->` 注释） |
| `bilingual.md` | `assemble_outputs.py` | 逐段原文/译文对照（含 notes 与标记） |
| `preserved_facts.json` | `assemble_outputs.py` | 逐段数字/单位对照、引用/术语/标记汇总、claims |
| `evidence_map.json` | `assemble_outputs.py` | claims→源段锚点/引文、术语→源段、略译/确认项 |
| `change_log.json` | `assemble_outputs.py` | 修改/术语决策/已确认标记/人工确认/未解决/略译 |
| `report.md` / `result.json` | `assemble_outputs.py` | 人读报告 / 契约结果 |

## 7. 校验器关键规则（摘要）

- 结构性不可确认标记：`missing_translation`、`language_mismatch`、`source_mismatch`。
- 可确认标记：`number_missing|number_added|unit_missing|unit_added|citation_missing|citation_added|
  term_missing|hedge_missing|hedge_added|negation_missing|negation_added`；无理由或未匹配的留在
  未确认 → 错误。
- 有效术语 <3 → 错误；术语冲突 → 错误；术语例外无理由 → 错误。
- claims 缺失/空/引文不逐字 → 错误。
- change_log 缺键 / 已确认无人工确认 / 理由过短 → 错误。
- overview 缺失、status 非法；`ok` 与 omissions/unresolved/未确认标记矛盾 → 错误。
