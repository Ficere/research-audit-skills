# SUBMISSION — 科研资料库整理：真正改动目录，也保留版本关系与回滚记录

## 好任务

**真实问题**：科研资料库通常不是整齐的文献列表，而是论文 PDF、预印本、会议论文、学位论文、
补充材料、扫描件、元数据表和版本笔记混在一起。现有 Agent 常把整理做成聊天清单而不真正改动目录；
只按文件名猜类别、缺元数据时凭空补作者/年份/DOI；去重/改名不可逆，同名不同版本直接覆盖；遇到
加密/扫描/损坏文件就跳过或编造。

**为什么值得做**：资料库要能进真实流程（组内共享、入库、投稿），需要三件事——每份文件的归属与
标签能回到原文/元数据；改名、去重、归档留下可回滚的操作记录；换一批同类文件重跑得到一致结果。
本 Skill 把“哈希清点 → 多来源元数据/管理笔记关系 → 分类/标签/模板命名 → sha256/DOI/标题去重与
版本族 → 实际移动与可逆日志 → 隔离恢复 → 重建索引/回答问题 → 硬门禁”固化为可重复流程；
平台在固定 3 个案例上比较加载/不加载 Skill 的实际结果，题面修订提到 9 文件资料库修补、真实文件、
别名、管理版本笔记、元数据、查询与恢复/索引操作。

**边界**：不做单篇论文精读/翻译/综述写作；不做文献检索发现；不修改 `/input`；不删除任何文件；
不伪造 PDF 文本或 OCR 结果；不猜 DOI/年份。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；适用/不适用、10 条硬规则、运行契约、
Step 0–8 可复制命令、字段/状态/异常表、限制）。

**文件清单**（文本文件，无二进制；约 145 KB）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则（分类/命名/去重/版本/隔离/回滚/查询/契约） |
| `scripts/probe_env.py` | 环境探测（Python/PDF 工具/模块）；不要求浏览器 |
| `scripts/discover_input.py` | 清点资料库（role: document/metadata/admin_notes），解析 `case.json` 的模板/维度/taxonomy/元数据与笔记文件/查询，解析 `task.md` 的模板（代码 span/中文占位符）、分类维度、类型词表与 Questions 小节 |
| `scripts/extract_docs.py` | 文档 → 页/块锚定文本（PDF 多级路由 pdftotext/pypdf/fitz/pdfplumber + 内置回退；DOCX/HTML/TXT/JSON/CSV）；章节推断；排除 task/case |
| `scripts/extract_metadata.py` | 全局/伴随元数据（CSV/JSON/JSONL/YAML）与管理笔记解析；PDF Info/XMP 内嵌元数据；首页文本信号；文件名信号；字段优先级 + 冲突 + 每个字段 source；别名与版本关系解析（published/preprint/supplement/duplicate/revised/erratum/alias，带行号 locator）；空/扫描/加密/损坏/乱码状态；显式恢复字段 |
| `scripts/plan_library.py` | 分类目录（type/year/topic/journal/project/自定义 taxonomy）；标签抽取+归一（单复数、子串、≤8）；模板命名（占位符、降级、重名加 sha、归档版本后缀）；sha256/DOI/标题+作者+年份/管理关系去重与版本族；canonical 优先级；supplement/erratum 关联与父元数据继承；隔离/管理目录；唯一路径 |
| `scripts/apply_library.py` | 在 `/app/output/library` 工作副本上实际复制→移动；不覆盖（冲突加 sha8）；逐条 journal（original/final/sha256/理由）；幂等重跑（plan_hash）；不同计划把旧副本移到 `_superseded/`；写 manifest/index/状态 |
| `scripts/query_library.py` | 8 类查询意图：DOI、重复、published/preprint 版本、补充材料、隔离/恢复、别名、清单、关键词/作者/年份检索；答案只引 manifest 中存在的 file_id/路径 |
| `scripts/rollback.py` | 逆序把 final→original 并校验 sha256；冲突不删除只报告；写 rollback log |
| `scripts/verify_library.py` | 硬门禁：覆盖每个输入、`/input` 未改、最终文件存在+哈希一致、路径唯一/安全、重复/版本归档与 canonical/supplement 关系、管理/隔离目录、标签规范、字段 provenance、DOI 语法、日志逆序模拟还原原路径+哈希、查询引用有效 |
| `scripts/assemble_outputs.py` | result.json（case_id/status/契约字段映射）、manifest.json/csv、duplicates/versions/relations/aliases/journal/index/search_results/recovery/报告/run_notes/validation |
| `scripts/selfcheck.py` | 合成 9 文件案例端到端 55 项（含幂等、回滚、4 组负例、空输入） |
| `scripts/srclib.py` | JSON/哈希/文本归一化/数字词规范化/范围匹配 |
| `reference/*.md` | 整理策略（分类/标签/命名/去重/版本/回滚）、元数据与恢复、查询意图、自检指南 |
| `templates/*.json` | plan / manifest / journal 模板 |
| `examples/` | 合成 9 文件库（含元数据表、管理版本笔记、空扫描）+ 真实运行示例输出（**仅示例**） |

**关键设计（对应评分点）**：

- **真正整理而非建议**：`apply_library.py` 把文件实际移动/改名/归档到 `/app/output/library/`，
  旧路径→新路径逐条可查；`manifest.json/csv` 与 `library/` 一一对应。
- **归属/标签可核对**：每个字段有 source 优先级与冲突；分类依据写入 reason；标签只来自关键词/
  标题/摘要并归一（大小写/连字符/单复数/子串去重，≤8）；缺字段不猜（模板降级并记录）。
- **去重与版本不误删**：sha256 完全相同→重复归档；同一工作不同内容→版本族（published > accepted >
  revised > conference > preprint > thesis），预印本与正式版都保留；补充材料/勘误挂父族并继承父元数据；
  管理笔记关系优先于自动推断并保留冲突。
- **可回滚、可重跑**：journal 记录每次移动的 original/final/sha256；`rollback.py` 逆序还原并校验哈希；
  同一计划重跑 `idempotent_noop`；不同计划保留旧副本到 `_superseded/`；`/input` 只读。
- **异常诚实**：0 字节/空文本、扫描无文本层、加密、损坏、编码乱码 → `_quarantine/` + status +
  `recovery.json`；只从显式 sidecar/管理笔记恢复字段并记 `recovered_fields`；给出人工跟进。
- **可查询/可交接**：重建 `index.json`；`query_library.py` 回答 DOI/版本/补充/重复/别名/隔离/检索，
  答案只引用最终 manifest；`library_report.md` 汇总映射、版本、冲突、查询与回滚方法。
- **输入适配**：`case.json` 规则、`task.md` 模板/维度/问题、任意文件名/元数据格式；自定义 taxonomy
  关键词匹配；CSV/JSON/JSONL/YAML 元数据；不硬编码示例文件名。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_metadata.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/plan_library.py" --work "$W"
python3 "$SKILL/scripts/apply_library.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/query_library.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/verify_library.py" --input "$I" --work "$W" --output "$O"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
# 需要时：python3 "$SKILL/scripts/rollback.py" --library "$O/library" --output "$O"
```

示例输入 `examples/synthetic_case/`、示例输出 `examples/example_output/`（`case_id=SELF-LIBRARY-01`，
**仅示例**）；复现自检：`python3 scripts/selfcheck.py --work /tmp/library-selfcheck`。

## 好效果

**本地真实执行（合成 9 文件库，非隐藏/正式案例）**：

- `python3 scripts/selfcheck.py --work /tmp/library-selfcheck` → **`RESULT: PASS (55/55 checks)`**。
- 发现：9 文件 = 7 文档 + 元数据表 + 管理笔记；模板 `{first_author}-{year}-{short_title}` 与
  `organize_by=type` 从 task.md 解析；8 个问题解析。
- 元数据：正式版标题/3 位作者/2024/Journal of Sleep Research/DOI `10.5555/sleep.2024.001` 来自
  metadata.csv；预印本 version=preprint + arXiv `2301.00001`；空扫描 `old_scan.txt` 状态 empty 且从
  元数据表恢复标题/作者/年份；管理笔记解析 4 条关系（published_version_of/supplement_to/
  duplicate_of/alias）与别名（publisher_final.pdf、smith2023preprint 等）；重复副本与预印本 sha256 相同。
- 计划/应用：正式版 → `articles/Smith-2024-Rhythmic-Light-Sleep-Onset-Randomized-Crossover.txt`；
  预印本 → `_archive/versions/WF-03/…-preprint.txt`；重复副本 → `_archive/duplicates/…-duplicate.txt`
  （`duplicate_of` 预印本）；补充材料 → `supplements/…`（父族挂接）；空扫描 →
  `_quarantine/articles/Brown-1998-Archived-Sleep-Survey-1998.txt`；元数据/笔记 → `_admin/`。
  9 个最终文件哈希全部一致，journal 9 条，`/input` 未改。
- 幂等/回滚：重跑 `apply_library.py` → `idempotent_noop`，library 哈希不变；对副本运行
  `rollback.py` → 9 个原路径全部恢复、哈希一致、0 冲突。
- 查询：published version of Smith 2023 → canonical F07 + 预印本 F04；DOI 查询 → Kim 综述；
  supplements → F09；duplicates → F08；insomnia 检索 → Kim；alias publisher_final.pdf → F07；
  unreadable/quarantined → F06；list all → 9。
- 门禁/负例：校验 PASS；缺最终文件、最终内容被改、重复最终路径、日志被删（不可逆）、空输入
  （`status=failed` 不编造记录）全部被拒/诚实处理。`result.json` 含 case_id 与全部契约字段；
  产物扩展名 .md/.json/.py/.txt/.csv。

**诚实边界**：隐藏的 3 个固定案例、真实文件与期望目录规则不可见；未在平台运行，**无平台分数**；
合成案例用 TXT 与 0 字节文件模拟扫描件（真实 PDF 的加密/无文本层/损坏判定在本机无 pypdf 时走
内置回退与状态标记，未逐一造真实损坏 PDF 验证）。分类为规则/关键词驱动，复杂主题/自定义 taxonomy
需按 task.md 修正 plan；未做加载/不加载 Skill 的对照分数（由平台产生）。
