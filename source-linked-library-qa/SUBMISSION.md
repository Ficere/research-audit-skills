# SUBMISSION — 科研资料库的带来源引用问答（source-linked-library-qa）

## 好任务

**真实问题**：科研团队的资料库往往不是一份干净文档：同一份 SOP 有 v1、v2、草稿版和
一个字节相同的旧副本；元数据里写 `current`/`superseded`，行政备注里又写「v2 是现行
权威版、v3 草稿未批准」；别名（SOP、SOP-1、旧项目名）散落在 README 和备注里；还有被
限制访问的 embargo 摘要。科研人员提问时，最大的风险不是「没有回答」，而是**引用错
版本、引用到受限内容、或把库里没有的内容说得像有**。现有 Agent 常见的问题是给出一段
通顺回答，但引用指向的文件/段落/版本对不上，读者无法确认这句话出自哪份资料的哪一版，
也不知道知识库里到底有没有依据。

**为什么值得做**：知识库回答要能进入真实科研流程（审阅、交接、合规），必须满足：每个
关键论断落到**文件 + 版本 + 块/页**并给逐字原文；现行问题只用现行版；旧版/草稿只能作
历史引用并明示；受限文件不得引用；资料库没有依据时敢说「没有」并写清查过什么、缺什么；
换人拿着记录能复跑复核。本 Skill 把「盘点/版本图/别名/重复/权限 → 恢复与索引副本 →
BM25 检索 → 带引用回答 → 逐字与版本门禁 → 组装」固化为可重复流程，平台在固定 3 案例上
比较基础 Agent 与加载本 Skill 的效果与增益。

**边界**：只基于 `/input` 提供的资料库，不联网声称穷尽；不读取或推测受限内容；不补写
缺失资料；隐藏案例与正式白板未在本地运行。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、不适用情形、
运行契约、Step 0–6 可复制命令、版本/引用/缺失判定口径、异常与降级、资源说明）。

**文件清单**（40 个文本文件，约 350 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/probe_env.py` | 环境与提取器可用性（text/docx/pdf/html） |
| `scripts/discover_input.py` | 文件清单、问题、元数据/版本备注文件、不可读项、输出契约 |
| `scripts/inventory_library.py` | 哈希、元数据/别名/行政版本备注合并、版本图（logical groups/current/supersedes/alias_map）、重复组（canonical 选择）、权限与提取问题、状态推断及来源 |
| `scripts/recover_library.py` | 在资料副本上做镜像/分类/去重/别名解析/跳过不可读；`library_ops.json` + `recovered/` 布局；支持可选 `repair_plan.json` |
| `scripts/build_index.py` | 块级索引（文本 `文件#bNNNN`、PDF `文件#pN`），带 doc_id/logical_id/version/version_status/duplicate_of；跳过项有原因 |
| `scripts/search_library.py` | 逐问题 BM25（含 CJK 双字）；当前版问题自动 current-only 过滤；输出 `search_results.json` |
| `scripts/verify_answers.py` | 硬门禁：问题全覆盖、引用 locator 在索引中、quote 逐字子串（≥15 字符）、版本规则（现行问题不得引旧版/草稿除非历史标记）、同题多版本需 `conflict_notes`、输入声明冲突时必须登记、缺失/权限/检索记录、version_basis 解析 |
| `scripts/assemble_outputs.py` | 生成 `qa_report.md` 与全部 JSON，按 output_contract 映射，计算 `status` |
| `scripts/libqa.py` | 文本/HTML/DOCX/PDF 提取、分块、分词、BM25、引用解析、问题现行版启发式（词边界） |
| `scripts/selfcheck.py` | 合成资料库端到端自检 + 12 个负例门禁 |
| `reference/answers_schema.md` | `answers.json` 字段与状态规则 |
| `reference/version_and_citation_rules.md` | 版本状态/优先级、别名、重复、权限、引用与逐字、缺失分级、冲突处置 |
| `reference/quality_checklist.md` | 对照评分维度的自查清单 |
| `templates/answers.template.json` | 可复制模板（占位，不含案例答案） |
| `examples/synthetic_case/` | 合成资料库：7 份 library 文档（v1/v2/v3 草稿/副本/受限/标签模式/README）、行政备注、元数据、case 问题与冲突 |
| `examples/example_output/` | 合成示例输出（含 `example_answers.json`） |
| `examples/README.md` | 示例说明与手动复跑命令 |

**关键设计（针对评分点）**：

- **版本/别名/重复先理清再回答**：元数据状态优先，行政版本备注逐行解析并保留 `#L行`
  定位，文件名只作推断且标 `status_source`；别名解析到 doc_id；相同 sha256 归组并选
  canonical（非 copy/old 命名、状态现行、元数据完备者优先）；`version_graph.json`
  记录 logical groups/current_candidates/supersedes/alias_map/推断状态。
- **现行问题不能引旧版**：`verify_answers.py` 用词边界判断问题是否在问现行版；现行
  问题引用 `superseded/draft/archived` 作为证据会被拒绝，除非标注
  `historical_context=true` 且作为历史上下文；同组存在现行版时引用其他版本也会被拒绝。
- **引用逐字可机检**：每个 claim 必须给出 `locator`（`文件#bNNNN`/`#pN`）与逐字
  `quote`（≥15 字符、空白规范化后是索引块子串）；`answer` 里的数字必须能在引用中找到；
  `citations.json`/`evidence_map.json` 汇总可核对。
- **缺失与权限诚实**：`not_in_library`/`insufficient_evidence`/`unreadable` 必须有
  `looked_for`+`missing` 且 `search_log.json` 有实际检索；受限/不可读文件不进索引、
  不得引用，问题若只能依赖它则点名该文件；`inventory`/`library_ops` 记录跳过原因。
- **冲突与草稿**：同题引用多版本必须写 `conflict_notes`；输入声明 `conflicts` 时
  `answers.conflicts[]` 必填（描述、处置、定位）；草稿/临时数值保留为冲突或明确降级，
  不静默当现行值。
- **恢复/索引操作可复核**：所有整理在 `/app/work/recovered/` 副本上进行（`/input`
  只读），`library_ops.json` 逐条记录 copy/classify/dedupe/alias_resolve/
  skip_unreadable 的目标、结果与证据；支持 `repair_plan.json` 做人工覆盖/排除/补别名。
- **可复用**：无案例硬编码；脚本仅标准库；PDF 用 `pdftotext`/`pypdf`，DOCX 用标准库
  `zipfile`；提取器缺失时明确报错而不静默。

**最小调用示例**（合成，非正式案例）：

```bash
I=$PWD/examples/synthetic_case; W=/tmp/libqa-demo; O=$W/output
mkdir -p "$W" "$O"
python3 scripts/probe_env.py --work "$W" --input "$I"
python3 scripts/discover_input.py --work "$W" --input "$I"
python3 scripts/inventory_library.py --work "$W" --input "$I"
python3 scripts/recover_library.py --work "$W" --input "$I"
python3 scripts/build_index.py --work "$W" --input "$I"
python3 scripts/search_library.py --work "$W" --input "$I"
# 读 search_results.json / index.json → 写 $W/answers.json
python3 scripts/verify_answers.py --work "$W" --input "$I"
python3 scripts/assemble_outputs.py --work "$W" --input "$I" --output "$O"
```

示例输入 `examples/synthetic_case/`、示例输出 `examples/example_output/`
（`case_id=SYN-LIBQA-01`，**仅为示例**）；一键自检：
`python3 scripts/selfcheck.py --work /tmp/libqa-selfcheck`。

**适用条件**：资料库文件为可提取文本（md/txt/csv/json/html/yaml）、PDF 或 DOCX；
元数据为 JSON/CSV，版本备注为文本文件；问题在 `case.json`（`questions`/`queries`/
`search_questions`）或由 Agent 从 task.md 提取后手工加进 `search_plan.json`。PDF 需要
运行时 `pdftotext` 或 `pypdf`；扫描件需 OCR（提取失败会明确列入 skipped/missing）。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 outputs/scripts/selfcheck.py --work work/selfcheck` →
   **`RESULT: PASS (66/66 checks)`**：
   - 盘点：11 个文件 = 7 文档 + 1 版本备注 + 1 元数据 + 2 control；v1 `superseded`、
     v2 `current`、v3 `draft`、embargo `restricted`（unreadable）；1 个重复组，canonical
     为 `screening_protocol_v2.md`，`old_copy_protocol_v2.md` 标 `duplicate_of`；
     SOP-1 别名解析到 D02；supersedes 边 v2→v1；
   - 恢复：operations 覆盖 `copy_mirror`/`classify`/`dedupe`/`alias_resolve`/
     `skip_unreadable`；`recovered/current/screening_protocol/screening_protocol_v2.md`
     与 `recovered/duplicates/.../old_copy_protocol_v2.md` 存在；受限文件未进 current；
   - 索引/检索：30 块、7 文档入索引、1 篇跳过（embargo），索引中没有 embargo 块；
     Q1/Q5 自动 current-only、Q2 历史问题不过滤；Q1 Top-3 均现行版；
   - 回答与门禁：5 问 3 answered（Q1 现行 v2 阈值 0.70 + 证据合成委员会；Q2 历史 v1
     阈值 0.60 + literature review lead；Q5 v2 现行 + v3 草稿未批准且标历史）/ 1
     `not_in_library`（Q3 数据管家与保留期，带 `looked_for`/`missing`）/ 1
     `unreadable`（Q4 点名 embargo_summary.md）；8 条引用全部通过逐字与索引校验；
     `conflicts` 登记 v2 0.70 vs v3 草稿 0.80；`verify_answers.py` PASS；
   - 组装：`result.json` `status=partial`，8 个 `output_contract` 字段全部映射；
     `inventory.json` 11 文档 + 1 个不可读 issue；报告中不含 embargo 内容（未把受限内容
     写入回答或报告）；
   - 负例门禁（每个都被拒绝）：删掉 Q3 回答 → `questions without an answer`；改伪造
     quote → `not a verbatim substring`；Q1 改引被替代的 v1 → `current-version question
     cites superseded`；`looked_for` 为空 → `requires looked_for`；`missing` 为空 →
     `requires missing`；unreadable 回答不点名文件 → `must name the unreadable`；Q5 删
     `conflict_notes` → `without conflict_notes`；删 `conflicts` → `answers.conflicts is
     empty`；locator 指向不存在文件 → `locator not found in index`；quote 过短 →
     `quote too short`；claim 无引用 → `claim without citation`；version_basis locator
     坏 → `does not resolve`。
2. **确定性**：同一输入重复执行盘点/索引/校验结果一致；`recovered/` 每次重建，不累积
   旧文件；`/input` 未被修改（所有复制/分类在 `/app/work/recovered/`）。
3. **版本与权限**：草稿 v3 的 0.80 阈值保留在版本图与冲突登记中，但现行回答用 v2 0.70；
   受限 embargo 文件不进索引，相关问题只登记不可读，不输出其内容。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数。
- 未做本地「基础 Agent vs Skill Agent」公平对照——该对照由平台在固定案例 × 3 次重复上
  产生；本包提供可复跑流程、合成自检与可复算的证据链。
- 隐藏案例的资料库/元数据 schema 未知：`inventory_library.py` 尽力识别 documents/files
  列表与常见字段；字段名不同时需读 `library_inventory.json`/`materials` 人工映射并保留
  来源；仅文件名推断的版本状态必须核实。
- 本地环境无 `pdftotext`/`pypdf`，PDF 提取只在运行时工具可用时工作；DOCX 用标准库
  `zipfile` 实测未在合成案例覆盖（合成案例为文本/CSV/JSON）。
- 检索是 BM25 关键词检索（含中文双字），不含语义向量/重排；同义改写或跨语言查询可能
  漏召回；Agent 可看 `search_results.json` 后用 `--query` 追加查询并写进 `looked_for`。
- 受限文件的「权限」由元数据声明或文件系统权限判断；若运行时以高权限用户读取，元数据
  `restricted` 仍会阻止索引（保护语义），但 OS 层权限可能无法本地复现。
