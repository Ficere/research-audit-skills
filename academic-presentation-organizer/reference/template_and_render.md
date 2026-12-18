# 模板、起始稿与渲染：怎么用、怎么降级

## 1. 先认清输入里的 Office 文件

`discover_input.py` 会把 `.pptx/.potx/.ppt` 放进 `template_or_deck`；它可能是：

- **模板**（master/layout/theme 为主，可能 0 页或自带示例页）→
  `python3 scripts/analyze_template.py --work "$W" --role template /input/xxx.pptx`
- **起始稿**（已有若干内容页，需要在其上编辑/替换）→
  `--role starting_deck`；可两个都跑，先看 `template_spec.json` / `starting_deck_spec.json` 的
  `layouts[]`、`existing_slides[]`、`theme` 再决定 `constraints.base_deck`。
- 若只给一个 pptx：看它 `existing_slides` 是否有实质内容——有内容且题面要求“编辑/改编给定稿”
  就用 `starting_deck`；否则当 `template`。命名无法判断时，以 `task.md`/`case.json` 的文字为准。

`analyze_template.py` 会给出：

- `slide_size`（宽高 EMU/英寸、比例 16:9 / 4:3 / custom
- `layouts[]`：`index/name/placeholders[{idx,type,name,x,y,w,h}]`、`has_title`
- `masters[]`、`placeholder_types`、`theme.fonts_major/fonts_minor/colors`
- `existing_slides[]`：`layout`、`texts`、`notes`、`shape_count`、`has_pictures`、`has_tables`
- 没有 `python-pptx` 时退化为 `route=zip-xml-fallback`（只有页数与文字），此时仍可写 plan，
  但 `build_deck.py` 需要 python-pptx；先按 `env_report.json` 的提示安装或换解释器。

## 2. plan 里怎么指定版式

- `slides[].layout` 填 `template_spec.json` 的 `layouts[].name`（大小写不敏感、子串匹配）。
- 不填则按 `kind` 回退：`title`→第一个标题版式；`section`→含 section 的版式；`result` 且
  `visual.kind=figure/table`→ two content/picture；其余→ title and content。回退会写入
  `build_report.json.warnings`，严格评审会看“是否用了模板版式”，所以能用确切版式名就用。
- **起始稿改编**：`constraints.base_deck="starting_deck"`，每个计划页用 `source_slide` 指定
  复用第几页（1 起）。复用页保留图片/图形/背景，只替换标题/正文占位符并删除非占位符旧文本框；
  未引用的原页会被移除；计划页顺序即最终顺序。没有 `source_slide` 的计划页会用版式新建。

## 3. 建稿（`build_deck.py`）

- 模板模式：打开模板 → 删除原示例页（保留 master/layout/slideLayouts/theme）→ 按计划添加页。
- 每页内容：标题占位符 = `title`；正文占位符 = 加粗 `claim` 段 + 各 `bullets`；无正文占位符时
  加文本框（标题页除外）。
- 页脚：来源定位 + 证据强度（小号灰字，命名 `EvidenceFooter`）。
- 视觉：`visual.asset` 存在 → 右侧插图 + 题注；不存在 → 右侧引用框（`ref` + `caption` +
  `note`，资产缺失写明）。**不要为了有图而编造图片**。
- 备注：讲稿 + `[Evidence]` 引文列表 + `[Strength]` + `[Visual]` + `[Q&A cues]`。
- 输出 `work/deck.pptx` + `work/build_report.json`（每页 layout、是否复用起始页、替换掉的旧文本
  形状数、shape 数、footer、time）。
- 无 `python-pptx`：直接失败并打印安装提示（`python3 -m pip install --quiet python-pptx`），
  不写假 pptx；此时 assemble 会拒绝并写 `result.json.status=failed`，如实报告 limitation。
- 没有 template 也没有 starting deck：`base_deck=none` 用空白默认模板建稿，并在 warnings 记录
  “未继承模板”，评审时应说明。

## 4. 渲染与自检（`render_deck.py`）

路线优先级（`env_report.json.preview_renderer` 可预知）：

1. `soffice/libreoffice --headless --convert-to pdf` → PDF；有 `pdftoppm` 或 `fitz` 再转 PNG。
   → `route=libreoffice+pdftoppm|pymupdf`（或 `libreoffice-pdf-only`，此时 PNG 用 Pillow 对象预览）。
2. 无 LibreOffice 但有 Pillow+python-pptx → **对象级预览**：按真实 slide/shape 的 EMU 坐标、字号、
   颜色、填充、图片、表格绘制 PNG（`route=pillow-object-preview`）。它是检查辅助，不是像素级
   PowerPoint 渲染，`render_report.json.note` 会写明。
3. 都没有 → `preview.html` 文本预览（`ok=false`, `route=html-text-preview`），assemble 会把
   status 降为 `partial` 并记录原因。

同时做**溢出告警**：用几何估算每个文本形状的行高总和 vs 形状高度，>1.12 倍报警（`overflow_warnings`）。
有告警时：减少 bullets / 缩短 claim / 把细节移到 notes / 调低 `time_sec` 无关——改 plan 后重建。

**人要看图**：渲染后至少打开第一页、证据最多页、视觉页检查：标题是否被截断、正文是否压住页脚、
文字是否重叠、中文是否缺字（字体探测见 `env_report.json.fonts`）、图片是否拉伸。把发现的问题
记进 `plan.json` 的 `change_log`/`uncertainties` 或修掉后重跑 4 步。

## 5. 版本记录（`render_record.json` / `change_log.json`）

- `render_record.json`：`deck_sha256`、`route`、`pdf`、`images[]`（slide 序号 → 文件）、
  `font_file`、`overflow_warnings`、`template{file,sha256,slide_size,layouts,theme_fonts}`、
  `version{skill,built_at,slides,base_deck,python,python_pptx}`。
- `change_log.json`：plan 的 `change_log[]` + 每次构建的版式决定/起始页复用/清理旧文本形状数 +
  渲染路线。**不要手改这些文件**，重新跑脚本即可（日期字段由脚本生成）。
