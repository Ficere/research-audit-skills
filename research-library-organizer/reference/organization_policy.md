# 整理策略：分类、标签、命名、去重、版本、归档与回滚

## 1. 分类（`organize_by`）

| 取值 | 目录 | 说明 |
|---|---|---|
| `type`（默认） | `articles/` `preprints/` `supplements/` `theses/` `conference/` `datasets/` `reviews/` `errata/` `books/` `other/` | 按 `doc_type`（journal-article/review/preprint/supplement/thesis/conference/dataset/erratum/book/other） |
| `year` | `by-year/<year>/` 或 `by-year/unknown/` | 年份来自元数据/文本/文件名，缺失 → unknown |
| `topic` | `topics/<tag>/` 或 `topics/uncategorized/` | 用第一个规范标签 |
| `journal` | `journals/<venue-slug>/` | 期刊/会议名 slug |
| `project` | `projects/<project>/` | 元数据里的 `project` 字段，缺失 → general |

- `taxonomy`：若 `case.json` 给自定义词表（非文档类型），按关键词命中标题/摘要/关键词/标签归入
  `topics/<name>/`；命中不到 → `topics/uncategorized/`。若词表是文档类型（期刊论文/预印本/补充材料/
  学位论文/会议论文/数据集/综述/勘误），等价于 `type`。
- 管理/元数据文件永远在 `_admin/`；不可读文档在 `_quarantine/<原分类>/`；重复/非 canonical 版本在
  `_archive/duplicates/<canonical>/`、`_archive/versions/<family_id>/`。
- 分类依据写进 `manifest.reason`；元数据不足不改用文件名关键词硬猜类型（文件名只用于降级提示）。

## 2. 标签（tags）

- 来源：显式 `keywords`/`tags`；没有关键词时从标题/摘要抽取 4+ 字符词（去停用词、去泛词如
  study/trial/analysis/results/paper）。
- 归一：NFKC、小写、空格/下划线 → `-`；去首尾标点；去掉复数词尾 s（但保留 `-is/-us/-ss/-sis` 结尾，
  如 `meta-analysis`）；去重。
- 合并：如果一个标签的 token 集合是另一个标签的真子集（如 `sleep` vs `sleep-onset`），丢泛词留具体词。
- 上限 8 个；不生成不存在的领域同义词（同义合并仅限大小写/连字符/单复数/子串包含）。
- 每条标签记录来源（`tag_sources`）；管理/元数据/空记录可无标签。

## 3. 自动命名（`naming_template`）

占位符：

| 占位符 | 值 | 缺失降级 |
|---|---|---|
| `{first_author}` / `{author}` | 第一作者姓（`Family, Given` → Family；`Given Family` → 最后词；清理非法字符） | `unknown-author` |
| `{authors}` | 1 位=姓；2 位=`A-and-B`；≥3 位=`A-et-al` | `unknown-author` |
| `{year}` | 4 位年份 | `nd` |
| `{short_title}` | 标题前 6 个非停用词（CJK 取前 40 字） | `untitled` |
| `{title}` | 净化后的完整标题（≤80） | `untitled` |
| `{doi}` | DOI，`/`→`_`、`.`→`-` | `no-doi` |
| `{venue}` / `{journal}` | 期刊/会议 slug（≤30） | `unknown-venue` |
| `{type}` / `{version}` / `{id}` | 类型/版本/文件 id | 原值 |

- 模板来自 `case.json`（`naming_template`/`name_template`/…）或 `task.md`（"template"/"模板"/
  代码 span `{...}`）；中文占位符 `作者/年份/标题/期刊/DOI/类型/版本` 自动翻译；`DOI` 模板等价 `{doi}`；
  `作者-年份-标题` → `{first_author}-{year}-{short_title}`；默认 `{first_author}-{year}-{short_title}`。
- 净化：NFKC、`&`→`and`、非法字符 `\/:*?"<>|#%{}^~`$!@+;=,` → 空格、空白/下划线 → `-`、
  连续 `-` 合一、过长按 140 字符截断；保留扩展名（小写）。
- 降级/缺失占位符写入 `naming_degraded`；重名 → 追加 `-<sha8>`，仍冲突再加 `-2`；**绝不覆盖**。
- 补充/勘误若模板名未含 `supplement`/`erratum` 则追加版本标签；归档版本追加 `-<version>`（若未含）；
  归档重复追加 `-duplicate`。
- 管理/元数据文件：原名（`README_versions.md` → `README-versions.md`）放到 `_admin/`。

## 4. 重复去重

- 第一层：`sha256` 相同 → 完全重复；选 canonical（优先级版本高的，或管理笔记指定的 published
  目标）；其余归档 `_archive/duplicates/<canonical_file_id>-<title>/`，记录 `duplicate_of` 与
  `match=sha256`。
- 第二层：同一工作（DOI；否则 标题+第一作者+年份，标题 ≥15 字符；否则 arXiv id；管理笔记关系）→
  版本族，不是重复；只有内容不同才按版本处理。
- 不按文件名判断重复；同名不同内容不合并、不覆盖。
- `duplicates.json` 记录组、canonical、归档项、证据（原路径列表 + sha 前缀）。
- 只归档、不删除；归档文件仍纳入 manifest 与索引，可回滚。

## 5. 版本区分

| version | 识别信号（管理笔记/元数据 > PDF 内嵌 > 文本 > 文件名） | 目录/角色 |
|---|---|---|
| `published` | 管理笔记 "published version of"；元数据 version=published/final；DOI+期刊；正式版 | 留在分类目录（如 `articles/`） |
| `accepted` | accepted manuscript/postprint/录用 | canonical 若没有 published；否则归档 |
| `preprint` | 预印本/arXiv/bioRxiv/medRxiv/preprint 元数据或文本 | 若无 published 则留 `preprints/`；否则归档 `_archive/versions/` |
| `supplement` | supplement/supplementary material/补充材料；管理笔记 "supplementary material for" | 留 `supplements/`；记 `supplements` 到父版本族，缺字段可从父继承 |
| `revised` | revised/revision/v2/修订 | 新修订为 canonical（同族），旧版本归档 |
| `erratum` | erratum/corrigendum/correction | 留 `errata/`；关联父族 |
| `thesis`/`conference`/`dataset` | 学位论文/会议/数据集 | 对应目录 |
| `retracted` | retracted/withdrawn | 保持分类；状态标记（不删除） |
| `unknown` | 无法判定 | 按 doc_type 归类，`version=unknown`，recovery 记录人工复核 |

- canonical 优先级：published(0) > accepted(1) > revised(2) > conference(3) > preprint(4) > thesis(5) >
  dataset(6) > supplement(7) > erratum(8) > unknown(9)；同优先级按 file_id。
- 管理笔记关系优先于自动推断；若与提取冲突，记 `field_conflicts` 并注明 admin override。
- 版本族 `versions.json`：family_id、work_key（doi:/arxiv:/title:…）、canonical_file_id、members、relations、
  supplements、errata、decision。
- 复现运行：同一输入/规则 → 同一 plan（排序按 file_id/优先级）；不同规则重跑 → 旧工作副本移到
  `_superseded/library-<hash>/` 保留。

## 6. 回滚与幂等

- `library/_journal.json` 每个 `move` 记录 `original_path`、`final_path`、`sha256`、理由；`keep` 无操作。
- `rollback.py` 逆序 move：`final_path` → `original_path`，校验 sha256；冲突（目标已存在不同内容）
  不删除、报告；输出 `rollback_log.json`。
- 重跑 `apply_library.py`：`_state.json.plan_hash` 相同 → `idempotent_noop`；不同 → 旧目录移到
  `_superseded/` 再重建。
- 不允许用“先删除再复制”的方式整理；输入 `/input` 永不修改。
