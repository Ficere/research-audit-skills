# Word 原稿读取与候选提取

## 1. 输入布局（运行时）

```
/input/case.json            # case_id、material{path,sha256,filename}、candidate_groups、output_contract…
/input/task.md              # 任务说明
/input/materials/*.docx     # 带黄色高亮锚点、原生批注、作者范围/锁定要求的原稿
/input/common/*             # 共用任务说明/输出要求（若随包提供）
```

`case.json` 的 `material.path` 通常相对 `case.json` 或 `/input`；`material.sha256` 可用于核对。
`candidate_groups` 是权威的分组映射：同段多个序数（如“其一，”“其二，”）对应**一个**候选 id。

## 2. 处理步骤

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/read_docx.py" --docx "<material path>" --out "$W/document.json" --text-out "$W/document.txt"
python3 "$SKILL/scripts/scan_scope.py" --work "$W"
python3 "$SKILL/scripts/extract_candidates.py" --work "$W"
```

`discover_input.py` 会写出 `work/input_manifest.json`，其中 `material.resolved` 是解析到的
docx 路径；之后命令直接用它即可（若不确定，先 `cat work/input_manifest.json`）。

产出：

| 文件 | 内容 |
|---|---|
| `work/document.json` | 全部块（段落/表格单元）、样式与标题标记、高亮片段、批注锚点、原生批注、页眉页脚 |
| `work/document.txt` | 可读全文：`[¶n]` 段号；`<HIGHLIGHT>``<COMMENT>` 标记；底部 COMMENTS 列表 |
| `work/scope.json` | 原稿中涉及编辑范围/锁定/修改限制的原文语句（含段号与相邻块） |
| `work/candidates.json` | 候选清单 + 逐候选上下文（锚点、整段、所在句、相邻句/段、小节标题、批注、形式提示、范围证据、分组信息） |
| `work/candidates.md` | 供阅读的候选上下文卡片（与上面同源，便于模型逐条判断） |

## 3. 候选是如何确定的

按以下证据合并（同一 id 合并，来源记录在 `sources`）：

1. `case.json` 的 `candidate_groups`（组 id + 成员 + 段落锚点）；
2. `case.json` 里可能的候选清单字段（`candidates` / `candidate_list` / `script_candidates`…）；
3. 原生批注中出现候选 id（如 `C01-3 形式特征：…`）且批注锚定的高亮跨度；
4. 原稿中的候选清单表格（编号 | 候选表达 | 触发特征）或编号开头的列表行；
5. 黄色高亮片段（无 id 时按批注、锚点文本、文档顺序对齐到清单编号）；
6. 若完全没有清单：按高亮出现顺序编号 `{case_id}-1…`（在 warnings 记录）。

候选 id 排序按自然顺序（`C01-1, C01-2, …`）。被分组的序数高亮**不会**再单独成为候选；
`unassigned_highlights` 列出没有映射到任何候选 id 的高亮片段，需人工查看。

## 4. 需要人工介入的情形

### 4.1 候选数/锚点异常

- `candidates.md` 顶部 warning 提示“anchor not located”或“did not map to candidate ids”；
- 某候选的 `anchor_status != "located"`，或 `quote` 与原文对不上；
- 组候选的 `members` 在段内找不到。

处理：读 `work/document.txt` 找到原文，写 `work/manual_candidates.json` 覆盖/补充，然后重跑
`extract_candidates.py`：

```json
[
  {"id": "C01-3", "quote": "原文逐字片段", "paragraph_index": 12},
  {"id": "C01-8", "quote": "其一，……其三，……", "paragraph_index": 20,
   "members": ["其一，", "其二，", "其三，"]}
]
```

（`quote` 必须是 `document.txt` 中的逐字原文；`paragraph_index` 是 `[¶n]` 的 n。）

### 4.2 文档不是 docx 或解析失败

- 若材料是 `.txt`/`.md`/`.json`：直接读取文件；仍按 `case.json` 的 `candidate_groups` 与
  原文高亮/标记建立候选，可手写 `manual_candidates.json`。
- 若 `.docx` 是扫描件/图片：该管线只读文本层；在 `uncertainties` 写明无法读取，状态置
  `无法判断` 或 `部分完成`，不得编造原文。
- 若原稿高亮不是黄色（例如绿色/加粗/批注锚点）：`extract_candidates.py` 默认接受所有
  highlight 颜色；`--yellow-only` 只保留黄色。批注锚定的片段也会被识别为候选来源。

### 4.3 作者范围/锁定

`scan_scope.py` 只**汇总原文语句**，不替你解释。必须：
- 读 `scope.json` 的 statements 和 `lock_marker_paragraphs`；
- 对每个候选看 `nearby_scope_statements` 与 `lock_marker`；
- 锁定段落/范围外候选判 `应保留`，`handling` 写“保留原文，不改；不在作者编辑范围内/
  该段有【锁定】标记”，`scope_note` 记明依据；
- 范围表述有歧义时按保守原则（不改）处理，并把歧义写入 `uncertainties`。

## 5. 提取器能力与限制

- 仅 Python 标准库（`zipfile` + `xml.etree`），不依赖 python-docx 或外部程序。
- 读取：正文段落、表格单元、标题样式（Heading/标题/outlineLvl）、黄色及其他高亮、
  字符底纹（yellowish fill）、原生批注（`word/comments.xml`）及锚点、页眉页脚、核心属性。
- 不读取：图片/文本框里的文字、脚注/尾注、修订删除文字（`w:del` 有意忽略）、
  批注中的格式（只取纯文本）。
- 若原稿有 `w:trackChanges` 修订插入（`w:ins`），插入文字会作为正文读取。
- 文本偏移以 block 的 `text` 为准（`quote` 可直接在该段文本中定位）。

## 6. 与输出契约的关系

`case.json` 的 `output_contract`（若存在）由 `discover_input.py` 映射为“字段 → 文件名”；
`assemble_output.py` 在写出标准文件后按契约补写对应文件，并把映射写入
`result.json["output_contract_map"]`。若契约里出现未预料的字段名，脚本会生成一个包含
judgments/计数/状态的 JSON（或 `.md` 时复制报告），仍需在 `result.json` 中保留逐候选判断。
