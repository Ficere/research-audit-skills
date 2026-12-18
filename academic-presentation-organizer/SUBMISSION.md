# SUBMISSION — 学术汇报内容组织：组织页面，也保留证据映射

## 好任务

**真实问题**：学术汇报不是把论文压缩一遍。同一份研究，组会要讲方法与进度风险，答辩要讲创新点
与边界，评审要讲结论与证据强度；听众、时长、页数、模板、图表和问答压力共同决定“哪些内容上页、
按什么顺序讲、每页留一句话”。现有 Agent 常见失败：把摘要/Results 逐段搬成页；页数与讲述时长脱节；
图表与页内结论不对应；公式/引用/图表编号错位；备注缺失或照读页面；模板母版/版式没用对；被追问时
没有准备，也没有任何“这一页来自论文哪一段”的记录。

**为什么值得做**：汇报稿要能直接上台，必须满足三件事——页面每个论断能在源材料找到对应位置；
叙事顺序服务于指定听众与时长；从源材料到成稿的取舍能被他人复核。本题还特别强调“实际可编辑
汇报模板 + 需要改编的起始 deck + 固定听众/时长/页数 + 全源与不确定规则”，所以只做“文字大纲”
不够，必须真的接模板/起始稿、产出可编辑 PPTX 与可检查的渲染件。

**边界**：不做论文精读、学术写作成稿、科研绘图素材生产（相邻课题）；不替用户做领域判断；不预置
正式案例答案——3 个固定案例由平台输入、现场运行。材料缺失、无法判断、运行失败分开说明。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter、触发条件、运行契约、Step 0–6 工作流、
`plan.json` 规则、异常与降级、限制）。

**文件清单**（约 27 个文本文件，约 130 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、规则、运行契约、异常表 |
| `scripts/probe_env.py` | 探测 Python、PDF 工具、`python-pptx`/`Pillow`、LibreOffice、字体 |
| `scripts/discover_input.py` | `case_id`、`output_contract` 字段→产物 kind、文件角色、task 线索 |
| `scripts/extract_materials.py` | 源材料 → `blocks.json`/`sources.json`/`materials.txt`/`inventory.json`（图/表提及、数字块、章节） |
| `scripts/analyze_template.py` | 模板/起始稿：页面尺寸、母版、版式、占位符几何、主题字体、现有页文本 |
| `scripts/check_plan.py` | 计划硬门禁（引文逐字、数字溯源、页数/时长、主张/要点/讲稿/问答/局限） |
| `scripts/build_deck.py` | 按模板/起始稿建可编辑 PPTX（标题、加粗 claim、bullets、页脚、视觉、备注） |
| `scripts/render_deck.py` | 渲染预览（LibreOffice→PDF→PNG / Pillow 对象预览 / HTML）、溢出告警 |
| `scripts/assemble_outputs.py` | 生成 `evidence_map.json`/`render_record.json`/`change_log.json`/`speaker_notes.md`/`qa_prep.md`/`deck_outline.md`/`uncertainties.json`/`result.json` 并按契约命名 |
| `scripts/skilllib.py` | 规范化、PDF/DOCX/PPTX 抽取、块锚定、逐字引文查找、JSON IO |
| `reference/*.md` | `plan_schema.md`、`quality_checklist.md`、`template_and_render.md`、`guardrails.md` |
| `templates/plan.template.json` | 可直接复制填写的计划模板 |
| `examples/` | 合成输入与示例输出（标注示例，非正式案例答案） |

**关键设计（逐条对照评分点）**：

- **目标/听众驱动**：`goal.objective` + 可检查 `success_criteria`；`audience.who/prior_knowledge/concerns/objections`
  决定背景比例、术语范围、证据深度和问答准备；页数/时长/必含内容作为 `constraints` 硬门禁。
- **一页一主张**：每页 `claim`（≤~28 词）+ ≤6 条短 bullets；整页词数上限告警；把细节移进讲稿。
- **证据可回查**：内容页 ≥1 条 `evidence`；`quote` 必须逐字出现在 `blocks.json` 的指定块中
  （`check_plan.py` 校验并给出相近 block 建议）；`supports`/`strength` 标注证据强度；`locator`
  自动补成 `S01 p.6 §Results [b0006]`；`evidence_map.json` 逐页保留。
- **数字溯源**：页面上的小数/百分比/带单位量/≥2 位整数必须出现在源文本中，否则报错。
- **模板与起始稿**：`analyze_template.py` 读出 `layouts[]`；`build_deck.py` 用母版/版式新建页，
  或在起始稿上复用指定页（保留图片/设计、替换标题/正文、清理旧文本框、删除未用页）；
  视觉资产存在则右侧插图，缺失则标注引用框并在 `source_gaps` 记录——不造图。
- **讲稿与问答**：`notes` 是口语讲解且必须落到本页 claim，禁止复述 bullets；`qa_prep` + 页内
  `qa` ≥3 条且引文同样校验；`qa_prep.md` 供临场使用。
- **真实渲染与版本记录**：`render_deck.py` 优先 LibreOffice 真实渲染（PDF/PNG），其次 Pillow 按
  真实幻灯片对象几何/字号/颜色绘制对象级预览，并做文字溢出告警；`render_record.json` 记录
  `deck_sha256`、渲染路线、预览文件、模板与版本；`change_log.json` 记录每次取舍/版式决定。
- **诚实降级**：无 `python-pptx` 不写假 pptx（`assemble` 拒绝并写 `status=failed`）；渲染不可用时
  `status=partial` 并在 `partial_reasons` 说明；源解析问题强制写入 `uncertainties`。
- **生态**：无案例硬编码；`plan.json` 结构通用；脚本仅标准库（建稿/渲染用 `python-pptx`/`Pillow`，
  已由 `probe_env.py` 探测）；`selfcheck.py` 含正例 + 10 类负例 + 起始稿路径；公开 GitHub 目录。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/analyze_template.py" --work "$W" --role template "$I/template.pptx"
python3 "$SKILL/scripts/extract_materials.py" --input "$I" --work "$W"
# 读 materials.txt / inventory.json / task.md → 写 work/plan.json
python3 "$SKILL/scripts/check_plan.py" --work "$W"
python3 "$SKILL/scripts/build_deck.py" --work "$W"
python3 "$SKILL/scripts/render_deck.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

复现：`python3 scripts/selfcheck.py --work /tmp/pres-selfcheck`（合成案例：7 页/5 分钟/模板 + 起始 deck）。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 scripts/selfcheck.py --work /tmp/pres-selfcheck` → **`RESULT: PASS (56 checks)`**（macOS，
   Python 3.12 + `python-pptx` 1.0.x + Pillow；无 LibreOffice，走 Pillow 对象预览）：
   - 抽取：`paper.md` + 自带 2 页 PDF（内置 PDF 回退）均成块；PDF 源 `parse_status=ok`；图/表/数字块
     写入 `inventory.json`；
   - 计划：7 页（title/background/method/result×2/limitations/conclusion），9 条证据全部逐字命中，
     4 条 Q&A，5 分钟 = 300s，`narrative.mainline` 覆盖方法→结果→结论，`must_include=["42%"]`；
   - 建稿：使用模板 `Title Slide` + `Title and Content`；7 页均有备注；6 个证据页脚；
     第 4 页出现 "42%"；图片资产插入右侧且正文自动收窄不重叠；
   - 渲染：`render_report.route=pillow-object-preview`，7 张 PNG（1600×900）可查看；无溢出告警；
   - 组装：`status=ok`，`result.json` 含 `case_id=SYNTH-PRES-01` 与全部契约字段
     （deliverable/evidence_map/render_record/change_log）+ artifacts/sources/limitations；
     `evidence_map.json` 覆盖 7 页；
   - 起始稿改编：`base_deck=starting_deck` 时复用第 1/2 页（旧标题/正文替换、非占位符旧文本框被清理、
     图片保留），新页补齐，最终仍 7 页且可打开；
   - 负例（全部被拒并给出原因）：非逐字引文、页面数字无源（99%）、页数不符、notes 复述 bullets、
     缺 Q&A、缺局限、must_include 未覆盖、时长超限、未知 source_id；计划无效时 `assemble_outputs`
     拒绝组装并写 `result.json.status=failed`。
2. **人工看图**：打开 `out/preview/slide-04.png`（结果页 + 图）与 `slide-06.png`（局限页）核对：
   标题/主张/要点/图/题注/页脚均正常，无重叠截断；期间发现并修复了两个真实问题（有图时正文压图 →
   收窄正文占位符；改宽度导致占位符高度丢失 → 显式设置高度并让渲染器回退），已纳入自检断言。
3. **确定性**：同一 plan 重复构建页数/结构一致；时间戳除外无随机输出。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；本报告不含任何 benchmark 分数；
- 未做本地“基础 Agent vs Skill Agent”对照实验——该对照由平台在固定案例 × 3 次重复上产生；
- 本地无 LibreOffice：真实 PDF/PNG 渲染路线（`soffice --headless`）未在本机实测，只验证了
  Pillow 对象预览路线；`render_deck.py` 对 LibreOffice 路线做了失败回退，`render_record` 会写
  实际路线与限制；
- 模板/起始稿版式处理基于 `python-pptx` 的 placeholder 模型；若模板使用复杂母版（非标准占位符、
  组合形状），`build_deck.py` 会回退加文本框并写 warning，仍需看渲染图确认；
- 隐藏案例输入 schema 未知：`plan.json` 的映射由 Agent 阅读真实材料完成；脚本不替 Agent 选题材、
  写主张或判断证据强度；
- PDF 抽取本地只测了简单文本 PDF（内置回退）；真实环境优先 `pdftotext`/PyMuPDF 等（`probe_env.py`
  探测），扫描件需 OCR 或 harness 自带 PDF 工具。
