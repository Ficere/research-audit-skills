# 交付前检查清单

## A. 案例与材料
- [ ] 已完整读 `task.md`；`audience`/`duration_min`/`slide_count`/模板/起始 deck 均确认。
- [ ] `inspect_template.py` 列出了模板版式；plan 的 layout 用的是真实名称。
- [ ] 材料已抽取为块（PDF 带 page）；证据引文逐字来自块文本（用 grep 的输出）。

## B. 页面主线与设计
- [ ] 页数 = `slide_count`；有标题页、内容页、限制/不确定性页（+可选结论页）。
- [ ] 每页一个主张；要点 ≤6 条（硬上限 8）、每条 ≤300 字；双栏页左右各 2–4 条。
- [ ] 每页讲稿非空；预计总时长落在 [0.5×, 1.05×] `duration_min`。
- [ ] 关键数字都能在本页引文中找到；无编造数字/引用/结论。

## C. 证据与不确定
- [ ] 每个内容类页有 ≥1 条 evidence：source/locator/quote/supports 齐全；引文逐字命中。
- [ ] 每个内容类页有 `uncertainty`；顶层 `limitations` 非空；有 limitations 页。
- [ ] 未引用材料在 `sources_not_used` 写明原因。

## D. 构建与渲染
- [ ] `mode` 与是否存在 starting deck 相符（adapt 时复用/更新起始 deck 的 master/layout）。
- [ ] `build_deck.py` 成功；`change_log.json` 记录复用/新建/重建/删除。
- [ ] `render_preview.py` 已执行：有渲染器时 PDF 页数=页数（+PNG）；无渲染器时结构预览 +
      manifest=unavailable + result.status=partial + limitations 说明。
- [ ] `validate_deck.py --work --output` 输出 `RESULT: PASS`。

## E. 契约与提交
- [ ] `result.json` 含 `case_id` 与全部 `output_contract` 键，值为真实非空相对路径文件。
- [ ] 成品 PPTX 文件名符合契约提示；可编辑（文字在占位符/文本框中）、备注齐全、有脚注。
- [ ] `slide_evidence_map`、`source_map`、`template_report`、`notes.md`、报告均存在且一致。
- [ ] 提交包 outputs 只含文本（PPTX/PDF/PNG 只在运行时生成，不放进示例/技能包）。

## F. 常见 FAIL → 修法
| 检查 | 症状 | 修法 |
|---|---|---|
| P02 | 页数不符 | 增删页到 case 要求并同步 slide_count |
| P03 | 时长超/太短 | 增删讲稿字数 |
| P04 | 要点太多/太长/空 | 拆分/压缩 |
| P05 | 证据缺/引文不逐字/locator 错 | 用 grep 重新取句和定位 |
| P06 | 数字不在引文 | 删数字或换有该数字的引文 |
| P07 | 缺限制页/uncertainty/limitations | 补限制页与每页 uncertainty |
| P08 | 材料未使用未说明 | 加证据或写 sources_not_used |
| P09 | 版式名不存在 | 用 inspect_template 输出名 |
| P10 | deck 页数/标题/备注/脚注不符 | 改 plan 后重跑 build_deck |
| P11 | 渲染失败/缺 PDF/页数不符 | 看 render_manifest.attempts；无渲染器时接受结构预览 warning |
