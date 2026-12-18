# 输入识别、映射与配置解析（reference）

> `ingest.py` 自动识别常见命名并输出 `work/inputs_report.json`。**先读报告再决定是否手工
> 在 `work/inputs.json` 或后续设计文件中补全**；隐藏案例的 schema 不固定。

## 1. 输入角色自动识别

| 角色 | 识别键 / 文件名 | 说明 |
|---|---|---|
| 案例元数据 | `case.json` / 含 `case_id`/`output_contract` 的 JSON | 读取 `task_instruction`、`output_contract`、`config` 等 |
| 源材料 | 其余 MD/TXT/HTML/JSON/PDF/DOCX（文件较大或非任务/提交/评分表） | 提取为 `SRC:<file>#S####` 段落块，供题面/参考答案/必需要点引用 |
| 已给任务 | JSON 键 `tasks`, `items`, `writing_tasks`, `benchmark_items`, `itemset`, `prompts`, `test_items`；或列表中带 `prompt/instruction/task/task_instruction` 的对象 | 提取为 `provided_items`（`item_id`=`id`/`item_id`/`task_id`/`name`） |
| 候选提交 | JSON 键 `submissions`, `responses`, `candidate_answers`, `drafts`, `candidate_outputs`, `candidate_responses`, `candidate_drafts`, `model_outputs`, `samples`；或文件名含 `submission/response/candidate/draft/answer` 的文本 | 提取为 `provided_submissions`（`submission_id`=`submission_id`/`id`/`name`/文件名） |
| 评分表/锚点 | JSON 键 `rubric`, `anchors`, `criteria`, `score_anchors`, `scoring_rubric`, `anchor_set` | 存入 `provided_rubric`，可沿用维度/刻度作为 `config` 来源 |
| 其他 JSON | 非任务/提交/评分表的 JSON，内容 ≥300 字符 | 作为源材料（文本形式） |

- `task.md`、`config.json`、`challenge.json` 不作为数据；`task.md` 只用于解析题面要求
  （如题量正则）与写入 brief 摘要。
- JSONL 每行一个对象；列表形式的 JSON 文件（顶层 `[...]`）按内容自动判断任务/提交。

## 2. 配置解析（`work/inputs.json.config`）

| 配置 | 识别键 | 默认 |
|---|---|---|
| 题量 | `item_count`, `num_items`, `n_items`, `task_count`, `number_of_tasks`, `num_tasks`；否则 task.md 正则 “N 道题/N items/N tasks” | `null`（无已给任务时至少 2 题） |
| 刻度 | `score_scale`（`{min,max}` / `[min,max]` / `"0-4"` / 整数=max）、`scale`、`levels`、`level_scale`、`max_level` | `{"min":0,"max":3}` |
| 维度 | `dimensions`/`criteria`（列表；每项可带 `weight`/`name`/`dimension`）或字典（键=维度、值=权重）；否则 `provided_rubric.dimensions`；否则默认 5 维 | `task_fulfillment`, `source_fidelity`, `citation_integrity`, `completeness`, `structure_editability` |
| 权重 | `weights` 或维度字典值；未给默认 1.0 | 等权 |
| 重复次数 | `repeat_runs`/`repeats`/`n_repeats` | 2（`build_report` 至少运行两次打分） |
| 预算/方向 | `budget`/`query_budget`/`resource_budget`；`focus_directions`/`directions` | `{}` / `[]` |

默认维度含义（`DIMENSION_LABELS`）：
- `task_fulfillment`：任务完成（体裁/受众/格式/字数/指令）；
- `source_fidelity`：事实保真（数字/术语/条件与来源一致，不编造）；
- `citation_integrity`：引用完整（引用/编号/来源锚点对得上）；
- `completeness`：内容完整（必需要点/小节齐全）；
- `structure_editability`：结构与可编辑/可复核（返修只需局部改动）。

如果输入已给 rubric 且维度不同，`config.dimensions` 会采用它；`work/anchors.json` 必须
覆盖这些维度与每一档。

## 3. 材料提取

- 文本类（MD/TXT/HTML/JSON/XML/CSV/BIB）：直接读取；HTML 去标签；JSON 作为文本或
  `json.dumps` 材料。
- PDF：标准库 FlateDecode 回退（`bmlib.extract_pdf_text`），适合简单文本型 PDF；复杂/
  扫描件需用平台提供的 PDF 工具或如实注明提取限制（不编造内容）。
- DOCX：标准库读取 `word/document.xml`，标题转 `#`，表格转管道行。
- 段落切分：空行分段；超长段（>2500 字符）按行聚集到 ~700 字符。每块 `SRC:<relpath>#S####`，
  在 `work/source_blocks.json` 中带 `text`/`sha256`。
- 约 2 秒可处理数千段；若材料极大，可只保留题目需要的块作为 `input_refs`，但引用校验
  仍以 `source_blocks.json` 为准。

## 4. 输入提供的任务/提交如何融入

- **已给任务**：`check_design.py` 要求 `work/items.json` 的 `item_id` 集合包含全部
  `provided_items[].item_id`。可以保留原 `item_id` 并补全 `must_include/acceptable_variants/
  forbidden_errors/completion_rule/source_fidelity/input_refs`；若原题面过短，可扩写题面
  （≥60 字符）。`provided_items` 的原始 prompt 保存在 `inputs.json` 供对照。
- **已给提交**：`work/submissions.json` 必须包含全部 `provided_submissions[].submission_id`
  且文本一致（归一化空白后）；`source` 必须为 `provided`；`item_id` 若输入未给而只有一道
  题可补该题 id，多题时需在 `submissions.json` 里按实际题目映射（不能改文本）。
- **已给 rubric**：可作为 `anchors.json` 的起点，但每维度每档仍需写成可观察现象 + 示例；
  评分表里的不可观察描述要改写。

## 5. 缺失/冲突时的处理

| 情况 | 处理 |
|---|---|
| 没有源材料或材料无文本 | 不能伪造必需要点证据：先尝试 PDF/DOCX 提取；仍无则在限制中说明，题面改为不依赖材料的写作任务（但 `must_include` 证据要求仍会失败——此时应优先使用材料；若确无材料，`check_design` 会要求 source_blocks，须在报告中说明案例材料缺失） |
| 无已给任务 | 按 `item_count`/题面从材料出题（≥2 题） |
| 无提交 | 每题至少 2 份校准提交（`source=calibration`），报告标注非正式结果 |
| 提交缺 item_id（多题） | 按提交内容/文件名映射到题；无法确定时在报告中说明并归到最匹配题（不能把文本改掉） |
| 评分表维度与题面冲突 | 以 `config.dimensions` 为准（题面/输入 rubric 覆盖），在 `change_log` 说明 |
| 材料含冲突陈述 | 题面/参考答案要求保留冲突并标未解决；不得静默修正（`source_fidelity` 规则） |
