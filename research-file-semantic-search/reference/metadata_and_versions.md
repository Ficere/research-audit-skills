# 元数据与版本规则（metadata_and_versions）

## 1. 元数据字段（规范名）

`title`, `authors`（列表或字符串）, `year`, `project`, `batch`, `version`, `doc_type`, `permission`, `tags`, `doi`, `journal`, `language`, `status`, `description`, `subject`, `abstract`, `volume`, `pages`, `publisher`, `url`。其他键保留原名（小写、`-`/空格→`_`）。

来源优先级（高→低，逐字段记录在 `metadata_provenance`）：

1. `metadata_overrides.json`（人工修正，带 `source`）→ `"metadata_overrides:<source>"`
2. `case.json` 逐文件元数据（`documents/files/metadata/library/corpus/materials/file_metadata` 列表或字典；也接受 `metadata` 键按路径映射）→ `"case.json"`
3. 文件内嵌元数据（DOCX/XLSX/PPTX core.xml、PDF Info/XMP、MD frontmatter、HTML meta、JSON 顶层）→ `"embedded"`
4. 文件名推断（年份、`vN`/`revN`/`第N版`/`final`/`draft`/`accepted`/`published`/`preprint`、`batchX`、`projectX`、类型词）→ `"filename_inferred"`，同时记录 `inferred`
5. 标题回退：首个 heading → `first_heading`；否则文件名 stem → `filename`
6. `doc_type` 缺失时按扩展名填 → `"extension"`

**矛盾不静默覆盖**：同一作品不同成员的字段不一致 → 写入 works.conflicts（字段/成员值/裁决），并进 `issues.json`。

## 2. 别名（aliases）

- 显式 `aliases`/`alias_map`/`renames`/`previous_names`：`{alias: target}` 或 `[{alias, target}]`，值为相对路径或文件名（可写 basename/stem）；解析结果记 `aliases[]`（alias/target/alias_doc/target_doc/source/resolved）。
- 版本说明文本里的「A 又名/曾用名/formerly named B」被解析为 alias 指令（第一条为 alias，第二条为 target）。
- 未解析的别名 → `issues.json` 的 `alias_unresolved`；在 `metadata_overrides`/`case_notes.json` 中补映射再跑。
- 别名只是名称关系，**不改变内容**；若内容相同还会被 sha256 判为副本。

## 3. 副本、版本与作品分组

- **副本**：sha256 相同；同一作品内保留一个 primary（非 copy 命名、可读、路径短），其余 `role=duplicate` 或显式 alias 的 `role=alias`。副本永远 `independent=false`。
- **版本**：同作品内内容不同且版本标记不同（或说明/相似度指示修订）。版本顺序：显式 `supersedes/replaces/旧版/最新` 说明 → 版本号（`draft=10 < preprint=40 < submitted=50 < accepted=80 < published=90 < final=99`，或数值 `v1<v2<v2.1`）→ 年份 → 文档 id。相邻版本默认后者 `supersedes` 前者。
- **作品（work）分组键**：DOI → 显式别名/版本说明 → 规范化标题 + 第一作者（非泛化标题，如 "notes"/"data"/"protocol" 这类泛标题回退到路径 stem）→ 内容 token Jaccard（≥0.85 且 token≥30 合并；0.6–0.85 仅记 near_duplicate，不自动合并）。
- **canonical**：显式别名 target（若可读）→ 最新版本中可读、非副本/非别名者 → 最晚可读成员。只有 canonical 且可读成员 `independent=true`。
- **旧版本查询**：`filters.version="old"` 匹配非 canonical 的 version/alias/duplicate 成员；命中会标 `independent=false` 与 `canonical_doc_id`，可用于「当时那版怎么写的」。

## 4. 版本说明文本的解析

`case_notes.json` 的 `version_notes` 收集自 `case.json` 的 `version_notes/revision_notes/administrative_notes/file_notes/notes/changelog/version_history/revisions`、以及输入目录里文件名含 version/changelog/notes/admin/alias/readme/manifest/metadata/index/revision/catalog/inventory/log/说明/版本/备注/元数据/目录/索引 的文本/JSON/CSV 文件。识别关键词：

| 指令 | 触发词（例） | 作用 |
|---|---|---|
| `supersedes` | supersedes, replaces, latest version, 取代, 替代, 更新, 最新版 | 新旧版本边（按版本号校正方向） |
| `copy` | copy, duplicate, identical, 副本, 复制 | 归入同作品 + 副本 |
| `older` | previous/older/prior version, 旧版, 上一版 | 旧→新边 |
| `alias` | alias, renamed, formerly, 又名, 别名, 曾用名 | 别名边 |
| `obsolete` | retract, withdraw, obsolete, deprecated, 作废, 撤回 | 记录（不自动删除文档） |

未提到已知文件名的说明进入 `unresolved_notes`（不丢）；对应文件存在但方向不确定时按版本号/年份校正。

## 5. 人工修正（metadata_overrides.json）

```json
{
  "library/projectA_2023_batch2_v2_buffer_recipe.md": {
    "project": "PRJ-A", "year": 2023, "batch": "B2", "version": "2",
    "source": "case.json#documents[2]"
  },
  "library/treatment_protocol.docx": {"permission": "restricted", "source": "admin note 2026-01-05"}
}
```

写完后运行 `extract_library.py --only <路径1>,<路径2>`（保留其他文档与 doc_id），再 `organize_versions.py` → `search.py`。每次修正必须能指向来源（case 字段/版本说明行/管理员备注）；不得凭猜测改版本或年份来「让问题通过」。
