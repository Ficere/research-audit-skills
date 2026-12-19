# SUBMISSION — academic-writing-provenance（学术写作：完成产物，也保留来源）

## 好任务

**真实问题**：学术写作的返工大多不是"写不出来"，而是写完以后无法核对：草稿里一个数字
找不到出处，润色时把"may"改成了"is"，改稿说不清哪句动了、为什么动，引用标记和参考文献
对不上号，或从材料里抄来的样本量在改写中被悄悄换成了整数。作者需要交给合作者的是一个
**可编辑、可逐条回溯、可继续协作**的产物，而不是一段看起来通顺的文字。平台用 3 个固定
案例、基础 Agent 与 Skill Agent 对照（3 次重复）评分：实际效果 40（完成度/正确性/完整性/
可核验性）、使用增益 25、创新 15、可靠体验 10、生态贡献 10；要求"事实和来源一致"，
"为事实、数字和引用保留来源或修改记录"，"对材料不足、冲突和需要人工确认的内容明确标注"。

**为什么值得做**：写作类 Agent 最常见的失败不是文笔差，而是**保真失败**——编造/改写数字、
悄悄升级结论强度、丢引用、改稿无痕、材料冲突不报。本 Skill 把"抽取块锚定语料 → 先写计划
契约 → 产出正文 → 确定性台账对账 → 逐字证据/修改记录/不确定性 → 门禁 → 按契约组装"固定为
可重复流程，让 Agent 的写作能力落在可验证的轨道上。

**边界**：只读 `/input` 材料，不联网检索新文献；不做数据的重新统计分析；伦理/署名/利益
冲突只列为待确认项；正文语义判断（是否偷换概念、是否读起来像人写的）仍需作者复核，清单里
给出逐项检查点。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` YAML frontmatter；触发条件、8 条不可违反
规则、运行契约、Step 0–7 工作流、任务类型配方、异常与降级表、效率建议、限制），读取后可
独立照做。实际正文由 Agent 撰写，脚本不预置答案、不伪造数据。

**文件清单**（37 个文本文件，约 290 KB，无二进制/符号链接；含合成示例与示例输出）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、硬规则、命令、异常处理、文件分工 |
| `scripts/probe_env.py` | Python/工具/PDF/DOCX 抽取路线探测 |
| `scripts/discover_input.py` | `case_id`、`output_contract`（list/dict/默认）、材料清单、`case.json` 摘要 |
| `scripts/extract_materials.py` | 全部材料 → `[bNNNN]` 块语料 + 索引；PDF（pdftotext/PyMuPDF/pdfplumber/pypdf/内置）、DOCX/XLSX（zip+XML）、HTML/JSON/RTF/BibTeX/RIS/CSV/TXT |
| `scripts/build_ledger.py` | 数字/单位/DOI/arXiv/编号引用/作者-年份引用/参考条目台账；不可追溯与单位不一致；自动证据（真实源块+逐字引文） |
| `scripts/verify_writing.py` | 19 项门禁：存在性/篇幅/必需章节/must_include/must_avoid/占位符/数字可追溯/引用解析/作者-年份/证据逐字与 claim 存在/数字证据覆盖/change log（草稿 before 原文、after 在交付物中）/不确定性/术语/格式/语言/材料错误 |
| `scripts/assemble_outputs.py` | 合并 agent 与自动证据；按 `output_contract` 映射文件；缺交付物也写含全部字段的 `result.json` |
| `scripts/common.py` | JSON/哈希/空白与标点规范化/轻量参数解析 |
| `scripts/selfcheck.py` | 合成案例端到端 + 7 个负例 + 降级路径自检 |
| `reference/workflow.md` | 8 类任务配方、7 条保真规则、Vancouver/APA/BibTeX/RIS/GB/T 引用速查、体裁默认结构、材料冲突处置 |
| `reference/schemas.md` | `writing_plan` / `evidence_map` / `change_log` / `uncertainties` / `derivations` / `contract_values` 字段与硬约束 |
| `reference/writing_guide.md` | 起草、改稿、引用转换、双语、结构化写作方法 |
| `reference/quality_checklist.md` | 对照 5 个评分维度的交付前检查清单 + 常见故障修法 |
| `templates/*.json` | 计划/证据/修改记录/不确定性模板 |
| `examples/synthetic_case/` | 合成输入（虚构睡眠-记忆事实表、2 条 BibTeX、带事实错误的草稿；明确标注示例） |
| `examples/example_work/` | 合成案例的 Agent 工作文件（`writing_plan.json`、`deliverable.md`、`evidence_map.json`、`change_log.json`、`uncertainties.json`） |
| `examples/example_output/` | 合成案例示意输出（`writing_plan.json`、`deliverable.md`、`evidence_map.json`、`change_log.json`、`uncertainties.json`、`result.json` 等） |

**关键设计（对应评分点）**：

- **实际效果 40**：正文由 Agent 实写；`build_ledger` 对每个数字做数值对账，不可追溯直接
  门禁失败；计算出的新数字必须在 `derivations` 写公式、输入和来源块；`verify_writing` 强制
  题面章节/字段/措辞/篇幅/术语/占位符；引用解析覆盖编号、作者-年份、DOI、arXiv，参考文献
  条目不全或编号越界即失败；每条证据要求逐字 `quote` + 真实 `block_id` + claim 出现在交付物。
- **使用增益 25**：抽取→台账→自动证据→门禁→组装全部确定性脚本；起草类任务自动生成数字/
  引用证据（示例中 30 条证据里 29 条由台账产生），Agent 只补关键论断；先写计划契约减少返工；
  一次 `assemble` 直接得到契约文件与 `result.json`。
- **创新增益 15**："先计划后写作"的契约化写作 + 逐字证据硬门禁 + 句子级 change log 对草稿
  原文的逐字校验 + 数字推导声明（`derivations`）区分"材料事实"与"计算事实"；这些是普通
  "帮我润色"提示难以稳定做到的。
- **可靠体验 10**：所有脚本标准库、无网络；任何输入下 `assemble_outputs.py` 都产出含全部
  `output_contract` 字段的 `result.json`；缺交付物 → `status=failed` + `limitations`；
  材料抽取失败/缺失 → 自动进 `uncertainties.json`；PDF/DOCX 多级回退；未知契约字段自动
  stub + 说明；`case.json` 缺失用 `UNKNOWN` + 默认契约继续。
- **生态贡献 10**：SKILL.md 说明触发/输入/输出/流程/异常/限制；reference 可独立复用；
  模板与合成示例可直接照做；正文生成不依赖任何案例硬编码或外部文件；GitHub 公开目录。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_materials.py" --input "$I" --work "$W"
# 读 task.md / case_text.txt / materials.txt → 写 work/writing_plan.json 与 work/deliverable.md
python3 "$SKILL/scripts/build_ledger.py" --work "$W"
# 读 ledger.json 修正文/推导 → 写 work/evidence_map.json、change_log.json、uncertainties.json
python3 "$SKILL/scripts/verify_writing.py" --work "$W"     # 期望 RESULT: PASS
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

示例输入在 `examples/synthetic_case/`，示意输出在 `examples/example_output/`
（`case_id=SELF-WRITE-01`，**仅为示例**）；复现：`python3 scripts/selfcheck.py --base /tmp/write-selfcheck`。

**适用条件**：任务说明 + 可读科研材料（事实表/草稿/参考文献/数据表，文本或可抽取的
PDF/DOCX/XLSX）；`output_contract` 字段列表或字典；不要求固定 schema。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 batch/harbor_sweep/challenge-a2c6f23b/outputs/scripts/selfcheck.py \
  --base batch/harbor_sweep/challenge-a2c6f23b/work/selfcheck_tmp --keep
# → RESULT: PASS (45/45 checks)
```

1. **起草链路（Case A）**：合成事实表 48 人/14 天/42.3 vs 31.8/10.5（95% CI 7.2–13.8，
   p=0.003）/7.5 h/5.2 h/91% + 2 条 BibTeX。抽取 15 个块；`build_ledger` 数字全部可追溯、
   解析 2 条参考条目、自动生成 25 条数字/引用证据 + 4 条参考条目证据；`verify_writing` 19 项检查 0 error
   （1 warning：参考条目排版未与 BibTeX 原文逐字一致，属预期）；组装 `status=ok`，
   `result.json` 含全部 6 个契约字段，`evidence_map.json` 30 条（agent 1 + auto 29 = 数字/引用 25 + 参考条目 4），
   `change_log` 2 条，`uncertainties` 1 条。
2. **改写链路（Case B）**：草稿含事实错误"45 healthy adults"和过强建议；改写为 48 人
   （24/arm），删除无依据的临床建议，保留作者-年份引用与数字；`change_log` 2 条 `replace`
   （before 逐字在草稿、after 逐字在交付物）；`verify` PASS 且识别 `edit_mode=true`；
   负例"before 不在草稿原文"被 `change_log` 门禁拒绝。
3. **结构化摘要（Case C）**：4 个必需章节 Background/Methods/Results/Conclusions 齐全，
   无引用任务（`require_citations=false`）通过；数字仍全部可追溯。
4. **负例（每项隔离副本，均 `RESULT: FAIL` 且 rc=1）**：
   - 加编造数字"73%" → `numbers_traceable`（2 个不可追溯）；
   - 把证据 `quote` 改成源块没有的句子 → `evidence_items`；
   - 删 References 章节 → `required_sections`；
   - 插入 `TODO` → `no_placeholders`；
   - 引用 `[1,9]` 超出参考文献 → `numeric_citations_resolve`；
   - 清空 change log → `change_log`；
   - 把 "60 word pairs" 写成 "60 word-pairs" → `terminology`。
5. **降级路径**：无交付物时 `assemble_outputs.py` 仍写出 `result.json`（`status=failed`，
   6+1 个契约字段全在，未知字段 stub 落盘，`limitations` 记录交付物缺失）；只有 `task.md`、
   无 `case.json` 时 `discover_input.py` 用 `UNKNOWN` + 默认契约继续，`result.json` 字段齐全。
6. **确定性**：脚本无随机、无网络；同一输入重复运行产生相同门禁结果与 ledger（输出仅时间戳
   与文件路径字段不同）。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数；
- 未做本地"基础 Agent vs Skill Agent"对照——该对照由平台在固定案例 × 3 次重复产生；
- 隐藏案例的任务类型/材料格式未知：本包按 8 类任务提供配方与门禁，若题面是流程外的新格式，
  脚本按通用规则降级并在 `limitations`/`uncertainties` 记录，正文由 Agent 按材料实际写；
- 数字对账不做单位换算、不做语义等值判断；非常规引用格式可能漏识别，需 `evidence_map` 补充；
- PDF 内置回退对复杂排版/扫描件不可靠，依赖 `pdftotext`/PyMuPDF 或 harness 工具；
- 正文的文风、逻辑、受众适配无法由确定性脚本判定，`quality_checklist.md` 只提供人工复核清单。
