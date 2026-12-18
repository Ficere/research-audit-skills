# 交付质量清单（对照 rubric）

每一项都要在最终产物里留下可核查的落点；交付前逐项打勾，不满足的写进 `uncertainties.json` 与 `result.json`。

## 实际效果（40）

| 检查项 | 落点 | 判定 |
|---|---|---|
| 报告目标可检查：页数/时长/结论强度服务于听众（评委/组会/答辩/评审） | `plan.goal`、`audience`、`constraints`；`speaker_notes.md` 开头 | 目标句 + ≥2 条 success_criteria；页数/时长精确匹配 |
| 论文主线完整：研究问题 → 方法 → 结果 → 结论/边界，不按论文目录搬运 | `narrative.arc/mainline`；`slides[].kind` 覆盖 method/result/conclusion | mainline 列出关键页；叙事有取舍说明 |
| 每页唯一主张：标题 + 一句 claim，不是摘要段落照搬 | 每页 `title` + `claim`；`check_plan.py` claim 词数/占位符门禁 | claim ≤28 词、bullet ≤6、整页 ≤110 词 |
| 科学内容与源一致：数字、图表编号、引用与源材料逐字对应 | `evidence[].quote/block/locator`；数字必须出现在源文本 | `check_plan.py` 引文逐字/数字溯源 PASS |
| 图表引用正确：图/表编号、题注、缺失资产如实标注 | `visual`（`ref/block/caption/asset/note`）；页面右侧引用框 | 有 `ref` 的视觉项有 `block`/`asset`/`note` 之一 |
| 讲解备注与页面主张一致且不照读 | `notes`、页脚 `Sources`、`speaker_notes.md` | notes 必填、非 bullets 复述、落到 claim |
| 证据强度与措辞匹配：相关性不写因果、小样本不写共识 | `strength`、`supports`；页脚 `Evidence: ...`；`qa_prep` 口径 | 有证据页均有 strength；弱证据不写 "proves" |
| Q&A 准备：机制/数据/对照/局限的追问与备页 | `slides[].qa` + `qa_prep[]`；`qa_prep.md` | 合计 ≥3 条，答案带证据引文 |
| 模板约束：用给定母版/版式，页数/版式/字体继承模板 | `template_spec.json`、`build_report.json` 的 `layout` 映射 | 无模板时如实记录；版式回退有说明 |
| 导出可打开、可编辑、可复核 | `deck.pptx` + `preview/`（PNG/PDF）+ `render_record.json` + `change_log.json` | `render_deck.py` 产出预览；`assemble_outputs.py` PASS |
| 六方面齐全：论文主线/页结构/图表引用/讲解逻辑/模板约束/导出渲染 | `deck_outline.md` + `evidence_map.json` + `render_record.json` + `change_log.json` | 四个文件互相印证 |

## 使用增益（25）

- 同输入对照时，Skill 路线应比裸 Agent 多出：显式目标/听众适配、逐页 claim、逐字证据映射、
  强度标注、可执行 Q&A、模板版式映射与可复核渲染记录。
- 效率：`extract_materials.py` 一次给出块化原文/图表清单/数字块；`check_plan.py` 在构建前
  拦截引文/页数/时长错误，减少返工页；`build_deck.py` + `render_deck.py` 一条链路出稿出图。
- 可验证：`change_log.json` 记录每页取舍与版式决定；`render_record.json` 记录 deck sha256、
  渲染路线、溢出告警——对照实验可复跑。

## 创新增益（15）

- 听众/目标驱动的页级规划（`goal`/`audience`/`constraints` 进入计划而非口号）。
- 页级证据绑定：每页 claim ↔ 逐字 quote ↔ 块定位 ↔ 强度；构建前硬校验。
- 模板/起始稿复用 + 版式映射 + 旧文本清理，保留机构母版与图形元素。
- 页级时间预算 + 溢出检测 + 对象级预览（无 LibreOffice 时仍能检查版面）。
- Q&A 预演与备用页引用；来源缺口/渲染限制显式化。

## 可靠体验（10）

- 触发：`SKILL.md` 的 name/description 覆盖中英文请求（组会汇报、答辩、评审、slides、deck）。
- 易用：Step 0–6 命令可复制；错误信息给出修法（相近 block 建议、超时/页数/时长修法）。
- 稳定：输入 schema 不固定 → 由 `discover_input.py` 映射；PDF 五级回退；PPTX 构建失败有
  诚实降级；重复运行输出稳定（脚本无随机）。
- 异常：PDF 解析失败/扫描件、图片缺失、模板缺失、起始稿顺序不明、时长不够、字体缺失、
  渲染不可用——都在 `uncertainties.json` 与 `result.json.partial_reasons` 或 `status=partial` 体现。

## 生态贡献（10）

- 文档：`SKILL.md` + `reference/` 4 篇 + `templates/plan.template.json` + `examples/`（合成案例 +
  示例输出，明确标注示例）。
- 可复用：`plan.json` 结构通用；脚本仅标准库（建稿/预览用 python-pptx/Pillow，已探测）；
  换学科/汇报类型只需重填计划。
- 分享：公开 GitHub 目录 + `SUBMISSION.md` 三节 + 自检脚本（正例 + 负例）。

## 最终验收命令

```bash
python3 checks… (见 SKILL.md Step 0–6)
# 必须看到：
#   plan_validation.json  ok=true
#   build_report.json     ok=true
#   render_report.json    ok=true 或如实 partial
#   assemble_outputs.py   RESULT: PASS status=ok|partial
#   result.json           含 case_id 与全部 output_contract 字段
```
