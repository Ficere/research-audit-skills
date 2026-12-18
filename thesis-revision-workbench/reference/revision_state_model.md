# 版本与状态模型（revision.py）

## 目录

```
$W/revision/
  state.json                 当前状态（commit 点）：current_version、changes、versions、counters、targets
  versions/v001.json ...     每个版本的完整快照：blocks + changes + target_map + content_sha256
  manuscript.json            当前版本块模型的只读便利副本
  import_receipt.json        导入回执（文件哈希、块数、target 解析方式）
  fault_receipts.json        受控非法操作回执（错误码 + 前后 state 哈希）
```

## 块模型

```json
{
  "id": "C01-P002",
  "kind": "heading|paragraph|list|table|code|formula",
  "level": 0,
  "order": 14,
  "section": "3. Results and discussion",
  "section_path": ["3. Results and discussion"],
  "source_file": "/input/manuscript.md",
  "text": "原文……",
  "text_sha256": "...",
  "char_count": 512,
  "word_count": 88
}
```

段落 ID 来源：
1. 显式标记：`<!-- id: C01-P002 -->`、`<a id="C01-P002"></a>`、`{#C01-P002}`、
   `[C01-P002] 正文`、行尾 `{#C01-P002}`；
2. 否则生成 `B0001...`（或 `--manuscripts` 冲突时加文件前缀）。
   这种情况下若 target id 不同，用 `--target-map` 显式映射，或先查材料中 target id 的
   唯一出现位置（`occurrence_in_block` 自动映射）。

## change 记录

```json
{
  "id": "CHG-001",
  "type": "editorial_annotation",
  "target_id": "C01-P002",
  "target_block_id": "C01-P002",
  "target_section": "...",
  "annotation": "批注正文",
  "rationale": "为什么加这条批注",
  "evidence": [
    {"block_id": "C01-P002", "quote": "精确原文", "quote_sha256": "...",
     "verified": true, "locator": {"block_id": "...", "block_order": 14, "section": "..."}}
  ],
  "status": "proposed|accepted|rejected",
  "created_at": "...", "created_by": "skill",
  "decided_at": "...", "decided_by": "author", "decision_reason": "...",
  "history": [{"at": "...", "op": "propose|accept|reject|reapply", "by": "...", "reason": "..."}],
  "labels": ["editorial", "not-original-source"]
}
```

## 版本规则

- 每次成功 `import/propose/accept/reject/reapply/rollback` 都追加一个新版本
  `vNNN`（单调递增，从不复用/删除）；`versions[]` 记录 `id/parent/op/created_at/snapshot/sha256`。
- `rollback --to v003`：读取 v003 的块与 change 状态，作为**新版本**提交（`op=rollback`，
  `parent=当前版本`），所以历史仍可查；被回退掉的 accept 会重新变成 proposed，可
  `reapply`/`accept` 重放；被回退掉的 proposal 如果 v003 没有就同样不存在，需要重新 propose。
- `compare --from v001 --to current`：输出块文本增删改、批注增删、状态变化与统一 diff。
- `verify` 重新计算每个快照的 `content_sha256` 并与 `versions[].sha256` 比对。

## 受控非法操作（exit 2，JSON error，状态字节不变）

| 命令/场景 | 错误码 |
|---|---|
| `propose` 目标不存在 | `E_TARGET_NOT_FOUND` |
| 目标不在 workorder target_ids | `E_TARGET_OUT_OF_SCOPE` |
| 目标已有 proposed/accepted change | `E_TARGET_BUSY` |
| 批注为空/过短/过长/占位符 | `E_EMPTY_ANNOTATION` / `E_ANNOTATION_TOO_SHORT` / `E_ANNOTATION_TOO_LONG` / `E_PLACEHOLDER_TEXT` |
| 没有证据 / 证据块不存在 / 引文为空 / 引文不是原文子串 | `E_EVIDENCE_REQUIRED` / `E_EVIDENCE_BLOCK_NOT_FOUND` / `E_EVIDENCE_QUOTE_EMPTY` / `E_EVIDENCE_QUOTE_NOT_FOUND` |
| `accept/reject/reapply` 的 id 不存在 | `E_CHANGE_NOT_FOUND` |
| 裁决非 proposed 状态（重复 accept、accept 已拒绝等） | `E_INVALID_STATE` |
| `rollback` 版本不存在 / 本身就是当前版本 | `E_VERSION_NOT_FOUND` / `E_ROLLBACK_NOOP` |
| workspace 已存在（未 `--reset`） | `E_WORKSPACE_EXISTS` |

`fault-demo` 自动演练其中 5 类（未知 change、未知版本、未知目标、未知 reject、坏引文），
并比较操作前后 `state.json` 的 sha256，写入 `fault_receipts.json`。

## 工作区安全

- 所有写入都在 `$W/revision` 与 `$W` 下；输入目录只读；`--reset` 只删除
  `$W/revision`（名字不为 `revision` 时拒绝）。
- 每次命令的错误路径都在写任何文件之前校验；`state.json` 用临时文件 + `os.replace`
  原子替换。
