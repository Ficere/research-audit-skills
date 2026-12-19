# SUBMISSION — 科研文件智能检索（research-file-semantic-search）

## 好任务

**真实问题**：科研资料散在项目文档、实验记录、仪器导出、投稿版本和扫描件里；同一份材料还带改名副本、修订版和"最终版(1)"。常见检索的失败不是找不到文件，而是：用户要的是**某一段**却返回整篇；换个目录结构就答不出来；给不出页码/章节/版本，引用无法逐字复核；只命中一份就下结论，副本和旧版本被当成多份独立证据；过滤器条件不满足时悄悄放宽；分不清"没入库 / 没权限 / 没文本层 / 真的没写"。

**为什么值得做**：这类结果要进入真实科研流程（交接、复核、审查），必须同时满足三点——问题指向的那一段被找到、定位到的位置就是原文那一段、别人按记录能复核到同一段。本 Skill 把"盘点 → 块级抽取 → 版本/副本归并 → 概念扩展检索 → 硬过滤 → 逐字回链 → 门禁"固化为可复跑流程；平台用 3 个固定案例、基础 Agent vs Skill Agent 对照（含 3 次重复）评效果与增益。

**边界**：不做开放网络文献检索、论文精读/综述写作、存储权限建设；不修改输入文件、不绕过权限/加密；只对"已入库文件里到底写了什么、在哪一段"负责。不适用时可明确拒绝并说明。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` YAML frontmatter；触发条件、12 条不可违反规则、运行契约、Step 0–8 工作流（命令可直接复制）、查询计划/答案计划 schema、过滤语义、异常恢复、效率、限制、文件分工）。读后可由任意 Agent 独立照做。

**文件清单**（21 个文本文件，约 250 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/probe_env.py` | 环境探测（PDF/DOCX/XLSX/PPTX 路线、运行时工具、resources.yaml） |
| `scripts/read_case.py` | 解析 case.json：case_id、`output_contract` 映射、问题、语料、别名/版本说明/逐文件元数据 |
| `scripts/skilllib.py` | 文本规范化、quote 定位映射、分词、哈希、IO、契约映射、操作日志 |
| `scripts/pdflite.py` | 无依赖 PDF 回退：对象/对象流/Flate、页树、ToUnicode CMap、文本行坐标、元数据、批注 |
| `scripts/extract_library.py` | 盘点+多格式抽取→块锚定文本（MD/TXT/CSV/JSON/HTML/XML/PDF/DOCX/XLSX/PPTX）；权限/加密/扫描识别；sidecar 合并；元数据来源与 overrides |
| `scripts/organize_versions.py` | sha256 副本、别名、版本链、作品分组与 canonical、冲突、内容相似度 |
| `scripts/search.py` | 概念扩展、硬过滤、BM25+概念覆盖、块级命中、引文/定位/哈希、过滤审计、放宽预览 |
| `scripts/verify_outputs.py` | 证据/答案门禁 E1–E7（逐字/定位/过滤/独立性/claim 引用与数字） |
| `scripts/compose_outputs.py` | 生成全部交付物并按 `output_contract` 映射；`result.json`；`RESULT` 门禁 |
| `scripts/selfcheck.py` | 合成库端到端自检（正例+7 负例+OCR 恢复） |
| `reference/*.md` | 检索协议、证据/引用规范、元数据与版本规则、异常处置、输出契约、质量清单 |
| `templates/*.json` | query_plan / answer_plan / metadata_overrides / result 模板 |
| `examples/` | 合成文本案例输入与示例输出（**仅示例**，非正式案例答案） |

**关键设计（对应评分点）**：

- **块级定位而非整篇**：每个文件抽成 `block_id` + `section` + `page/printed_page` + 逐字 `quote`（含 `quote_start/end`）；标题块不作证据；报告给出文件路径、版本、页/章节、sha256 与可复算区间。
- **语义检索可复跑**：Agent 把问题写成概念+同义词/缩写/中英变体/库里实际用词（`query_plan.json`）；脚本做英文词形+中文二元组 BM25 + 概念覆盖 + 章节/标题/短语加权；可加 `must_include_all/any` 与 `candidate_blocks`；确定性排序。
- **过滤是硬约束**：`project/year/batch/doc_type/file_type/version/permission/tags/authors/path/...` 逐键判定；缺字段=`field_missing`；`filter_audit` 记录每个被排除文档的原因；`not_found` 给 `filter_blockers`；放宽只出现在 `used_as_answer=false` 的 `relaxation_preview`，门禁禁止把其写进 hits。
- **副本/版本不冒充独立证据**：sha256 副本、显式别名、版本说明（supersedes/replaces/copy/旧版/别名）、文件名版本标记、DOI/标题+作者分组、内容相似度；每个作品一个 canonical，其余 `independent=false` 且 `evidence_group=work_id`；同一段文字跨版本合并到 `also_in`；独立来源按 work 去重。
- **未命中可解释**：区分 `filters_excluded_all_documents`、`no_searchable_text_after_filter`、`no_match_but_unsearchable_documents_exist`、`no_block_matched_query`；通过过滤但无可检索文本的文档列在 `unsearchable_after_filter`。
- **证据门禁**：`verify_outputs.py` 复核 E1 问题覆盖、E2 定位/哈希、E3 引文逐字与偏移、E4 过滤、E5 独立性/canonical、E6 claim 引用与数字支撑/状态一致、E7 独立来源计数；`compose` 不到 `RESULT: PASS` 不算完成。
- **诚实与恢复**：权限 000/加密/损坏/无文本层/不支持格式不崩溃、不编造；`issues.json` + `limitations` + `status` 如实；扫描件可经运行时 `pdf-text-tool`/`ocr-tool`/`pdf-render-tool` 文本写 sidecar 后 `--only` 重抽（保留其他文档），再重跑 organize/search/answer_plan/verify/compose。
- **可复用**：无案例硬编码；仅 Python 3 标准库；`--only` 增量重抽；`metadata_overrides.json` 带来源修正；任何科研文件库/问题集可直接复用。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_library.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/organize_versions.py" --work "$W"
# 读 case.json/task.md + 标题/1–2 个候选文件 → 写 $W/query_plan.json
python3 "$SKILL/scripts/search.py" --work "$W"
# 读 search_results.json 的命中原句 → 写 $W/answer_plan.json（claims 引用 hit_ids）
python3 "$SKILL/scripts/verify_outputs.py" --work "$W"
python3 "$SKILL/scripts/compose_outputs.py" --input "$I" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/input/`、示例输出 `examples/example_output/`（`case_id=EXAMPLE-139745c7`，**仅为示例**）。

## 好效果

**本地真实执行（合成库，非隐藏案例）**：

```bash
python3 scripts/selfcheck.py --work /tmp/selfcheck-139745c7
# => RESULT: PASS (36/36 checks)
```

自造 13 文件库：MD/TXT/CSV/JSON + **PDF（文本层）** + **DOCX**（标题/段落/表格）+ **XLSX**（多列数据）+ **PPTX**（标题/要点）+ 改名副本 + v1/v2 版本链 + `chmod 000` 文件 + 无文本层扫描 PDF + 元数据/别名/版本说明。37 项断言全部通过，覆盖：

- 抽取：docx/xlsx/pptx/pdf 均有块；扫描 PDF → `needs_ocr`；mode-000 → `inaccessible`（不读取、不编造）。
- 版本：副本与 v1/v2 归同一作品；v2 canonical 且独立，v1 `independent=false`，副本 alias；旧版查询（`version=old`）命中 v1 且 `canonical_doc_id=v2`；版本/元数据冲突写入 conflicts。
- 检索+过滤：Q1 命中 Tris/NaCl 与 pH 两段；Q2 命中 DMEM/RPMI；Q3（PRJ-C/2024）`not_found` + `filter_blockers` + 非答案 `relaxation_preview`；Q5 扫描附录在 OCR 前 `needs_review`、sidecar 后 `answered`；Q6 受限协议可检索（`permission=restricted`）、Q7 `permission=readable` 排除它。
- 门禁：正例 `VERIFY: PASS`；**7 个负例**分别被 E3（伪造引文）、E5（旧版标独立）、E6（引用不存在 hit）、E6（claim 数字无支撑）、E1（缺问题结果）、E4（命中违反硬过滤）、E6（无命中却 answered）拒绝；`compose` `RESULT: PASS`；`result.json` 含 case_id + 全部契约字段；输出仅白名单文本扩展名。
- 恢复：`--only` 重抽扫描 PDF 时保留其他文档与 doc_id；恢复后 Q5 重新命中、verify/compose 再次通过。

**示例 vs 不做 Skill 的差别（设计层面，非平台分数）**：基础 Agent 往往只按文件名/关键词返回整篇或整页；本 Skill 给出块级 `block_id/page/section/quote/sha256` 回链、过滤审计、副本/版本独立性、未命中原因分类与 claim 级引用门禁。平台隐藏案例的实际对照分数以平台评测为准，本文件不声称任何平台分数。

**诚实限制**：示例为合成数据；未在目标隐藏案例/目标容器上实跑；语义召回依赖 `query_plan` 的变体与库内实际用词；无嵌入模型；内置 PDF 仅回退级（复杂版式/加密/扫描件需运行时工具 + sidecar）；版本分组依赖说明/元数据/相似度，可能需 overrides 修正；`printed_page` 仅在可识别时提供。详细见 `SKILL.md` 局限与 `REPORT.md`。
