# 交付前质量检查（quality_checklist）

## A. 流程与覆盖

- [ ] 运行了 `probe_env.py`（可选）→ `discover_input.py` → `extract_sources.py` →
  `make_worklist.py` → 填写 `judgments.jsonl` → `screen_rank.py` → `assemble_outputs.py`。
- [ ] `work/screening.json.counts.total_records == len(records.json)`；`screening.json.records`
  与 `records.json` 一一对应（无遗漏、无重复、无未知 id）。
- [ ] 每条 judgment 的 `decision`/`tier`/分项在允许范围；include 有 `reason` 与逐字引文。
- [ ] 输入给了 label 词表时，`label` 全部在词表内；输入给了纳排条款时 `criteria_hits` 有条款 ID。

## B. 证据与可复核

- [ ] `evidence_log.json` 每条 include 有 `quote`+`locator`；引文逐字（校验已通过）。
- [ ] 引用摘要中的数字/方向时与原文一致（如 “24% vs 5%” 不要写成 “5% vs 24%”）。
- [ ] `reason` 写的是判断依据（对象/设计/结局/证据），不是空话（≥8 字，非 DRAFT）。
- [ ] 每条排除有原因码，能对应到 `decision_rules.md` 的词表。
- [ ] 报告里给出公式、平局链、k 及依据。

## C. 排序与合并

- [ ] include 中直接对题的关键文献进入 `top_k`，没有被方法/背景文献挤下去（分数链合理）。
- [ ] 标题关键词陷阱被 exclude 或降级；标题无关键词但对题的被 include 并前移（报告 §7）。
- [ ] 预印本/正式版/重复导出一组只占一个 rank；canonical 是正式发表版/更完整版本。
- [ ] 同名不同作者等可疑合并进 `ambiguities`，未被强行合并。
- [ ] 同分由固定链解决，不随机。

## D. 冲突、缺失与诚实

- [ ] 输入意见冲突的记录在 `conflicts.json` 的 human_review 队列，默认 `maybe`+`needs_human_review`；
  如覆盖，`override_reason` 有证据。
- [ ] `omissions.json` 列出缺失元数据、maybe、排除理由计数、未合并可疑项、keyword traps、
  非词面 include、fixtures、未检索声明。
- [ ] `result.json` 的 `status` 与实情一致（无 include → partial；材料不可读 → 说明）。
- [ ] 没有把合成 fixture 当标准答案；没有声称在线检索/全局召回/人工双筛/平台分数。

## E. 文件与契约

- [ ] `result.json` 含 `case_id` 和全部 `output_contract` 字段；每个值指向 `/app/output` 内存在、
  非空的相对路径；目标文件名与 contract 指定一致（含 `.csv`/`.md` 后缀）。
- [ ] 输出全部是文本（`.json/.md/.csv/.txt`），无 PNG/PDF/DOCX/二进制、无符号链接。
- [ ] `work/validation_report.json.ok == true`；`work/run_notes.json` 记录运行信息。
- [ ] 资源限制：≤50 文本文件、单文件 ≤500KB、总计 ≤2MB（本 Skill 本身不足 200KB）。

## F. 常见失败与修复

| 报错（validation_report.errors） | 原因 | 修复 |
|---|---|---|
| `missing judgments for N record(s)` | 有记录没写 judgment | 打开 `worklist.md` 补齐；保持 record_id 一致 |
| `unknown record_id` | record_id 拼错/用了融合 id | 复制 `records.json` 的 `record_id` |
| `evidence quote not found verbatim` | 改写了引文/跨记录引用 | 从该记录摘要/来源块原样复制；或去掉非逐字部分 |
| `include requires at least one verbatim evidence quote` | include 但无引文 | 补一条摘要中的原文句 |
| `'directness' is required for include records` | 分项漏填 | 给齐六个分项（include/maybe） |
| `supplied opinions conflict ...` | 冲突记录被 include/exclude 且无 override | 改 `maybe`+`needs_human_review=true`，或写 `override_reason`+证据 |
| `reason is still the unreviewed draft placeholder` | 没改模板 | 逐条写具体理由 |
| `unknown reason_codes` | 用了词表外的 code | 改成 `decision_rules.md` 的 code |
| contract field 缺失/空文件 | 字段名不在映射表 | 看 `result.output_contract_fields`；若目标文件为空会被自检拦住，重跑 assemble |

## G. 交付自检命令

```bash
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/lit_selfcheck   # 可选：验证包自身
python3 - <<'PY'
import json, os
r = json.load(open('/app/output/result.json'))
assert r.get('case_id')
contract = json.load(open('/app/work/contract.json'))['items']
for c in contract:
    f = c['field']
    assert f in r and os.path.getsize(os.path.join('/app/output', r[f])) > 0, f
print('OK', len(contract), 'contract fields')
PY
```
