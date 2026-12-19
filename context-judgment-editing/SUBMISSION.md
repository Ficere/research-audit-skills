# SUBMISSION — 科研写作语境判别：AI 特征是否构成编辑问题

## 好任务

**真实问题**：科研编辑流程里，确定性脚本能稳定圈出“像 AI 写的”表达——强调语
（“值得注意的是”）、序数/编号结构（“其一/其二/其三”）、比较句（“显著高于”）、
连接与收束套语（“此外/综上所述”）、条件限定（“仅适用于”）与价值评价（“具有重要
意义”）。但脚本无法判断这些形式在**当前语境**里是不是编辑问题：同一个“值得注意的是”
可能只是装饰，也可能是对局限或伦理边界的必要提醒；同一组“其一/其二/其三”可能是
空洞编号，也可能是方法步骤或机制枚举。AI 写作助手和通用编辑 Agent 的典型失败是
把“命中形式”直接当“应该修改”，删掉承担定义、方法顺序、证据限定、结论边界、
临床/适用范围的正常学术表达（严重误伤），或者反过来把明显的无信息包装说成“保留”。

**为什么值得做**：编辑判断要进入真实科研流程，必须做到三点：结论是二选一的
“应修改/应保留”；每条判断能回指原稿的逐字依据与定位；处理方向只在候选范围内说明
“删什么/保留什么”，不改写原稿、不越界。本 Skill 把“Word 锚点/批注/候选清单读取 →
范围与锁定核对 → 逐候选语境判断 → 逐字依据校验 → 结构化交付”固化为可重复流程，
并由脚本强制检查覆盖、二元性、引文可回查与保留内容，减少误伤与漏项。

**边界**：不做改写/润色/代写，不评价论文科学性，不处理候选清单以外的句子；
锁定段落或作者编辑范围外的内容仅记录边界、不作修改建议。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、运行契约、
Step 0–7 工作流、11 条不可违反规则、异常处理表、自检命令），加载后可按命令逐步复跑。

**文件分工**（文本资源 ≤50 个、单文件 ≤500KB、总计 <2MB，仅 Python 3 标准库）：

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 任务、规则、流程、异常处理、自检 |
| `scripts/discover_input.py` | 定位 `case.json`/`task.md`/材料（声明的 path → filename → sha256 → 唯一 docx）、解析 `candidate_groups` 与 `output_contract` |
| `scripts/read_docx.py` | 纯标准库解析 docx：段落/表格/标题样式、黄色高亮与底纹、原生批注及锚点、页眉页脚；输出 `document.json` + 可读 `document.txt` |
| `scripts/scan_scope.py` | 汇总作者编辑范围/锁定/修改限制的原文语句与锁定标记（只取证，不替用户解释） |
| `scripts/extract_candidates.py` | 合并候选清单（case JSON、批注 id、清单表格/列表行、高亮锚点、组映射），无 id 时按文档顺序回退；生成上下文字段与 `candidates.md`；支持 `manual_candidates.json` 覆盖 |
| `scripts/feature_hints.py` | 12 类形式提示（强调/序数/比较/限定/价值等）；明确只描述形式、不参与判定 |
| `scripts/validate_judgments.py` | 硬门禁：id 覆盖且不越界、二元判断、特征/语境功能/处理方向非空、引文逐字可定位、locator、修改项须写保留内容、应保留不得写删除、锁定段落不得改、组候选不拆成员 |
| `scripts/assemble_output.py` | 生成 `result.json`（外层五字段 + 逐候选）、`judgments.json`、`evidence.json`、`candidate_table.md`、`judgment_report.md`，并按 `output_contract` 映射文件；状态按实情计算 |
| `scripts/selfcheck.py` | 合成案例端到端自检（含 12 个负例与无清单回退） |
| `reference/*.md` | 判定优先级/形式族要点/误判陷阱；语境功能分类；形式族与良性用法；输出契约；Word 读取与对齐；交付前清单 |
| `templates/judgments.template.json` | 逐候选判断模板 |
| `examples/` | 合成案例输入、期望判断、示例输出（标注为示例，非正式案例） |

**核心判断规则**（`reference/decision_rubric.md`，按优先级短路）：
1. 作者范围/锁定 → 应保留；2. 承担定义、方法步骤/顺序、证据限定、结论边界、临床/
适用范围、测量互证、结果比较、理论框架、研究命题、伦理边界、必要导航 → 应保留；
3. 反事实删除测试：只删候选本身，信息/关系/顺序丢失 → 保留，否则视为无信息包装；
4. 过度声称测试：相关写成因果、观察性研究写成管理处方 → 应修改（仅限缩越界部分，
保留原始结果与限定）；5. 纯套话/重复收束 → 应修改（仅删套语，保留限定）；
6. 不确定 → 保守保留并记录。

**关键设计亮点**：
- **Word 原生解析无外部依赖**：不依赖 python-docx/Word/LibreOffice；高亮、底纹、批注、
  表格候选清单、标题层级都能取到；`document.txt` 让模型可先通读再逐候选判断。
- **候选对齐多路兜底**：批注 id → 锚点文本 → 正文定位 → 剩余按文档顺序对齐 →
  无清单时按高亮顺序编号；`unassigned_highlights` 与 warnings 暴露异常，不静默编造。
- **组候选**：`candidate_groups` 是权威映射；同段多个序数只输出一个 id，验证器拒绝把
  成员词当独立候选，避免“段内枚举”被误当“段首序数模板”。
- **引文逐字可回查**：验证器对证据做归一化逐字匹配（候选段、相邻段、小节标题、批注），
  拒绝捏造引文；同时要求定位与理由。
- **保留优先与锁定保护**：锁定段落/范围外判修改会被门禁拦截；应修改必须写保留内容，
  直击“严重误伤”扣分点。
- **适配未知输出契约**：`output_contract` 字段到文件名的映射由脚本读取并补齐文件。

**调用方式（合成示例，非正式案例）**：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/read_docx.py" --docx "<material.resolved>" --out "$W/document.json" --text-out "$W/document.txt"
python3 "$SKILL/scripts/scan_scope.py" --work "$W"
python3 "$SKILL/scripts/extract_candidates.py" --work "$W"
# 读 candidates.md / document.txt，按模板写 work/judgments.json
python3 "$SKILL/scripts/validate_judgments.py" --work "$W"
python3 "$SKILL/scripts/assemble_output.py" --work "$W" --output "$O"
```

**复用到新案例**：把新案例的 `case.json` 与 Word 放入 `/input`，按上面命令重跑即可；
候选清单格式不同时，优先写 `work/manual_candidates.json`（`id`/`quote`/`paragraph_index`
[/`members`]）后重跑提取。换体裁（医学综述、生态学论文、社会学论证）只需在 Step 3 回看
相应上下文；规则与脚本不含案例硬编码。

## 好效果

**已做的本地验证**（合成案例 `C99`，自造，**非隐藏/正式案例**）：

```bash
python3 scripts/selfcheck.py --work /tmp/ctx-selfcheck
# RESULT: PASS (44/44 checks)
```

- **端到端**：现场生成合成 docx（标题、5 条原生批注、8 个黄色高亮片段、候选清单表格、
  【锁定】段落、组候选），经 `discover → read_docx → scan_scope → extract_candidates →
  validate → assemble` 得到 6 个候选（`C99-1`…`C99-6`）、2 应修改 + 4 应保留；
  `status=成功`；`result.json` 含外层五字段与逐候选 6 条；`candidate_table.md` 含组候选
  `C99-6`；`analysis_report.md` 按 `output_contract` 生成；输出目录只有文本文件。
- **提取**：块数 29、原生批注 5、高亮片段 8；C99-1 锚点“值得注意的是”、C99-2“显著高于”；
  C99-6 组跨度覆盖“其一，…其三，”；`unassigned_highlights=0`；锁定标记挂到 C99-5；
  批注与所在句上下文正确附加。
- **负例（12 项，全部被验证器拒绝）**：漏候选、越界 id、非二元判断、伪造引文、
  修改项未写保留、应保留写删除、重复 id、缺定位、修改锁定段、组员单独输出、
  空观察特征、引文不在候选上下文。
- **回退**：无候选清单/批注/分组的 docx 按高亮顺序得到 `F01-1`/`F01-2`，并写入
  “no candidate list found” warning。
- **文本约束**：`outputs/` 的 31 个文件均为文本类（.md/.json/.py/.txt），合计 364KB，
  无 PNG/PDF/DOCX；合成 docx 仅存在于 `work/_selfcheck/`。

**未做/限制（如实说明）**：
- 未在平台固定案例 C01–C03 上运行（隐藏材料不可见；自述不替代平台 A/B 结果），
  因此**没有**任何平台分数或 A/B 增益数字可报告。
- 解析器不读图片/文本框文字、脚注/尾注与修订删除文字；扫描件需 OCR（不在本 Skill 范围）。
- 候选清单若与高亮完全无对应关系（例如仅给编号与意图描述、无锚点文本），回退按文档
  顺序对齐可能错位，需用 `manual_candidates.json` 校正；异常会出现在 warnings 中。
- 候选判断本身依赖模型对语境的阅读：规则与校验降低漏项、误伤与空话，但不能保证
  与冻结标签 100% 一致；不确定时按“保护优先”保守判应保留。
- 作者范围/锁定语句若以非常规措辞出现（未含关键词），`scan_scope.py` 可能漏检；
  此时仍须通读 `document.txt`，并把歧义写入 `uncertainties`。
