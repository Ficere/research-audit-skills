# 输出契约（output_contract）

## 1. 输入侧契约

`read_case.py` 从 `case.json` 读取：

- `case_id` / `caseId` / `case_name` / `case`（缺省用输入目录名）
- `output_contract`（或 `outputs` / `output_files` / `required_outputs` / `deliverables`）：dict 或 list 或逗号分隔字符串
- `questions` / `queries` / `search_questions` / `asks` / `information_needs` / `retrieval_questions` / `user_questions`（字符串或含 `question/text/query`、`filters`、`required_aspects` 的对象）
- 文档元数据：`documents` / `files` / `library` / `corpus` / `materials` / `file_metadata` / `metadata` / `catalog`
- 别名/版本：`aliases` / `alias_map` / `renames` / `previous_names`；`version_notes` / `revision_notes` / `administrative_notes` / `file_notes` / `notes` / `changelog` / `version_history` / `revisions`
- 输入文件：`/input` 下全部文件（排除 case.json/task.md/隐藏文件），保留相对路径。

`output_contract` 字段→文件映射规则（`skilllib.contract_target`）：按字段名/说明中关键词映射到 `answers`/`report`/`library_index`/`evidence`/`operations`/`issues`/`result`；说明里若含文件名则用该文件名（仅 `.md/.json/.txt/.csv/.jsonl`）。未命中关键词时：`.md/.txt`→report、`.jsonl/.log`→operations、其他 `.json`→answers。`result.json` 的约定字段（如 `answers: "answers.json"`）会同时写入结果根。

## 2. 输出文件

| 文件 | 何时必写 | 格式 |
|---|---|---|
| `answers.json` | 是 | `{case_id, generated_at, status, questions:[{id, question, status, reason, answer, claims[], filters, filter_audit, coverage, independent_evidence, hits[], unsearchable_after_filter, relaxation_preview, missing_aspects}]}` |
| `search_report.md` | 是 | 中文为主、结构见 SKILL Step 8 |
| `library_index.json` | 是 | `{case_id, input_dir, summary, documents[], works[], duplicates[], aliases[], version_note_directives[], unresolved_version_notes[], doc_membership{}, permissions[], stats}` |
| `evidence.json` | 是 | `{case_id, evidence:[hit+question_id+question], count, independent_sources[]}` |
| `issues.json` | 是 | `{case_id, count, issues:[{id, severity(high/medium/low), type, target, detail, action}]}` |
| `operations_log.json` | 是 | `{case_id, count, operations:[{ts, step, action, target, status, detail}]}` |
| `run_notes.json` | 是 | 技能版本/输入/是否提供 answer_plan/校验结果/限制/恢复标记 |
| `result.json` | 是 | `{case_id, status(ok/partial/failed), generated_at, summary{}, outputs{field:filename}, answer_status{}, library{}, evidence{}, issues[], limitations[], sources{}, run{}, <contract fields>}` |
| 契约映射文件 | 每个契约字段 | 内容按 kind 复制；`result.<field>` = 相对文件名 |

## 3. 必填与不变量（门禁）

- `result.json` 含 `case_id`、`status`、`outputs`、全部契约字段（字段名→相对文件名）；契约文件全部存在且非空。
- `answers.json.questions[]` 覆盖 `questions.json` 的所有问题（`E1`）。
- 每条 hit：`block_id` 存在且属于 `doc_id`、`sha` 一致、`page/section` 一致、`quote` 逐字（`E2/E3`）、满足硬过滤（`E4`）、独立性与 canonical 一致（`E5`）。
- `claim.hit_ids` ⊆ 该问题 `hits[].hit_id` 且非空；claim 数字有支撑（`E6`）；状态与命中一致；`relaxation_preview.used_as_answer=false` 且其违反过滤的候选不得出现在 hits（`E4/E6`）。
- `independent_evidence.count/distinct_works` = 独立命中按 `work_id` 去重（`E7`）。
- 提交包扩展名仅白名单文本；不得出现二进制/符号链接；所有路径相对 `/app/output`。

## 4. 退出码与日志

| 脚本 | 退出码 | 关键输出 |
|---|---|---|
| `probe_env.py` | 0 | `env_report.json`；`PDF_ROUTE` 等 |
| `read_case.py` | 0 | `input_manifest.json`/`questions.json`/`case_notes.json` |
| `extract_library.py` | 0 | `library/documents.json`、`library/blocks.jsonl`、`operations.jsonl` |
| `organize_versions.py` | 0 | `library/versions.json`、operations |
| `search.py` | 0（无问题则 2） | `search_results.json`、operations |
| `verify_outputs.py` | 0=PASS / 1=FAIL | `ERROR/WARN/CHECKS/VERIFY` |
| `compose_outputs.py` | 0=PASS / 1=FAIL | `STATUS/ANSWERS/CONTRACT/FILES/GATE_ERROR/RESULT` |

`compose_outputs.py` 即使校验失败也会把已生成交付物写出（便于保底），但 `RESULT: FAIL` 时不得视为已完成；按 `ERROR` 修复后重跑。
