# 异常与恢复（failure_handling）

## 1. 状态定义（documents.json）

| status | 含义 | 后续 |
|---|---|---|
| `indexed` | 有可检索文本或结构化记录 | 可检索 |
| `needs_ocr` | PDF 页数>0 但文本字符 <40（扫描/图片） | OCR/运行时工具 → sidecar → `--only` 重抽 |
| `inaccessible` | 权限位无读位、打开失败、加密无密码 | 记录 `permission_denied`/`encrypted_no_text`；不绕过、不编造；列入 issues/limitations |
| `parse_failed` | 解析异常（内含 `errors`） | 读错误、尝试 sidecar/转换；仍失败如实报告 |
| `empty_text` | 可读但抽取 0 字符 | 检查是否空白/图片；尝试 sidecar |
| `unsupported` | 不支持的二进制（旧 Office/未知格式） | 用运行时 `office-renderer`/`pdf-render-tool` 渲染取文本存 sidecar，或如实报告 |

`errors[]` 保留原始原因（`permission_denied: mode=0o0`、`encrypted_no_text`、`scanned_pdf_no_text_layer: text_chars=0 pages=1`、`extract_failed: ...`）。每个非 `indexed` 文档都会生成 `issues.json` 条目 + 处置建议。

## 2. Sidecar / OCR 协议

存放：`/app/work/sidecars/<sha256>.json`（或 `.txt`；也接受 `ocr/` 目录、doc_id、basename 命名）。格式：

```json
{"pages": [{"page": 1, "text": "..."}], "metadata": {"Title": "..."}}
```

或 `{"blocks": [{"page": 1, "kind": "paragraph", "section": "Methods", "text": "..."}]}`，或 `{"text": "..."}`。`.txt` 用 `\f` 或 `[page N]`/`=== page N ===` 分页。保存后用：

```bash
python3 scripts/extract_library.py --input /input --work /app/work --only library/scan.pdf
```

PDF 总会检查 sidecar：sidecar 文本明显多于内置抽取（>1.2× 且多 40 字符）时替换内置文本，`extraction_route` 变为 `sidecar-*`，并在 `errors` 记录 `builtin_text_replaced_by_sidecar: ...`。没有运行时工具时，也可以由 Agent 阅读渲染图后把**实际看到的文本**写入 sidecar，但必须标注来源；**不得凭猜测补全看不清的公式/数字**。

## 3. 常见恢复流程

| 现象 | 诊断 | 恢复 |
|---|---|---|
| Q 零结果 + `filter_blockers` 非空 | 过滤条件排除了全部文档（如项目/年份不存在） | 不改过滤；报告 `not_found` + blockers + `relaxation_preview`（非答案）；如确定元数据错 → overrides 修正后重跑 |
| Q 零结果 + `unsearchable_after_filter` 非空 | 通过过滤的文件无文本层/不可读 | 对 needs_ocr 文件 OCR sidecar；对 inaccessible 如实说明可能包含答案但不可读 |
| Q `needs_review` | 无命中且存在不可检索文档 | 同上；报告里说明未覆盖范围 |
| Q 命中但不相关 | 概念太泛/变体不足/元数据分组错 | 收紧 concepts、加 `must_include_all`、加 filters；读原文补 `candidate_blocks`；检查版本 canonical |
| 旧版本/副本占据命中 | 版本分组未识别 | 检查 `versions.json` 的 works/aliases/note_directives；补 `case_notes.json` 的 aliases/version_notes 或 overrides；重跑 organize |
| 元数据缺失导致过滤失败 | `field_missing` | 写 metadata_overrides（含 source）→ `--only` 重抽 → organize → search |
| 明文 PDF 抽取乱码 | 无 ToUnicode/复杂编码 | 用运行时 pdf-text-tool 抽文本或 pdf-render-tool+ocr-tool → sidecar → `--only`；仍低质则在 limitations 写明 |
| 脚本崩溃 | 读 stderr 定位 | 用 `--only` 缩小范围；把失败记入 `work/recovery_log.json`（`[{"action","target","status":"failed","detail"}]`），`compose` 会并入 operations；最终 `status=partial/failed` 如实写 |

## 4. 不能做的事

- 不绕过文件权限/加密；不修改、移动、删除输入文件。
- 不用文件名、标签或领域常识编造未读到的内容；不把「工具缺失」写成「文件没有内容」。
- 不放宽硬过滤来凑答案；不把 `relaxation_preview` 写进 `claims`。
- 不改 `verify_outputs.py`/`compose_outputs.py` 让门禁通过；门禁失败先修数据。
- 不把 OCR/抽取失败的文件当作 `indexed`；不把旧版本标成独立证据。

## 5. 恢复后的重跑顺序

```bash
python3 scripts/extract_library.py --input /input --work /app/work --only <path>
python3 scripts/organize_versions.py --work /app/work
python3 scripts/search.py --work /app/work
# 更新 /app/work/answer_plan.json（新增/变更的 hit_id）
python3 scripts/verify_outputs.py --work /app/work
python3 scripts/compose_outputs.py --input /input --work /app/work --output /app/output
```

`--only` 会保留其他文档/块与 doc_id；重跑 organize 可能改变 work 编号（按成员 doc_id 排序），因此**一定要重跑 search 并更新 answer_plan 的 hit_id 引用**。
