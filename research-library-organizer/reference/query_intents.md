# 查询意图与答案格式（query_library.py）

查询来源：`case.json` 的 `queries|questions|searches|search_queries|asks`，`task.md` 的
`Queries/Questions/查询/检索/问题` 小节（编号/项目/问号行），以及命令行 `--query`。

| intent | 触发（示例） | 答案/匹配 |
|---|---|---|
| `doi_lookup` | `Do we have DOI 10.5555/...?`、包含 DOI | 匹配同 DOI 的所有版本记录（file_id、最终路径、版本）；附版本族证据 |
| `duplicates` | `Which files are duplicates?`、重复/副本/dedup | 带 `duplicate_of` 或 `role_final=archived_duplicate` 的记录 + 重复组 |
| `version_query` | `Which file is the published version of Smith 2023?`、`preprint version of…`、哪个版本 | 按标题/作者/年份/DOI/文件名匹配版本族：canonical（版本）、其他版本（file_id+version）、supplements |
| `supplements` | `List all supplements`、补充材料/附录 | `role_final=supplement` 或 `doc_type=supplement`；若提到 for/of 某文献则按族过滤；附 `supplement_to` 关系 |
| `recovery_status` | `Which files are unreadable or quarantined?`、scanned/encrypted/missing metadata/恢复 | `status!=ok` 或 `role_final=quarantined` 的记录与状态 |
| `alias_lookup` | `What is the alias publisher_final.pdf?`、旧名/别名 | alias→file_id→最终路径；未知时列出已知别名 |
| `list` | `List all files`、清单、多少、how many | 全部记录（最多 20 条摘要；matches 全部） |
| `search` | `Find studies about insomnia`、任意关键词 | 按标题 4 / 作者 3 / 标签 2.5 / 关键词 2.5 / 期刊 2 / DOI 6 / 年份 2 / 类型 1.5 / 版本 1 / 路径 1.5 加权；返回 top 6 与分数；无命中明说没有 |

- 年份/作者/类型词也参与评分（如 "Jones 2021"）；数字规范化（sixty-four↔64）。
- 答案只引用最终 manifest 中 file_id/路径；不存在的 DOI/别名/主题 → 明确说“没有/未匹配”，不编造。
- 每个查询输出：`{query, intent, answer, matches[{file_id, final_path, title, authors, year, venue, doi,
  doc_type, version, status, tags, sha256, role_final, duplicate_of, family_id, aliases, score?}], evidence}`；
  结果写 `output/search_results.json` 与 `work/search_results.json`。
- 新增查询：`python3 scripts/query_library.py --work W --output O --query "..."`（会覆盖 `search_results.json`；
  如需追加，先保存或把 task.md 查询一次性跑完）。
- 校验器会检查查询结果中的 file_id/final_path 仍在 manifest 中。

## 常见问题

- **查询写了作者姓但匹配到多个工作**：答案会列多个 matches；可加年份/DOI/标题词精确化。
- **自定义问题不在上表**：会落到 `search` 关键词检索；若需要精确回答，在 result.json 里补充或
  先在 task.md 中写清；不要手工编造答案绕过 manifest。
- **别名大小写/扩展名差异**：`alias` 按小写匹配；`publisher_final` 与 `publisher_final.pdf` 都可能
  命中同一记录（答案给出规范 file_id）。
