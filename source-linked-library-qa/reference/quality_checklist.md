# Quality checklist (mirrors the scored dimensions)

## 实际效果 (40)

- [ ] 多文件检索：问题有实际检索记录（`search_log.json`），命中带版本状态；空结果也留痕。
- [ ] 带来源引用的问答：每个 claim 有引用；`quote` 逐字来自索引块；`answer` 里的数字/结论
      都能在引用中找到；`support` 区分 direct/inferred/uncertain。
- [ ] 证据回链：引用带 `file`、`version`、`version_status`、`locator`（`文件#bNNNN`/`#pN`）、
      `doc_id`；`citations.json` 与 `evidence_map.json` 可逐条核对。
- [ ] 版本与别名：`version_graph.json` 有 logical groups、版本列表、current 候选、supersedes
      边、alias_map；现行问题引用现行版；旧版/草稿引用标 `historical_context=true` 且答案
      说明历史；重复副本归组并有 canonical。
- [ ] 缺失与权限：`not_in_library`/`insufficient_evidence` 有 `looked_for` + `missing` 且
      有检索记录；`unreadable` 点名受限文件；受限/不可读文件没进索引、没被引用。
- [ ] 冲突：`conflict_notes`（同题多版本）与 `answers.conflicts[]`（输入声明冲突时）
      有描述、处置、定位；回答说明哪个版本现行。
- [ ] 清单/元数据：`inventory.json` 覆盖每个文件（含 control/metadata 的 kind）、哈希、
      版本、状态来源、别名、重复、权限；行政版本备注行有定位。
- [ ] 操作证据：`library_ops.json` 记录 copy/classify/dedupe/alias_resolve/skip_unreadable
      的结果与证据；恢复目录 `recovered/` 存在；失败/跳过原因清楚。
- [ ] 六维覆盖：文件类型（文本/CSV/JSON/HTML/DOCX/PDF 路线）、元数据字段、目录层级、
      重复文件、版本差异、权限与来源都在清单或报告中有体现。
- [ ] `verify_answers.py` → `RESULT: PASS`；他人可按 `locator` 复跑核对。

## 使用增益 (25)

- [ ] 固定 3 案例无关的流程被固化为命令：发现 → 盘点/版本图 → 恢复/整理 → 索引 → 检索
      → 写回答 → 门禁 → 组装。
- [ ] 减少人工核对：哈希/重复组/别名/版本状态/不可读问题自动汇总；引用逐字校验与版本
      规则自动检查，避免引用到被替代版或受限文件。
- [ ] `SUBMISSION.md` 说明如何在相同输入上对照基础 Agent 与本 Skill（引用错误数、版本
      错误、缺失说明完整度由实际记录对比，不自造分数）。

## 创新增益 (15)

- [ ] 逐字引用门禁 + 版本规则（current-only、历史引用标记、混合版本冲突说明）把
      "看上去合理"的回答变成可机检的证据回链。
- [ ] 版本图 + 别名解析 + 行政备注行定位 + 重复组 canonical 选择，处理真实资料库的
      多版本/别名/副本混乱。
- [ ] 缺失证据分级（not_in_library / insufficient_evidence / unreadable / partial）与
      受限文件"只登记不引用"，避免把缺证写成事实。
- [ ] 恢复/整理操作在副本上执行并记录（不破坏 `/input`），支持 `repair_plan.json`
      覆盖/排除/补别名，操作可回放。

## 可靠体验 (10)

- [ ] 触发条件/不适用在 `SKILL.md` 开头；输入契约、状态枚举、引用格式清楚。
- [ ] 权限不足、空目录、文件不可读、扫描件无文本、PDF 无提取器、版本冲突、别名未解析、
      检索为空都有降级路径与诚实标注。
- [ ] 换文件类型/目录规模/重复版本可重复使用；无案例硬编码；重复运行同一回答得到一致的
      校验结果。
- [ ] 错误信息定位到具体 citation/claim/question，便于修复。

## 生态贡献 (10)

- [ ] `SKILL.md` + `reference/` + `templates/` + `examples/` + `SUBMISSION.md` 完整。
- [ ] 模板（answers/evidence 结构、恢复布局、操作记录）可被他人复用；合成资料库在
      `examples/README.md` 标注非正式案例。
- [ ] `GITHUB_URL.txt` 指向公开作品目录；`scripts/selfcheck.py` 可一键复验。
- [ ] 限制与维护：只查所给资料库、未联网、未读取受限内容、未复现平台隐藏案例。
