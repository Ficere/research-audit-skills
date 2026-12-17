# Word 输入怎么读：编号目标、高亮、批注、锁定文本与上下文

## `extract_case.py` 的解析结果（`work/doc.json` / `work/doc.txt`）

- **段落**：按 Word 正文顺序编号 `[pNNN]`（含标题、编辑要求段、正文段）。`doc.txt` 每行：
  `[p012] (E03) 段落文本  <<highlight: '高亮片段'>>`；批注另起一行 `[comment id] …`。
- **目标**：`targets[]`：`target_id`（E01–E08）、`paragraph_id`、`text`（整段含 E## 标签）、
  `highlights`（黄色高亮片段）、`comments`。识别规则：段首 `E01`/`E01：`/`E01.` 等标签；
  若标签缺失，则用带黄色高亮的段落按顺序推断（`label_inferred=true`，需人工核对）。
- **编辑要求段**：`instructions_paragraphs`（非目标段落里的说明/委托），和在 `case.json`
  中的任务字段（`task`、`instructions`、`targets`、`edit_requirements`、`author_request` 等）
  一起读。
- **表格**：`tables[]` 单元格文本（若目标数据/参数在表格里，对照时以表为准）。
- **来源**：`source.file` / `source.sha256`（原稿哈希，写入 `evidence`/报告）。

## 读取要点

1. **范围**：只改 `doc.json.targets` 里的编号段；未编号段落只读（理解上下文、指代、比较对象、
   时态与研究状态），不要在输出里改写它们。
2. **黄色高亮**：定位需要处理的具体表达（套话/拔高/重复），不是“只能改高亮那几个词”；
   可在该段内调整衔接、重排句内信息，但不得越出该段或改其他段。
3. **标签**：替换稿保留段首 `E##` 标签（校验器会检查）；若原段无标签（`label_inferred`），
   按 `target_id` 保留/补上编号以便评审对应。
4. **锁定文本**：Word/case.json 中标注为锁定/必须保留的短语（`locked`/`锁定`/`must keep`/
   `keep_verbatim` 字段或说明文字）逐字保留；校验器会检查原段中出现的锁定短语是否仍在改稿里。
5. **逐案编辑要求**：C01 的 E01 有“已清楚时可原样保留并说明理由”的约定；其他目标的编辑委托
   以 Word/case 说明为准（如“保留待验证状态”“保留各性状方向与种子质量例外”“保留引文归属
   与外推边界”等）。找不到委托时按通用规则做最小有效编辑，并在 `edit_goal` 写明。
6. **非 Word/缺目标**：
   - 找不到 `.docx`：`extract_case.py` 会尝试 `case.json` 内 base64 docx 或长文本字段回退；
   - 回退文本按行作为段落，可能没有高亮与编号；若识别不到 E01–E08，把 `TARGET_COUNT` 与
     `doc.txt` 对照，必要时在 `uncertainties` 说明并交 `status=partial/failed` 的诚实包；
   - 不要凭 `task.md` 的案例名编造 Word 内容。
