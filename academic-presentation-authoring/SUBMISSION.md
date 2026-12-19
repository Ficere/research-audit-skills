# SUBMISSION — academic-presentation-authoring（学术汇报：组织页面，也保留证据映射）

作品：**academic-presentation-authoring**（`SKILL.md` + `scripts/` + `reference/` + `templates/` + `examples/`）
公开链接：https://github.com/Ficere/research-audit-skills/tree/main/academic-presentation-authoring

## 好任务

**真实问题**：把论文/研究材料变成组会、答辩或课程汇报，常见毛病是信息堆叠、重点不突出、
图表与结论不一致、模板适配困难、现场讲不连贯、每页内容说不出出自论文哪一张图/哪一节；
组织方还可能给出固定模板（master/layout 体系）、一份需要改编的起始 deck、固定受众/时长/
页数，以及「每页保留来源定位与不确定性」的规则。手工做既慢又容易在改版时丢失模板或把
旧内容残留；现有 Agent 常直接生成一段大纲或 Markdown，而不是可编辑、符合模板、带讲稿和
证据映射的 PPTX。

**为什么值得做**：可交付的学术汇报必须同时满足——**基于模板可编辑**（master/layout 复用、
文字在占位符/文本框中，不是图片）、**围绕主线**（标题页→问题/方法→结果→限制→结论，每页
一个主张、固定页数与时长）、**可追溯**（每页来源定位+逐字引文+关键数字核对）、**诚实**
（限制与不确定性显式写在页面/备注/脚注）、**可复核**（导出渲染/结构预览、页级证据映射、
模板与改动记录、可重跑）。本 Skill 把这套流程固化为可校验、可重复的路径；平台用 3 个固定
案例比较基础 Agent 与加载 Skill 的实际结果。

**边界**：不做论文写作/投稿、系统综述、数据再分析；不编造材料中没有的数据/引用；不把 PPT
做成图片或 HTML 交付稿；不提供预置答案。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、10 条不变量、运行契约、
Step 0–7 可复制命令、P01–P11 FAIL 修法表、异常/降级表），读后可独立照做。

**文件清单**（提交包全部为文本：md/json/py/csv/html/txt，无二进制、无符号链接；PPTX/PDF/PNG
只在运行时生成）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、规则、校验修法、限制 |
| `scripts/probe_env.py` | 探测 python-pptx、LibreOffice/soffice/unoconv、pdftoppm/PyMuPDF/sips |
| `scripts/read_case.py` | 受众、时长、页数、模板/起始 deck（按名称/提示分类）、材料（S1..）、规则/约束、契约 |
| `scripts/extract_sources.py` | 材料→分段块（`block_id`；PDF 带 `page`）+ 来源清单 + 抽取报告 |
| `scripts/grep_sources.py` | 按关键词/正则/来源找候选原文句，打印逐字句 + block/page 定位 |
| `scripts/inspect_template.py` | 列出模板 master/layouts/占位符与起始 deck 现有页（layout/文字/备注） |
| `scripts/validate_deck.py` | P01–P09 计划门禁（页数/时长/要点/逐字证据/数字/不确定性/来源/版式）+ P10–P11 成品与渲染门禁 |
| `scripts/build_deck.py` | 用 python-pptx 基于模板/起始 deck 生成可编辑 PPTX（new/adapt）：占位符填充（标题/副标题/单栏/双栏）、空占位移除、来源+不确定脚注 `SourceFooter`、逐页讲稿备注、顺序重排、改动记录（复用/新建/重建/删除） |
| `scripts/render_preview.py` | LibreOffice→PDF（+pdftoppm/PyMuPDF/sips→PNG）；无渲染器时按 plan 生成结构预览 HTML，状态诚实标 unavailable |
| `scripts/assemble_outputs.py` | 组装 slide_evidence_map(JSON/CSV)、source_map、template_report、notes.md、deck_plan、change_log、render_manifest、presentation_report、validation_report、run_notes、`result.json`（契约映射） |
| `scripts/common.py` | 通用 I/O、哈希、HTML 文本 |
| `scripts/selfcheck.py` | 合成案例端到端 + 10 个负例（运行时生成模板/起始 deck/PDF 材料） |
| `reference/*.md` | `deck_plan.json` schema 与 P01–P11 规则；模板/起始 deck 改编与渲染；页级证据/不确定规则；交付清单 |
| `templates/deck_plan.template.json` | plan 骨架 |
| `examples/synthetic_case/` | 自造材料 + case + 合成 plan（模板/起始 deck 运行时生成） |
| `examples/example_output/` | 合成案例运行产物（文本部分；**示例**，非正式案例答案） |

**关键设计（针对评分点）**：

- **模板真实复用 & 可编辑**：读取模板/起始 deck 的真实 layouts 与占位符；标题/副标题/正文/双栏
  写入占位符（无占位时文本框），保留 master/layout/theme；`template_report.json` 记录所有可用
  版式与实际使用版式；`P10` 用 python-pptx 重新打开成品逐项核对页数/版式/标题/备注/脚注。
- **起始 deck 改编**：`mode=adapt` 沿用起始 deck 的 master/layout，版式匹配的现有页就地改写
  （旧文字不残留）、版式不同的页重建、多出的页新建、多余旧页删除、按 plan 重排；
  `change_log.json` 记录每一步；selfcheck 实测 3 页起始 deck → 5 页成品（复用 3 + 新建 2）。
- **主线与约束**：`slide_count` 硬约束；讲稿时长估算（中文 220 字/分 + 英文 130 词/分）落在
  `[0.5×,1.05×] duration_min`；P04 限制要点数量/长度防止堆叠；必须有 title、content、
  limitations 页。
- **页级证据映射**：每个内容/限制页 ≥1 条 evidence（source/locator/quote/supports）；引文在
  其 page/block 块文本中逐字命中（先空白归一化，再宽松匹配）；`key_numbers` 必须在引文中；
  `slide_evidence_map.json/.csv` 与 `source_map.json` 可独立复核。
- **不确定性显式**：每内容页 `uncertainty` + 顶层 `limitations` + 必须有 limitations 页；
  脚注写入页面、`notes.md` 与报告；未用材料写 `sources_not_used` 原因。
- **渲染可核对**：LibreOffice→PDF→PNG 并核对页数=页数；无渲染器时不伪造，写结构预览 HTML +
  manifest `unavailable` + `result.status=partial` + limitations 说明。
- **输出契约**：契约里的 `.pptx` 文件名提示决定成品名；`result.json` 含 `case_id` 与全部契约
  键（真实非空相对路径）；未知键写摘要 JSON 保证非空。

**最小调用示例**（合成输入，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/inspect_template.py" --work "$W"
python3 "$SKILL/scripts/grep_sources.py" --work "$W" --query "retention 30 days"
# 写 $W/deck_plan.json（页面主线/讲稿/页级证据/不确定性/版式）
python3 "$SKILL/scripts/validate_deck.py" --work "$W"
python3 "$SKILL/scripts/build_deck.py" --work "$W" --output "$O"
python3 "$SKILL/scripts/render_preview.py" --work "$W" --output "$O"
python3 "$SKILL/scripts/validate_deck.py" --work "$W" --output "$O"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

复现（需 python-pptx，如打包 runtime python）：
`PYTHONDONTWRITEBYTECODE=1 python3 scripts/selfcheck.py --work work` → `RESULT: PASS (38/38 checks)`。

**适用条件**：`/input` 有 `case.json`（受众/时长/页数/模板或起始 deck 提示/契约）+ 可读材料
（PDF/HTML/文本/DOCX）+ 模板 `.pptx`（可选起始 deck）；运行时提供 python-pptx（`probe_env`
先报告）；复杂版式/图表模板以文本占位符替换为主。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `PYTHONDONTWRITEBYTECODE=1 <bundled-python-with-pptx> outputs/scripts/selfcheck.py --work work`
   → **`RESULT: PASS (38/38 checks)`**（macOS，Python 3.12.14 + python-pptx 1.0.2；本机无
   LibreOffice，渲染走诚实降级）。合成案例：运行时生成默认模板（11 个版式）+ 3 页起始 deck
   （Title Slide / Title and Content / Two Content）；`paper.txt` 转 1 页 PDF（4 个文本块）；
   case 要求 8 分钟 / 5 页；plan = 标题 + 问题与设计 + 干预与结果（双栏）+ 限制 + 结论，
   6 条逐字引文、每页讲稿与 uncertainty、3 条 limitations。
2. 发现/抽取/模板：`paper.pdf` → 1 页 4 块（引文块带 page=1）；`inspect_template` 列出 11 个
   版式与起始 3 页（含旧标题/双栏版式）；受众/8 分钟/5 页/3 条规则/3 条约束解析成功。
3. 计划校验：P01–P09 全过；6 条证据、讲稿预计 5.58 分钟（8 分钟目标的 0.5×–1.05× 内）。
4. **adapt 构建**：复用起始 3 页（就地替换旧标题/正文/备注）+ 新建 2 页，成品 5 页，
   版式序列 `Title Slide / Title and Content / Two Content / Title and Content / Title and Content`；
   标题与 plan 一致、5 页全有讲稿、内容页有 `来源: S1 p.1` + `不确定:` 脚注。
5. 渲染：本机无 LibreOffice → `render_manifest.status=unavailable`、`preview_mode=structural_html`，
   生成 `preview/deck_preview.html`；`result.status=partial` 并在 uncertainty/limitations 注明
   （**不伪造 PDF/PNG**）。有 LibreOffice 的环境会走 soffice→PDF→pdftoppm/PyMuPDF/sips→PNG 并
   核对页数（该真实渲染路径本地无法验证，已在限制中说明）。
6. 成品校验/组装：P10–P11 PASS（12/12 checks，1 warning=渲染降级）；`result.json` 含
   `case_id=SYN-PPT-001` 与 8 个契约键（`presentation`→`deck_final.pptx`、`speaker_notes`→
   `speaker_notes.md`、`slide_evidence_map`→json、`source_map`、`template_report`、
   `render_manifest`、`presentation_report`、`result`）；summary 报 5 页 / 6 条 exact 证据 /
   uncertainty 页 4 页；双栏页 2 条 exact 引文；`template_report` 记录 11 个版式与 5 个使用
   版式；报告含 `S1 p.1`、限制表、改动记录与复跑命令。
7. **10 个负例全部被拒**：页数不符→P02；引文改数字→P05（+P06）；讲稿清空→P01；缺 uncertainty→
   P07；数字不在引文→P06；版式名不存在→P09；材料未使用未说明→P08；无限制页→P07；内容页
   无证据→P05；成品 deck 缺失→P10。

**尚未验证 / 限制（如实说明）**：

- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；未做本地“基础 Agent vs Skill Agent”
  对照——由平台在固定案例 × 3 次重复上产生；本包提供可复跑流程、合成自检与可复算的校验。
- 真实 LibreOffice 渲染路径（soffice→PDF→PNG、页数核对）在本机无可执行文件，未能本地实测；
  代码按多路线（soffice/libreoffice/unoconv/macOS 应用 + pdftoppm/PyMuPDF/sips）实现并在
  manifest 记录尝试结果；无渲染器时诚实降级为结构预览。
- 隐藏案例的模板版式名/占位符结构/材料格式未知：`inspect_template.py` 先列出真实版式，
  `build_deck.py` 对版式名做精确→包含→词集相似度匹配；复杂 SmartArt/图表占位符只做文本
  替换，不重绘图表。
- 讲稿时长为估算启发式（中文 220 字/分 + 英文 130 词/分）；要点数量/长度阈值为可读性启发式。
- 本文件与示例输出不含任何隐藏案例内容或 benchmark 分数；`examples/example_output/` 只含
  文本产物（成品 PPTX 与渲染图为运行时生成）。
