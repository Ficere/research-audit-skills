# 输入 / 输出契约（开题报告与研究计划书）

## 运行时位置

| 路径 | 内容 |
|---|---|
| `/input/case.json` | `case_id`、任务说明、`output_contract`、可能的 source 元信息 |
| `/input/task.md` | 案例任务（完整读） |
| `/input/**` | 材料：课题指南/申报要求、前期数据、文献、组内讨论、数据/样本清单（md/txt/docx/pdf/csv） |
| `/input/artifacts/*workorder*.json` | 若存在，`read_case.py` 读取并记录（`workorder_path`/`workorder`），其契约在 case 未给时兜底 |
| `/app/work` | 中间产物：`proposal.json`、`extracted_proposal.json`、`validation_report.json`、`render_report.json`… |
| `/app/output` | 最终交付 |
| `/skills/weekly-skill` | 本 Skill 挂载点 |

## 契约形态

**A. 字段 → 说明**（本族常见）：

```json
{"output_contract": {
  "case_id": "原样保留",
  "deliverable": "可编辑的目标文稿/结构化产物",
  "preserved_facts": "数字、条件、术语和来源不可凭空改变",
  "evidence_map": "关键论断到来源定位的映射",
  "change_log": "修改动作、原因、人工确认项和未解决问题"
}}
```

`core.parse_contract` 判定：字符串像文件名（有已知扩展名且无空格/中文）→ 文件交付；
否则 → 结果字段（说明写入 `contract.json.result_fields`）。

**B. 字段 → 文件路径**：如 `{"deliverable": {"value": "proposal.md", ...}}`。
`finalize.py` 把 `proposal.md`/`proposal.docx`/`preview.png`/`proposal.pdf` 复制成要求
文件名并回填。

## result.json 字段填充

| 字段 | 值 |
|---|---|
| `case_id` / `status` | 保留输入；`completed` / `partial` |
| `deliverable` | `proposal.md`（可编辑 Markdown 文稿；另给 `editable_document: "proposal.docx"`） |
| `preserved_facts` | 列表：含 `citation`/`source_data` 证据的论断（`claim_id`/`text`/`evidence`/`confidence`） |
| `evidence_map` | 对象：`claims`（论断→证据→引用/源数据）、`citations`、`citation_usage`；同样写成 `evidence_map.json` |
| `change_log` | 列表：`proposal.change_log` + 4 条系统动作（extract/validate/render/finalize，含 reason）；写成 `change_log.json` |
| `sources` / `exceptions` / `files` / `absolute_paths` | 来源行列表；不确定性+限制+门禁问题；文件 bytes+sha256；绝对路径 |
| 其他字段 | `deliverable`/`preserved_facts`/`evidence_map`/`change_log`/`sources`/`files` 按语义映射；未知字段写 `null` 并列 `unmapped_result_fields` |

## 交付文件

| 文件 | 说明 |
|---|---|
| `proposal.md` | **可编辑目标文稿**：编号章节（摘要 + 1 研究背景、2 问题、3 目标、4 技术路线、5 阶段计划、6 预算、7 风险、8 预期成果、9 证据与引用、10 不确定性、11 修改记录），表格 + `[K…]`/`[C…]` 标记 |
| `proposal.docx` | **可编辑 Word**：Heading 1/2、段落、List Bullet、Table Grid；可继续在 Word 编辑；核心属性 title/subject/comments |
| `preview.png`（+ `preview_p2.png`…） | 真实排版预览页（A4 比例 1654×2339，Pillow 绘制，页脚页码） |
| `proposal.pdf` | 有 LibreOffice 时 docx→pdf（文字可选）；否则页面图 PDF（多页，可打印） |
| `evidence_map.json` | 论断→证据→引用/源数据的机器可读映射与引用使用表 |
| `change_log.json` | 修改动作/原因/人工确认/系统动作 |
| `changes.md` | 来源与修改记录：约束与可行性、七要素覆盖、论断证据表、引用列表、交付/导出检查、校验结果、不确定性、修改记录 |
| `result.json` | 契约全部字段 + `proposal`（约束/计数/预算）+ `checks` + `files` sha256 |

## 文内证据标记

- `[K1]`…：对应 `claims` 的论断 id（在 background/questions/objectives 的 `claims` 里引用）。
- `[C1]`…：对应 `citations` 的引用 id（在 `claims[].evidence` 里 type=citation 引用）。
- 源数据：`源数据 prelim_data.md#L3："log2FC=1.8（p=0.004）"`（在 claims 的 evidence 中
  `type=source_data`）。
- 假设/判断：`假设：…` / `判断：…`（`type=assumption/judgment` + `why`）。

## 引用与来源格式

- 材料引用：`文件相对 /input 的路径#L行号`（`guidelines.md#L4`、`prelim_data.md#L3`）。
- 文献引用：`citations[].ref`（作者/年份/venue/DOI/URL）必须来自材料；`source` 指向材料行。
- 未核验（`verified: false`）→ 校验警告 + 进 `uncertainties` + `changes.md` 标注。
