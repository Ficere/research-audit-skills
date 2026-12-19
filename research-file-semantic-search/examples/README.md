# 示例（合成案例，非正式案例答案）

- `synthetic_case/input/`：自造的虚构文件库（5 个文本文件）：同一份「Buffer Recipe Notes」的 v1（HEPES 20 mM / KCl 100 mM / pH 7.0）与 v2（Tris 10 mM / NaCl 150 mM / pH 7.5）、v2 的改名副本、一份 `culture_log.json`（2022 年 DMEM/RPMI）、一份 `version_notes.md`（说明 v2 supersedes v1、副本关系）。`case.json` 给出逐文件元数据、别名、版本说明、4 个问题与 `output_contract`。
- `query_plan.example.json`：Agent 写的语义查询计划（概念/变体/必需要点；过滤沿用 case.json）。
- `answer_plan.example.json`：Agent 写的答案计划（claims 引用 `hit_ids`；Q3 为过滤排除的 `not_found`）。
- `example_output/`：用本 Skill 在合成案例上运行得到的**示例输出**：`answers.json`、`search_report.md`、`library_index.json`、`evidence.json`、`issues.json`、`operations_log.json`、`run_notes.json`、`result.json`，以及复制过来的 `query_plan.example.json`/`answer_plan.example.json`。`case_id = EXAMPLE-139745c7`，**不是任何正式案例的结果**。

示例要点：

- v1 落在 canonical v2 的同一作品中（`versioned_works=1`），Q4（`version=old`）命中 v1 但 `independent=false`、`canonical_doc_id=D002`；
- 副本 `buffer_recipe_v2_copy.md` 作为 alias/duplicate 合并，不会成为独立来源；
- Q3（PRJ-C/2024）返回 `not_found` + `filter_blockers`，并给出明确标注 `used_as_answer=false` 的 `relaxation_preview`；
- 运行状态为 `partial`（版本间 year/batch/version 元数据冲突已记录在 `issues.json`），不假装 `ok`。

二进制格式（PDF/DOCX/XLSX/PPTX）、权限 000、无文本层扫描件与 OCR sidecar 恢复、7 个负例门禁用例在 `scripts/selfcheck.py` 中构造并运行（不放进示例目录，避免二进制文件进入提交包）。

复现：

```bash
cd /path/to/skill   # 本目录的上一级（含 scripts/）
# 合成示例（自动建临时库并跑全部脚本）
python3 scripts/selfcheck.py --work /tmp/selfcheck-139745c7
```
