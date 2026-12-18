---
name: thesis-longform-revision-workbench
description: 学位论文与长文档的可控改稿工作台。读取输入稿件（Markdown/TXT/DOCX/PDF/LaTeX）和工作单，按段落 ID 定位目标段落，生成有原文精确引文支撑的编辑批注，逐条 propose/accept/reject，保留每步版本快照并可审计地回退与重放，交付可编辑稿件、来源映射、改动日志和真实 HTML 预览。适用于：学位论文/长文档章节规划与修改、跨章节术语与引用一致性核查、导师或评审意见逐条落实、版本对比/回滚/重放、source-grounded editorial annotation、thesis and long-form academic writing revision。
---

# 学位论文与长文档：可控改稿工作台

把「给定稿件 + 组织方写明清点的修改工作单」变成**可继续编辑、可逐条核对、可回退**
的改稿结果。核心做法不是让模型重写全文，而是：

1. 把原稿解析成带稳定段落 ID 的块模型（original 字节保持不变）；
2. 按 `organizer_edit_workorder.target_ids` 找到目标段落，读完目标章节与相关上下文；
3. 为每个目标写一条**有原文精确引文支撑**的编辑批注（editorial annotation）；
4. 用本地 CLI 逐条 propose → accept / reject → compare → rollback / reapply，
   每次操作都落版本快照；非法操作有明确错误码且状态不变；
5. 交付：可编辑修订稿 + 原稿 + 证据映射 + 改动日志 + 版本差异 + HTML 预览 +
   含 `case_id` 与全部 `output_contract` 字段的 `result.json`。

## 何时使用

触发示例：
- 「按这份 work order 修改学位论文的两处段落」「给 C01-P002 / C01-P057 加编辑批注」
- 「长文档跨章节术语/符号/引用对不上，帮我核查并给出可回溯的修改」
- 「逐条落实导师意见，改完要能看出改了什么、为什么改、能回滚」
- 「对比两个稿本版本，回滚上一次修改后重新应用」
- English: "revise the supplied thesis chapters with source-grounded editorial annotations",
  "propose/accept/reject changes with version history and rollback", "long-form manuscript consistency audit".

不要用的情况：需要**新写一篇完整论文/综述**（本 Skill 是受控改稿，不是代写）；
需要**新增实验或补造数据**；只做文献检索/引用格式转换而不动稿件；原稿是扫描 PDF 且
当前环境无法 OCR 时（只能如实报告无法读源，不得凭标题补写内容）。

## 不变量（任何一步都不能破）

1. **原稿文字零改动**：所有原始段落、标题、表格、公式、引用、章节编号按原文保留；
   只允许在允许的目标块后面**追加**带显著标记的编辑批注块（`Editorial annotation · CHG-xxx · not part of the original source`）。
2. **只在工作单范围内改**：只对 `target_ids` 指向的段落加批注；不在非目标块写批注，
   不删除、不改写任何「未被要求修改」的块。
3. **每条批注都要有精确引文**：`evidence` 中的 `quote` 必须是输入稿件某个块中的
   **连续原文子串**（允许空白/Unicode 规范化）；引不到原文就写进 `uncertainties.json`，
   不能编造引文。
4. **区分原文与批注**：批注是新增的编辑意见（科学条件、限制、可追溯澄清），必须标注
   「not part of the original source」，不能伪装成作者原文，也不能悄无声息纠正术语/单位。
5. **不新增材料外事实**：不补造实验、数字、文献或结论；材料没写的写「not reported」。
6. **改完留痕**：每次 accept/reject/rollback/reapply 都产生新版本；旧版本、被拒稿件和
   错误操作回执都保留，可审计。
7. **交付真实产物**：写真实文件到 `/app/output`，不交「修改建议」代替稿件；不交预置答案。

## 运行契约（以 `/input/case.json` 和 `/input/task.md` 为准）

- 输入：`/input/case.json`、`/input/task.md`、组织方材料（稿件 `*.md/.txt/.docx/.pdf/.tex`、
  工作单 `organizer_edit_workorder.json` 或 case.json 内嵌的 `organizer_edit_workorder`）。
- 输出：`/app/output/` 下的 `result.json`（必须含 `case_id` 和 `output_contract` 每个字段）
  及配套稿件/映射/日志/预览文件。
- 工作目录：`/app/work`（解析、审计、版本快照、证据都放这里）。
- Skill 目录：`/skills/weekly-skill`。脚本仅依赖 Python 3 标准库；有 `pdftotext` 等外部
  工具时自动使用。
- 预算：64 次模型请求 / 900 秒 / 每次回复 16384 tokens。**先跑通链路、尽早落盘**：
  导入 → 至少一条批注 accept → finalize（可为 partial）→ 再迭代完善。

## 工作流（按顺序执行，时间紧时先做 Step 0–2、Step 5 保底）

所有命令里的 `$SKILL=/skills/weekly-skill`、`$W=/app/work`、`$O=/app/output`、
`$IN=/input`。脚本在 `$SKILL/scripts/`。

### Step 0 — 侦察环境（~10 秒）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; IN=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
```

记下 `pdftotext` / Python 模块可用性。PDF 无文本层（扫描件）时不要硬编内容：先试运行时
OCR 工具；仍无文字就如实把该文件写入限制并交付 partial（见「异常与降级」）。

### Step 1 — 读题、读输入、找稿件与目标

```bash
python3 "$SKILL/scripts/read_case.py" --input "$IN" --work "$W"
```

产出 `$W/case_facts.json`（case_id、output_contract 键、workorder、target_ids）、
`$W/source_index.json`、`$W/target_scan.json`。**必须完整读 `/input/task.md` 和
`organizer_edit_workorder`**（实际修改目标、操作要求、边界都在里面），并核对
`manuscript_files` 是否找对；找错或没找到时用 `--manuscripts` 指定相对/绝对路径。

### Step 2 — 导入为新工作区（receipt + v001）

```bash
python3 "$SKILL/scripts/revision.py" import --input "$IN" --work "$W"
```

- 成功会打印 `IMPORT {...}` 并写 `$W/revision/import_receipt.json`。
- 若 `unresolved` 非空：打开 `$W/case_facts.json` 和 `$W/audit_report.md`（下一步生成）
  人工确认 target_id ↔ block_id，写 `$W/target_map.json` 为 `{"C01-P002": "P0002", ...}`，
  再 `import --reset --target-map "$W/target_map.json"`。**不要**猜一个编号硬写批注。
- 了解块模型：`$W/revision/manuscript.json`（`id/kind/text/section/order` 等）。

### Step 3 — 读目标段落与上下文，做一致性审计

```bash
python3 "$SKILL/scripts/audit.py" --work "$W" --out "$W/audit_report.md" --json "$W/audit.json"
```

产出目标段落的完整原文、相邻块、相关块、数字/引用/图表编号清单，以及候选问题
（术语拼写变体、复合词连字符、重复定义、近似重复段落、引用编号缺口、跨引用清单、
同一术语不同数值等）。**审计是提示不是结论**：必须回到目标段落和 `related_blocks`
原文核对科学条件、限制、术语和引用；必要时用 `read` 读原文件理解上下文。

在这一步决定每个目标写什么：
- 优先解释**科学条件/限制**（如样本量、批次、温度/湿度、单一材料、盲法、未测指标、
  测量不确定度、适用范围）；
- 或做**可追溯澄清**（某个数字与上下文/对照组的关系、图表引用、术语在全稿中的用法）；
- 或指出**源内冲突/未报告项**并明确标注待人工确认；
- 每条批注 2–5 句、与稿件同语言、具体到原文，不写「建议进一步研究」这类空话。

把「材料不足/冲突/需要人工确认」写进 `$W/uncertainties.json`（JSON 列表，字符串或
`{type, detail, note}` 对象）。finalize 会把它并入交付物和 `result.json`。

### Step 4 — 逐条提出、逐条裁决

写批注文本到 `$W/ann_<target>.txt`（或 `--text`）；证据用 `--evidence "BLOCK_ID::精确原文"`，
可多次传，也可 `--evidence-file` 传 JSON 列表 `[{"block_id": "...", "quote": "..."}]`。
引文必须从目标块或相关块**逐字复制**（大小写、标点保持原样；不要用省略号拼接）。

```bash
# 提出（每个目标最多一条 open/accepted 批注；重复提出会 E_TARGET_BUSY）
python3 "$SKILL/scripts/revision.py" propose --work "$W" --target C01-P002 \
  --text-file "$W/ann_C01-P002.txt" \
  --rationale "说明该结果仅适用于本批次/固定温度条件，并把它与同段对照值绑定" \
  --evidence "C01-P002::<从目标块逐字复制的引文>" \
  --evidence "C01-P002::<第二条引文>"

# 逐条裁决（作者/评审身份填 --by）
python3 "$SKILL/scripts/revision.py" accept --work "$W" --id CHG-001 --by author
python3 "$SKILL/scripts/revision.py" reject --work "$W" --id CHG-002 --by author --reason "与限制段重复，改到 C01-P057"

# 版本对比（自动写 diff）
python3 "$SKILL/scripts/revision.py" compare --work "$W" --from v001 --to v003 \
  --out "$W/compare.md" --json-out "$W/compare.json"
```

**关键要求（评分点）**：至少对**每个 target** 完成一次 propose → accept/reject 的真实
裁决记录；被拒的批注保留在日志里但不进修订稿。若某目标第一版批注被拒，再在目标上提出
新批注（`CHG-003`）并 accept——不要改写已拒绝批注的文字来「绕过」裁决。

### Step 5 — 版本回退与重放（真实执行，不只是文字描述）

```bash
# 回到某个旧版本：生成新版本号，旧版本与历史全部保留
python3 "$SKILL/scripts/revision.py" rollback --work "$W" --to v003 --reason "复核后重新裁决"
python3 "$SKILL/scripts/revision.py" status --work "$W" --json
# 重新应用（状态必须为 proposed）
python3 "$SKILL/scripts/revision.py" reapply --work "$W" --id CHG-001 --by author
```

回退后该版本中被拒的 change 会重新变为 proposed（或被回退到更早状态），按评审结论
重新 accept 或 reject 即可。`versions` 永久保留，不删除任何旧版本。

### Step 6 — 受控非法操作回执（证明状态不变）

```bash
python3 "$SKILL/scripts/revision.py" fault-demo --work "$W"
```

它会故意执行未知 change、未知版本回滚、未知目标、未验证引文等非法操作，记录错误码
与操作前后 `state.json` 哈希，写入 `$W/revision/fault_receipts.json`。要求
`all_state_unchanged: true`。若某条非法操作意外成功，先 `status`/`verify` 查明再继续，
不要掩盖。

### Step 7 — 交付门禁与预览

```bash
python3 "$SKILL/scripts/revision.py" verify --work "$W"
python3 "$SKILL/scripts/finalize.py" --work "$W" --input "$IN" --out "$O" --strict
```

- 必须 `verify ok` 且 `finalize` 返回 `status: "ok"`（所有 target 有 accepted 批注）。
  时间不够时先不加 `--strict` 落盘 partial 版本，再迭代到 ok。
- `finalize` 输出（全文本）：`original_manuscript.md`、`revised_manuscript.md`、
  `evidence_map.json`、`change_log.json`、`preserved_facts.json`、`version_diff.json`、
  `uncertainties.json`、`export_preview.html`、`deliverable_manifest.json`、`result.json`。
- 能看图/浏览器就用工具打开 `export_preview.html` 检查：标题、目标段落原文、批注高亮、
  证据引文、未确认项是否都在；也可 `--pdf` 在装有 weasyprint/pandoc 时导出 PDF（没有就
  保留 HTML，并在 `uncertainties.json` 说明）。
- 再跑一次 `finalize` 应产出字节一致的文本（确定性）。

## 生成编辑批注的规则（实际效果 40 分的核心）

- **具体、有依据**：每句都能落到原文某块/某引文；引文用 `evidence` 结构化挂接。
- **优先科学内容**：条件、限制、范围、对照、未报告项、源内冲突，比泛泛的写作建议得分高。
- **不改写原文**：即使发现术语拼写不一致（如 modelling/modeling）或单位可疑，也只写
  批注说明「源中同时出现 X/Y，需作者确认统一口径」，不要静默替换。
- **区分层次**：用 `editorial_annotation` 类型；批注正文可写「This paragraph reports ...；
  it does not ...；the claim should be read with ...」。不要把批注写成新的实验结果。
- **与工作单语言一致**：英文稿件用英文批注，中文稿件用中文批注。
- **禁止**：占位符（TODO/TBD）、空泛建议、编造引文/页码/文献、重复同一目标已有批注、
  超出工作单 target 的批注。

## 输出契约

`/app/output/result.json` 顶层必须保留：
- `case_id`（与输入原样一致）；
- `output_contract` 的**每个键**（常见：`deliverable`、`preserved_facts`、`evidence_map`、
  `change_log`；未知键会从 `$W/contract_extra.json` 取，或映射到对应交付物并指向
  `deliverable_manifest.json`）。不要删除或改名契约键。
- 额外字段：`status`（`ok`/`partial`）、`version`、`summary`、`uncertainties`、`files`。

字段语义：
| 字段 | 内容 | 可回溯文件 |
|---|---|---|
| `deliverable` | 可编辑修订稿路径/格式/原稿/预览、已接受批注数 | `revised_manuscript.md` |
| `preserved_facts` | 原稿块数、被改动块数=0、目标段数字/引用/图表编号 | `preserved_facts.json` |
| `evidence_map` | 每条已接受批注 → 目标块 + 精确引文 + 验证状态 | `evidence_map.json` |
| `change_log` | 所有 change 的提出/裁决/原因/版本/回执 | `change_log.json` |

`import_receipt.json`、`fault_receipts.json` 在 `$W/revision/`，内容摘要已并入
`change_log.json.receipts`，交付时可一并复制到 `/app/output/workflow_receipts.json`（可选）。

## 异常与降级

| 情况 | 识别 | 处置 |
|---|---|---|
| 稿件找不到 | `read_case` 的 `manuscript_files=[]` | 读 `source_index.json`，用 `import --manuscripts` 指定；仍无则 `status=partial` 并在 uncertainties 说明 |
| 目标 ID 未匹配 | `IMPORT` 的 `unresolved` 非空 | 读 `audit_report.md`/原稿，人工写 `target_map.json`，`import --reset --target-map` |
| 引文不精确 | `E_EVIDENCE_QUOTE_NOT_FOUND` | 重新从块原文逐字复制（注意大小写、上下标、连字符、°C）；不要修改引文去「凑」 |
| 批注太短/占位符 | `E_ANNOTATION_TOO_SHORT` / `E_PLACEHOLDER_TEXT` | 写成 2–5 句实质内容，说明条件/限制/澄清 |
| 目标已有 open/accepted | `E_TARGET_BUSY` | 先 reject 或 rollback 旧批注，再对新内容 propose；或复用已有批注 |
| 重复/非法裁决 | `E_INVALID_STATE` | 用 `status --json` 看状态；需要重开就 rollback 到某 proposed 版本 |
| 版本不存在/无变化 | `E_VERSION_NOT_FOUND` / `E_ROLLBACK_NOOP` | 从 `versions` 列表选旧版本；不要回滚到当前版本 |
| PDF 无文本层 | `source_index.json` 的 `no_text_layer=true` | 试运行时 OCR（pdf-render/ocr 工具）；无 OCR 则如实 partial，不猜内容 |
| DOCX 结构特殊 | `extract_document` 得到空/异常文本 | 试 unzip 读 `word/document.xml`；或让运行时 office 工具转文本；仍失败则 partial |
| 环境无 pandoc/weasyprint | `probe_env` | 保留 `export_preview.html`；`--pdf` 自动跳过并写明 |
| 材料不足/冲突/需确认 | audit 或阅读发现 | 写 `$W/uncertainties.json`；必要时用批注标出，不静默修正 |

所有 CLI 错误统一打印 `{"ok": false, "error": {"code": "...", "message": "..."}}` 并以
exit code 2 退出；校验失败不会写入或修改任何状态文件（可用 `fault-demo` 验证）。

## 环境与资源

- Python 3（标准库）；`pdftotext` / PyMuPDF / pypdf / pdfplumber 任一可读 PDF；DOCX 用
  `zipfile` + XML；不需要网络、不需要 Node、不需要 `python-docx`。
- 运行时可用 `pdf-text-tool`、`pdf-render-tool`、`ocr-tool`、`office-renderer`、
  `latex-compiler`、`browser-automation`（见 `environment/resources.yaml`）：PDF 文本优先
  用它们，预览可用浏览器看 HTML。
- 资源限制：≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB；本包约 150KB，纯文本。

## 交付前自查

- [ ] `revision.py verify` 返回 `ok: true`；`finalize` 返回 `status: "ok"`（或 partial 已写明原因）
- [ ] 每个 target 都有 accepted 批注或明确的未完成说明
- [ ] `revised_manuscript.md` 中每个原文块文字仍在，批注带 `Editorial annotation` 标记且未混入原文
- [ ] `original_manuscript.md` 与 v001 一致；`preserved_facts.json` 的 `blocks_mutated=0`
- [ ] `evidence_map.json` 的 `all_quotes_verified=true`，每条引文能对上块
- [ ] `change_log.json` 有 propose/accept/reject、rollback、reapply 与 fault receipts
- [ ] `export_preview.html` 可打开，能看到目标段落、批注、引文和未确认项
- [ ] `result.json` 含 `case_id` 与全部 `output_contract` 键；无二进制文件混入输出包

## 常见坑

- 把「没写」当成「满足」：材料没报告的样本量/单位/统计功效必须写未报告，不能补。
- 引文用改写字：`evidence` 只认原文子串；改一个字就 `E_EVIDENCE_QUOTE_NOT_FOUND`。
- 先大量写批注再一次性 accept：每个 target 同一时间只能有一条 open 批注；逐条来。
- 回滚到 v001 会把所有 change 清空（包括已提出的）；要重放就回滚到「目标已 proposed」
  的版本（如 v003），再 `reapply`/`accept`。
- 只在正文里说「我回滚了」而不产生新版本：评审看 `change_log.json.versions`。
- 交付包含 `.png/.pdf` 等二进制时平台预检可能拒收 Skill 资源；Skill 包本身只放文本
  （示例输出也不含二进制），运行时预览用 HTML。
