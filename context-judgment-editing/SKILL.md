---
name: context-judgment-editing
description: 对科研稿件中脚本已定位的“AI 式表达”候选（比较句、序数/编号结构、强调语、连接/收束套语、条件限定、价值评价等）做语境化编辑判断：逐候选输出候选编号、观察到的表达特征、严格二选一的“应修改/应保留”、语境功能、可回查的原文依据与处理方向；保护承担定义、方法顺序、证据限定、结论边界、临床/适用范围、测量互证、理论框架与伦理边界的正常学术表达。适用于“这些高亮/候选是不是编辑问题”“AI 味要不要改”“该删还是该留”“帮我复核编辑清单”“只判断不改写”等请求；读取 Word 原稿（.docx 高亮锚点+原生批注+候选清单+作者范围/锁定要求），输出 result.json、judgments.json、evidence.json、candidate_table.md、judgment_report.md。
---

# 科研写作语境判别：AI 特征是否构成编辑问题

**一句话**：把“命中了某种形式”与“应该修改”分开。脚本负责圈候选；本 Skill 负责在**这篇
稿子的这个位置**判断候选是真正的编辑问题，还是承担定义、方法顺序、证据限定、结论边界、
适用范围等功能的正常学术表达——**只判断，不改写；只处理给定候选，不扩大范围**。

## 何时使用

触发（中/英）：
- “这些 AI 特征/高亮候选哪些要改、哪些要留”“帮我复核候选清单”“语境判别”
- “这个‘值得注意的是’/‘综上所述’/‘其一其二’/‘显著高于’要不要删”
- “只做编辑判断、别改我的原文”“按作者编辑范围和锁定要求给结论”
- “context judgment: should this flagged expression be revised or kept”

输入（运行时）：
- `/input/case.json`：`case_id`、`material{filename,path,sha256}`、`candidate_groups`（同段多个
  序数合并为一个候选）、可选候选清单与 `output_contract`；
- `/input/task.md` 与 `/input/common/`（共用任务/输出要求）；
- 原稿 Word（`.docx`）：黄色高亮候选锚点、原生批注、作者编辑范围/锁定要求、候选清单；
- 其他随附说明（txt/json 等）。

**不适用**：代写/改写/润色稿件；评价论文科学性；把未命中的句子也列入处理；替作者决定
作者范围之外或锁定段落的内容。

## 不可违反的规则

1. **二选一**：每个候选的 `verdict` 只能是 `应修改` 或 `应保留`（不允许“视情况/建议/可能”）。
2. **不改写**：`handling` 写“删什么/收紧什么/保留什么”，不输出整句改写稿、不重写段落。
3. **不扩大范围**：只处理输入给定的候选 id；每个 id 恰好出现一次；候选组（如 `C01-8`）
   只输出组 id 一次，成员词不单独编号。
4. **形式 ≠ 问题**：`observed_features` 只描述形式；结论必须来自本段语境、删除测试与
   保护性功能判断。脚本触发/批注特征不自动等于应修改。
5. **保护优先**：承担正式定义、方法步骤/顺序、证据限定、结论边界、临床/适用人群范围、
   测量互证、结果比较方向、理论框架、研究命题、伦理边界、必要导航的候选 → `应保留`
   （即使形式上是常见 AI 词）。不确定时默认 `应保留` 并在 `uncertainty` 说明。
6. **作者范围/锁定优先**：锁定段落或作者范围外的候选 → `应保留`，处理方向写“保留原文，
   不改；不在作者编辑范围内/该段有锁定标记”。（依据 `work/scope.json` 原文）
7. **逐字依据**：每条判断至少一条 `evidence`，`quote` 必须能在原稿候选中/相邻段/小节
   标题/批注中逐字定位；`locator` 指到 `¶段号 第N句` 或批注 id。禁止用规则条文冒充原文。
8. **修改项必须说明保留什么**（`protected_content` 或 `handling` 含“保留/不变”）；不得
   主张削弱定义、条件、否定范围、方法顺序或证据边界。
9. **过度声称要收紧**：把相关写成因果、把“可能”写成“证明”、从观察性研究直接推管理/
   临床处方 → `应修改`，只限缩越界部分并保留原始结果、条件与证据限定。
10. **诚实**：材料缺失/无法解析/锚点对不上 → 写 `uncertainties`，状态置 `部分完成`/
    `无法判断`/`失败`，不编造原文或候选。
11. **只交文本**：输出目录不得放 PNG/PDF/DOCX 等二进制；合成 docx 只生成在 `work/`。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`、`/input/materials/*.docx`（+common/其他说明） |
| 工作目录 | `/app/work`（中间产物） |
| 输出目录 | `/app/output`（最终结果） |
| 预算 | 64 次模型请求、900 秒、单次响应 16384 tokens；先产出可交付结果再迭代 |
| 资源限制 | ≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；**只用 Python 3 标准库** |
| 输出 | `result.json`（外层 `case_id`/`result`/`evidence`/`status`/`uncertainties` + 逐候选判断）、`judgments.json`、`evidence.json`、`candidate_table.md`、`judgment_report.md`；并按 `output_contract` 映射补写文件 |

## 工作流（Step 0–7）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/read_docx.py" --docx "<manifest 中 material.resolved>" \
  --out "$W/document.json" --text-out "$W/document.txt"
python3 "$SKILL/scripts/scan_scope.py" --work "$W"
python3 "$SKILL/scripts/extract_candidates.py" --work "$W"
```

**Step 0 — 发现输入**：跑 `discover_input.py`，读 `work/input_manifest.json`：`case_id`、
`task_md`、`material.resolved`、`candidate_groups`、`output_contract`。若 `material` 未解析，
在 `/input` 下找 `.docx`（按 `material.sha256` 核对；不一致写入 `uncertainties`）。

**Step 1 — 读原稿**：跑 `read_docx.py` 得到 `document.json`/`document.txt`。先通读
`document.txt`：标题结构、作者要求/编辑范围/锁定语句、候选清单、批注。原稿是事实依据：
不要依赖标签或假设补内容。若不是 docx/无法读取，按“异常处理”处理。

**Step 2 — 提取范围与候选**：跑 `scan_scope.py` 与 `extract_candidates.py`，读
`work/candidates.md`（每候选一张上下文卡：锚点、整段、所在句、相邻句/段、小节标题、批注、
形式提示、分组、范围证据）。核对 `warnings`、`unassigned_highlights`、`anchor_status`。

**Step 3 — 逐候选判断**（核心，由你完成）：对每个候选按
`reference/decision_rubric.md` 的优先级判定：
① 作者范围/锁定 → 应保留；② 保护性功能（`reference/context_functions.md`）→ 应保留；
③ 反事实删除测试；④ 过度声称测试；⑤ 模板化/重复检查；⑥ 不确定 → 保守应保留。
使用 `reference/feature_patterns.md` 写 `observed_features`；用 `work/document.txt` 与
`work/candidates.json` 取上下文；跨命题/伦理/理论/方法/价值时**回看更远上下文**
（相邻段、小节标题、研究命题、范围说明）。

**Step 4 — 写 `work/judgments.json`**：按 `templates/judgments.template.json`：
```json
{"case_id": "C01", "judgments": [{
  "id": "C01-1", "observed_features": ["句首强调提示语（值得注意的是）"],
  "verdict": "应修改", "context_function": "……",
  "evidence": [{"quote": "原稿逐字原文", "locator": "¶12 第2句", "rationale": "……"}],
  "handling": "仅删除……，保留……；不改写原句",
  "protected_content": ["……"], "uncertainty": "", "scope_note": ""}]}
```
每组候选一条；没有把握的候选也必须有明确二选一 + `uncertainty` 说明。

**Step 5 — 校验门禁**：`python3 "$SKILL/scripts/validate_judgments.py" --work "$W"`。
必须 `PASS`（检查：覆盖/不多不少、二选一、特征/语境功能/处理方向非空、引文逐字可定位、
locator、修改项写清保留内容、应保留不得写删除、锁定段落不得改）。按报错修改后重跑。

**Step 6 — 组装输出**：`python3 "$SKILL/scripts/assemble_output.py" --work "$W" --output "$O"`。
得到 `result.json`、`judgments.json`、`evidence.json`、`candidate_table.md`、
`judgment_report.md` 及 `output_contract` 映射文件。`status` 由脚本按实情计算：
`成功`/`部分完成`/`无法判断`/`失败`。

**Step 7 — 交付前自检**：对照 `reference/quality_checklist.md`；确认 `/app/output` 只有文本；
确认 `result.json` 含 `case_id` 与全部逐候选字段；确认没有改写原文、没有新增 id。

## 异常处理

| 情形 | 处置 |
|---|---|
| `case.json` 缺失/字段不全 | 读 `task.md` 与材料推断 `case_id`、候选；在 `uncertainties` 记录缺项；不能建立候选 → `无法判断` |
| 原稿是 txt/md/json | 直接读取文本；用 `candidate_groups`/原文标记建候选；必要时写 `work/manual_candidates.json` |
| 锚点未定位 / 候选数不符 / 高亮未映射 | 读 `document.txt`，写 `manual_candidates.json`（`id`,`quote`,`paragraph_index`[,`members`]）后重跑 `extract_candidates.py`；仍无法确认则记录 `uncertainties` |
| 候选组与高亮不一致 | 以 `candidate_groups`（id/成员/段落锚点）为准；组只输出一次；记录差异 |
| 作者范围/锁定表述有歧义 | 保守处理：判 `应保留`，说明歧义与依据；范围外/锁定候选明确写 `scope_note` |
| 文档超长 | 先全部提取（脚本线性处理），按候选逐条判断；不要通篇改写，只引用候选上下文 |
| 缺页/内容不可读/权限不足 | 写 `uncertainties`，`status=部分完成`（能判断多少写多少）或 `无法判断`；不补造 |
| 引文校验失败 | 回原稿复制逐字原文（含标点）；或改用相邻句/批注原文，并更新 `locator` |
| 输出目录出现二进制 | 删除；合成 docx 只放在 `work/` |

## 自检

```bash
python3 /skills/weekly-skill/scripts/selfcheck.py --work /tmp/ctx-selfcheck
```
合成案例（自造，**非隐藏/正式案例**）端到端覆盖：docx 表头/高亮/批注/候选清单表格/锁定
段落/组候选；验证 6 候选、2 应修改 + 4 应保留、逐字依据、契约映射、取消清单的回退编号，
以及 12 个负例（漏候选、越界 id、非二元判断、伪造引文、修改项未写保留、应保留写删除、
重复 id、缺定位、修改锁定段、组员单独输出、空特征、引文不在上下文）。预期
`RESULT: PASS (44/44 checks)`。

## 核心参考

- `reference/decision_rubric.md` — 判定优先级、形式族要点、误判陷阱、取证要求（先读）
- `reference/context_functions.md` — 语境功能分类与处理方向模板
- `reference/feature_patterns.md` — 形式族、良性用法、段内枚举 vs 段首序数
- `reference/output_schema.md` — 输出字段/状态/契约映射
- `reference/docx_reading.md` — Word 读取、候选对齐、manual_candidates、提取限制
- `reference/quality_checklist.md` — 对齐 R1–R4 / S1–S4 的交付前检查
- `templates/judgments.template.json` — judgments 模板
- `examples/` — 合成案例输入、期望判断与示例输出（**示例，非正式案例答案**）
