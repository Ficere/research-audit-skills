# 模板、起始 deck 改编与渲染

## 1. 模板与版式（inspect_template.py）

- 模板是真实 `.pptx`：可能含 1 个或多个 master，每个 master 下有 layouts（常见：`Title Slide`、
  `Title and Content`、`Two Content`、`Section Header`、`Title Only`、`Blank`、`Comparison` 等）。
- `inspect_template.py` 打印每个 layout 的名称与占位符类型/序号；plan 的 `layout` 用这些名称。
- `build_deck.py` 的版式匹配：精确 → 忽略大小写 → 互相包含 → 词集合 Jaccard≥0.5；找不到时
  new 模式回退到内容版式（但 P09 会在计划校验阶段先报错）。
- 占位符填充：标题（TITLE/CENTER_TITLE）→ 标题文本；副标题（SUBTITLE）→ 副标题；
  正文（BODY/OBJECT）→ 单栏要点或双栏左右要点；没有正文占位符时加文本框。
  未用的空正文占位符会移除（避免编辑时显示「单击此处添加文本」）。
- 字号：标题按长度 24–继承；要点按条数 14–21 pt（保持可读、避免溢出）；脚注 9 pt 灰色。
- 输出保留 master/layout/theme 关系；每页 `slide_layout.name` 属于模板 master 的 layouts。

## 2. 起始 deck 改编（mode=adapt）

- 以 `starting_deck.pptx` 为底（保留其 master/layout/主题），逐页对应 plan：
  - 现有页的版式与 plan 版式相同（或 plan 未指定 layout）→ **就地改写**：标题/副标题/正文
    文字替换为新内容，空正文占位符移除，脚注/备注更新，旧文字不残留；
  - 版式不同 → 删除旧页并按 plan 版式重建（`recreated_slides` 记录 from/to）；
  - plan 页数多于现有页 → 追加新页（用 plan 版式，`created_slides` 记录）；
  - 现有页多于 plan → 删除多余页（`deleted_starting_slides` 记录）；
  - 最后按 plan 顺序重排幻灯片。
- `change_log.json` 记录：mode/base/template/starting、复用/新建/重建/删除/移除空占位数量。
- `build_state.json` 记录实际 deck 路径、文件名、每页实际版式/标题/是否新建/备注长度/证据数，
  供成品校验与报告使用。

## 3. 渲染路线

1. `render_preview.py` 依次找：`soffice`、`libreoffice`、`unoconv`、
   `/Applications/LibreOffice.app/Contents/MacOS/soffice`、`/usr/bin/libreoffice` 等；
   用 `-env:UserInstallation=file:///tmp/lo_profile_<pid> --headless --convert-to pdf --outdir
   <out>/preview <deck>`（或 unoconv）输出 `<deck>.pdf`。
2. PDF→PNG：`pdftoppm -png -r 110` → `slide_01.png…`；否则 PyMuPDF（fitz）；否则 `sips`
   生成首页 PNG。
3. 页数：PyMuPDF/pypdf 或正则计数 `/Type /Page`；应等于 plan 页数。
4. 没有渲染器：`preview/deck_preview.html` 结构预览（按 plan 渲染标题/要点/讲稿/来源/不确定），
   manifest `status=unavailable`、`preview_mode=structural_html`；`result.status=partial`，
   `uncertainty.preview` 与 `limitations` 写明。**不伪造 PDF/PNG。**
5. 所有尝试记录在 manifest 的 `attempts`（渲染器/rc/stderr 摘要）——便于排查。

## 4. 成品门禁（validate_deck.py --work … --output …）

- P10：deck 存在、zip 有效；python-pptx 可打开时检查页数、版式属于 master、每页标题文本
  出现在 deck 中、每页 notes 非空且与 plan 前 60 字一致、含证据/不确定性的页有 `SourceFooter`。
- P11：render_manifest 与 deck 页数一致；rendered 必须有 PDF 且 pages=页数；unavailable 必须
  有结构预览（warning 而非 error）。
