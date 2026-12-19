# 输出契约与 result.json 组装规则

## 1. 契约解析（`discover.py` / `finalize.py` 共用 `common.contract_fields`）
支持的 `output_contract` 形态：
- 字符串列表：`["cleaning_summary", "findings", ...]` → 字段即列表项；
- `{"required_fields": [...]}` 或 `{"fields": {"a": "说明", ...}}` → 取该列表/键；
- `{"result": {...}}` → 取 `result` 下的字段；
- 顶层映射 `{"a": "说明", "b": "..."}` → 取顶层键（忽略 `files`/`artifacts`/`notes` 等元键）。
嵌套对象里的 `required_fields`/`fields` 也会被展开（最多 3 层）。**若契约含嵌套对象描述，请同时跑 `discover.py` 打印的原始 `contract` 并按它组织值**。

## 2. `result_fields.json` → `result.json`
`/app/work/result_fields.json` 是 Agent 的唯一手写结果映射：`{"<字段>": <值>, ...}`。

`finalize.py` 生成：
```json
{
  "case_id": "…",
  "status": "complete | partial | failed",
  "<contract_field_1>": "…",
  "…": "…",
  "artifacts": [{"path": "tables/desc1.csv", "bytes": 123, "sha256": "…"}],
  "sources": [{"path": "measurements.csv", "sha256": "…", "bytes": 123, "kind": "table"}],
  "uncertainty": ["…"],
  "change_records": [{"step": "clean1", "op": "drop_duplicates", "params": {…}, "rows_before": 38, "rows_after": 35}],
  "skill": {"name": "analysis-evidence-ledger", "version": "1.0.0"},
  "missing_contract_fields": [],
  "warnings": []
}
```
- 契约字段**按契约顺序**排在 `case_id`/`status` 之后；Agent 额外给的字段原样保留；
- 若契约本身要求 `artifacts`/`sources`/`uncertainty`/`change_records`，以 Agent 给的值为准，脚本不覆盖；
- `change_records` 未提供时从 `analysis_log.json` 的 `clean` 步骤自动生成；`uncertainty` 未提供时读 `/app/work/uncertainty.json`（列表或字符串），否则 `[]`；`sources` 未提供时取 `input_manifest.json` 的文件清单；
- `artifacts` 永不包含 `result.json`/`validation.json` 自身；包含 `stats.json`、`analysis_log.json`、`tables/*`、`clean/*`、`figures/*`、`checks.json` 等。

## 3. status 与诚实降级
- `complete`：任务要求的主要步骤都执行成功、契约字段齐全；
- `partial`：有步骤失败/字段缺失/时间不足但已保存可用产物；`status_note` 或 `uncertainty` 必须写明未完成项；
- `failed`：无法产生任何有效结果。
- 自动规则：`stats.json.status == "partial"` 或 `stats.errors` 非空而 Agent 写 `complete` → 脚本降级为 `partial` 并记 warning；`missing_contract_fields` 非空时 `status_note` 列出缺失字段。

## 4. 门禁（`validation.json`）
阻塞项：`case_id_present`、`all_contract_fields_present`、`status_valid`、`artifacts_exist`、JSON 可序列化（无 NaN/Infinity）。
非阻塞信息项：`contract_present`、`stats_complete`、`fields_file_present`。
`gate == "PASS"` 才视为可交付；FAIL 时返回码 1（`--allow-missing` 仅跳过字段缺失阻塞，仍会把缺失写入 `missing_contract_fields` 与 `status_note`）。

## 5. 字段映射建议（按常见任务词）
| 常见字段名 | 取自 |
|---|---|
| `cleaning_summary` / `cleaning` | `stats.steps.<clean_id>.result`（rows_before/after/rules） |
| `descriptive_statistics` / `summary_stats` | `stats.steps.<describe_id>.result.stats` |
| `correlation` / `correlations` | `stats.steps.<corr_id>.result`（r/n/p） |
| `group_comparison` / `group_test` / `hypothesis_test` | `stats.steps.<cmp_id>.result`（group_stats+test） |
| `regression` / `model` | `stats.steps.<reg_id>.result`（coefficients/r2/n/relevant） |
| `sql_result` / `query_result` / `query_log` | `stats.steps.<sql_id>.result`（query/n_rows/rows）+ `analysis_log` 的 sql 记录 |
| `figures` / `plots` / `visualizations` | 相对路径列表 `figures/<id>.svg` + 每图说明 |
| `findings` / `conclusions` / `interpretation` | Agent 写：结论 + step id + 数字 + 边界 |
| `report` / `report_path` | `report.md` 相对路径 |
| `uncertainty` / `limitations` / `anomalies` | 缺失/异常/口径/未做项 |
| `change_records` / `changes` | 清洗/修改记录 |

不要伪造未要求的字段；若契约字段名不在上表，就从对应 step 结果取名并把取值来源写在值里（如 `{"table": "tables/desc1.csv", "n": 30, ...}`）。
