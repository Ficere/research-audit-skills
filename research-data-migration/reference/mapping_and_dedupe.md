# 映射、去重与冲突政策（curation.json）

## 1. `curation.json` 字段

```jsonc
{
  "target": {"db": "/input/target.sqlite", "table": "records", "id_column": "id",
             "alias_table": "", "create_missing_tables": true},
  "field_mapping": [{"source_field": "article_title", "target_field": "title",
                     "transform": "whitespace", "status": "mapped", "confidence": "high",
                     "rule": "synonym:title"}],
  "auto_fill": [{"target_field": "source", "rule": "source_ids", "reason": "…"}],
  "identities": [{
    "cluster_id": "C1", "canonical_id": "R002", "record_ids": ["S1-001", "S2-001"],
    "keys": {"doi": ["10.1021/…"], "pmid": []},
    "match_basis": ["doi", "title+year"], "merge_confidence": "high",
    "decision": "merge",                 // merge | single | keep_separate | needs_review
    "reason": "same DOI",
    "suspected_duplicates": [{"record_id": "S2-003", "similarity": 0.97, "doi_differs": false}]
  }],
  "records": [{
    "canonical_id": "R002", "record_ids": ["S1-001", "S2-001"],
    "fields": {"title": "…", "authors": "…", "year": 2022, "doi": "…", "venue": "…"},
    "field_conflicts": [{
      "field": "abstract", "values": [{"value": "A", "record_id": "S1-001"},
                                      {"value": "B", "record_id": "S2-001"}],
      "distinct": ["A", "B"], "resolved": "A", "rule": "most_frequent_then_most_complete",
      "apply": true, "scope": "source"
    }, {
      "field": "title", "values": [{"value": "old", "record_id": "target:R002"},
                                   {"value": "new", "record_id": "S1-001,S2-001"}],
      "distinct": ["old", "new"], "resolved": "old", "incoming": "new",
      "rule": "keep_target_default", "apply": false, "scope": "target"
    }],
    "action": "update_if_exists_else_insert", "overwrite": false
  }],
  "aliases": [{"alias": "doi:10.1021/…", "canonical_id": "R002", "kind": "doi"},
              {"alias": "record:S1-001", "canonical_id": "R002", "kind": "source_record"}],
  "same_name_different_work": [{"title_key": "…", "record_ids": ["S1-001", "S3-001"],
                                "decision": "keep_separate", "reason": "…"}],
  "unresolved": []
}
```

## 2. 身份/去重判据（draft_curation.py 与 validate_migration.py 一致）

1. **强标识**：同一非空 `doi`（归一化：去 URL 前缀、小写、取 `10.x/...`）或同一 `pmid` → 合并。
2. **标题+年份**：归一化标题（小写、去重音、只保留字母数字）相同且年份相同 → 合并；
   但如果两边第一作者姓都已知且不同 → **不合并**；如果两边 DOI 都已知且不同 → **不合并**
   （只进入疑似列表）。
3. **同名不同文献**：相同标题但年份不同，或年份相同但第一作者不同 → 独立记录，写入
   `same_name_different_work`（`decision=keep_separate`）。
4. **疑似重复**：标题相似度 ≥ 0.92、年份相同（或一方缺年份）、第一作者不冲突，但**没有**共享
   DOI/PMID/标题+年份合并信号 → 记 `suspected_duplicates`，**不合并**；由 Agent 决定是否合并
   （合并需有依据：DOI/PMID/标题+年份 + 第一作者，写进 `identities` 与 `records` 映射）。
5. **同标识不得拆分**：同一 DOI/PMID 出现在两个 canonical → 校验 FAIL（C03d）。
6. 每条提取源记录必须**恰好**出现在一个 identity 的 `record_ids`（C02）；`decision=needs_review`
   必须清零。

## 3. 合并字段取值规则（来源内冲突）

- 候选值：该 identity 内所有源记录经映射/变换后的值（去空）。
- 默认规则：出现次数多 → 字符串更长（更完整）→ 字典序；`resolved` 写选定值，`apply=true`。
- 领域优先级（如 PubMed > 预印本、最新版本 > 旧版本）请手动改 `resolved`，并在 `rule` 写明依据
  （如 `"source_priority:pubmed"`）；不要只改 `fields` 不改 `field_conflicts`。
- 冲突必须记录 `values`（原值 + 来源 record_id）与 `distinct`。

## 4. 目标端冲突政策

- 目标行已有非空值，与来源不一致 → 记为 `scope=target` 冲突：
  `resolved` = 目标值，`apply=false`（默认保留目标）；
- **要采用来源值**：设 `apply=true` 且 `resolved` 等于该来源值（必须等于 `fields[field]`），
  迁移时更新并写入 `migration_conflicts`（resolution=`source_wins`）；
- 或者整条记录 `overwrite=true`（该记录所有字段冲突均采用来源值）；
- 未允许的冲突：保留目标值，写 `migration_conflicts`（resolution=`kept_target`），
  进入 `migration_state.unresolved_conflicts`、`conflicts.json` 与 `result.uncertainty`。
- 目标端为空值 → 不算冲突，直接回填（`fill`）。
- 重复运行：值已一致 → noop；目标值不同且政策未变 → 仍保留目标并重新记冲突，不改数据。

## 5. 别名

- 每个源记录：`record:<record_id>`（kind=`source_record`）；
- 每个 DOI：`doi:<归一化 DOI>`（kind=`doi`）；每个 PMID：`pmid:<数字>`；
- 每个标题+年份：`titleyear:<normkey>|<year>`（kind=`title_year`）；
- 写入目标别名表：若目标已有名字含 `alias` 的表，用其 `alias`/`canonical_id`（或相近列名）；
  否则创建 `record_aliases(alias, canonical_id, kind, source)`；`INSERT OR IGNORE` 保证幂等。
- 不得出现指向不存在记录的别名（校验 C07a）。

## 6. 同名/疑似提示的处理

- 报告（`migration_report.md` 第 3 节）必须列出待人工复核项。
- 建议合并的疑似重复必须改变两处：`identities[].record_ids` 与 `records[]` 分组、`aliases`。
  最稳妥的做法是修改 `draft_curation.py` 生成的 cluster 前，直接重写对应 `curation.json` 条目并
  重跑 `migrate.py`（幂等，已写入的可更新）。
