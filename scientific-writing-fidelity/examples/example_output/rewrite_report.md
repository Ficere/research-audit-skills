# 科研写作保真改写报告：AI 特征如何改得更好

- **case_id**: `SELF-RW-01`
- **状态 (status)**: `success`
- **生成时间 (UTC)**: 2026-12-17T11:47:38Z
- **原稿**: `C01_synthetic.docx`（sha256=7f2f795d7ec620d8…，段落 12，编号目标 8）

## 1. 摘要

- 处理目标 8/8 段；改写 7 段，保留原句 1 段；校验错误 0，警告 3。
- AI 特征指标（全部目标合计）：套话命中 6 → 1；字符数 683 → 604。
- 仅处理编号段落（E01–E08），未编号上下文段落不改；每段替换稿与保真核对表见第 3、4 节及 `replacement_text.md` / `fidelity_checklist.*`。

## 2. 目标段与改写摘要

| 目标 | 段落 | 处理 | 字符 | 套话 | 处理的 AI 特征 | 置信度 |
|---|---|---|---|---|---|---|
| E01 | p004 | 保留原句 | 72→72 | 1→1 | 按约定保留原句（已清楚） | high |
| E02 | p005 | 已改写 | 107→86 | 1→0 | 套话（值得注意的是）; 重复（仍需进一步研究） | high |
| E03 | p006 | 已改写 | 62→54 | 0→0 | 重复表述（温差范围） | high |
| E04 | p007 | 已改写 | 46→43 | 0→0 | 冗余（假设…将于…加以检验） | high |
| E05 | p008 | 已改写 | 78→73 | 0→0 | 套式（e.g.）; 冗余（如何进行） | high |
| E06 | p009 | 已改写 | 59→55 | 0→0 | 冗余连接词 | high |
| E07 | p010 | 已改写 | 60→37 | 3→0 | 套话（综上所述）; 拔高表态（新思路/重要意义） | high |
| E08 | p011 | 已改写 | 199→184 | 1→0 | 机械开头（In conclusion） | high |

## 3. 逐段前后对照

### E01（p004）

- **编辑目标/委托**: E01 已清楚时可原样保留并说明理由，或作等义且有实际改善的轻改。
- **原稿**:
  > E01 随着城市化进程的不断深入，城市热岛效应日益受到广泛关注。本研究拟在2026年7月至9月于3个采样点开展观测，评估绿地覆盖率与地表温度之间的关系。
- **改写稿**:
  > E01 随着城市化进程的不断深入，城市热岛效应日益受到广泛关注。本研究拟在2026年7月至9月于3个采样点开展观测，评估绿地覆盖率与地表温度之间的关系。
- **保留原句理由**: 该段已清楚交代拟开展的时间、采样点与评估目标，按 E01 约定原样保留并说明理由。
- **处理的 AI 特征**: 按约定保留原句（已清楚）
- **保真要点**: 2026年7月至9月、3个采样点、观察目标不变; 研究状态为拟开展
- **风格指标变化**: 字符 0；句数 0；套话 0；重复 5-gram 0；名词化 0；长度比 1.0

### E02（p005）

- **编辑目标/委托**: E02 删除‘值得注意的是’套话与重复的‘仍需进一步研究’，保留相关系数、p 值、样本量、引文与可能性措辞。
- **原稿**:
  > E02 值得注意的是，绿地覆盖率与地表温度呈显著负相关（r = -0.62，p = 0.008，n = 36），这可能提示绿地具有降温作用（Li et al., 2023）。然而，绿地覆盖率与地表温度的关系仍需进一步研究。
- **改写稿**:
  > E02 绿地覆盖率与地表温度呈显著负相关（r = -0.62，p = 0.008，n = 36），提示绿地可能具有降温作用（Li et al., 2023）。该关系的机制仍需验证。
- **处理的 AI 特征**: 套话（值得注意的是）; 重复（仍需进一步研究）
- **保真要点**: r=-0.62、p=0.008、n=36 与显著负相关; Li et al., 2023 引文落点; ‘可能提示’的推断强度
- **风格指标变化**: 字符 -21；句数 0；套话 -1；重复 5-gram 0；名词化 0；长度比 0.804

### E03（p006）

- **编辑目标/委托**: E03 压缩括号内重复的‘温差范围’，保留 10%、0.8°C、0.3–1.2°C、3 个采样点。
- **原稿**:
  > E03 已有研究表明，绿地覆盖率每提高10%，地表温度平均降低0.8°C（温差范围0.3–1.2°C）。该结果在3个采样点中均一致。
- **改写稿**:
  > E03 已有研究表明，绿地覆盖率每提高10%，地表温度平均降低0.8°C（0.3–1.2°C）；3个采样点结果一致。
- **处理的 AI 特征**: 重复表述（温差范围）
- **保真要点**: 10%、0.8°C、0.3–1.2°C、3 个采样点; ‘已有研究表明’的证据来源
- **风格指标变化**: 字符 -8；句数 -1；套话 0；重复 5-gram 0；名词化 0；长度比 0.871

### E04（p007）

- **编辑目标/委托**: E04 把‘假设/将于’的待验证状态保留，改写为更紧凑的表述。
- **原稿**:
  > E04 本研究假设绿地覆盖率与地表温度的关系受树冠密度调节，并将于2027年开展双因子实验加以检验。
- **改写稿**:
  > E04 本研究假设树冠密度调节绿地覆盖率与地表温度的关系，并拟于2027年开展双因子实验检验。
- **处理的 AI 特征**: 冗余（假设…将于…加以检验）
- **保真要点**: ‘假设’与‘拟于2027年’的待验证状态; 双因子实验
- **风格指标变化**: 字符 -3；句数 0；套话 0；重复 5-gram 0；名词化 0；长度比 0.935

### E05（p008）

- **编辑目标/委托**: E05 删除 e.g. 套式、保留‘为例’示例状态与‘尚未验证’的状态。
- **原稿**:
  > E05 我们以2024年7月的36景Landsat影像为例（e.g., scene_01–scene_36），说明如何进行地表温度反演；该方法尚未在冬季数据上验证。
- **改写稿**:
  > E05 我们以2024年7月的36景Landsat影像（例如 scene_01–scene_36）为例，说明地表温度反演流程；该方法尚未在冬季数据上验证。
- **处理的 AI 特征**: 套式（e.g.）; 冗余（如何进行）
- **保真要点**: 2024年7月、36景Landsat影像; ‘为例’的示例状态; ‘尚未验证’
- **风格指标变化**: 字符 -5；句数 -2；套话 0；重复 5-gram 0；名词化 0；长度比 0.936

### E06（p009）

- **编辑目标/委托**: E06 保留 Smith 等人（2019）的引文归属、12 个样点与‘未控制高程’的否定。
- **原稿**:
  > E06 Smith等人（2019）报告了类似的相关关系，但该研究仅包含12个样点，且未控制高程；因此，其结论的外推应保持谨慎。
- **改写稿**:
  > E06 Smith等人（2019）报告了类似的相关关系，但该研究仅有12个样点且未控制高程，因此其结论外推应保持谨慎。
- **处理的 AI 特征**: 冗余连接词
- **保真要点**: Smith等人（2019）归属; 12个样点; 未控制高程的否定; 仅……的限定
- **风格指标变化**: 字符 -4；句数 0；套话 0；重复 5-gram 0；名词化 0；长度比 0.932

### E07（p010）

- **编辑目标/委托**: E07 删除‘综上所述’‘提供了新的思路’‘具有重要的理论与实践意义’等拔高表态，把未来工作说得具体。
- **原稿**:
  > E07 综上所述，本研究为城市绿地规划提供了新的思路，具有重要的理论与实践意义。未来我们将把树冠密度纳入模型，以检验其调节作用。
- **改写稿**:
  > E07 本研究结果可供城市绿地规划参考。未来将把树冠密度纳入模型，检验其调节作用。
- **处理的 AI 特征**: 套话（综上所述）; 拔高表态（新思路/重要意义）
- **保真要点**: 未来将纳入树冠密度模型（仍为计划）
- **风格指标变化**: 字符 -23；句数 0；套话 -3；重复 5-gram 0；名词化 0；长度比 0.617

### E08（p011）

- **编辑目标/委托**: E08 删除 In conclusion 机械开头，保留 demonstrate/causes/proves/always 的原有强度与引文。
- **原稿**:
  > E08 In conclusion, our results demonstrate that green cover causes a 15% reduction in land surface temperature (Wang & Lee, 2021); this finding proves that greening interventions always reduce heat risk.
- **改写稿**:
  > E08 Our results demonstrate that green cover causes a 15% reduction in land surface temperature (Wang & Lee, 2021); this finding proves that greening interventions always reduce heat risk.
- **处理的 AI 特征**: 机械开头（In conclusion）
- **保真要点**: 15%、(Wang & Lee, 2021)、causes/proves/always 的强度
- **风格指标变化**: 字符 -15；句数 0；套话 -1；重复 5-gram 0；名词化 0；长度比 0.925

## 4. 保真核对表

| 目标 | 核对类别 | 结论 | 原稿依据 | 改稿依据 | 备注 |
|---|---|---|---|---|---|
| E01 | 事实与数据（数字/单位） | preserved | numbers=['2026', '7', '9', '3']; units=[] | numbers=['2026', '7', '9', '3']; units=[] |  |
| E01 | 研究状态（计划/假设/示例/已完成） | preserved | status={'PLANNED': ['拟']} | status={'PLANNED': ['拟']} |  |
| E01 | 引文与归属 | not_applicable | no citations in this passage | — |  |
| E01 | 证据关系与论断强度 | preserved | hedges=[]; strong=[]; causal=[] | hedges=[]; strong=[]; causal=[] |  |
| E01 | 否定、条件与范围 | preserved | negation=['不']; scope=[] | negation=['不']; scope=[] |  |
| E01 | 术语、单位与锁定文本 | preserved | acronyms=[]; units=[]; locked=[] | acronyms=[]; units=[] |  |
| E01 | 编辑范围（仅该编号段） | preserved | target=E01; paragraph=p004 | replacement keeps only this target |  |
| E01 | 去 AI 味改写效果 | not_applicable | chars=72, boilerplate=1, repeat5=0, nominal=0 | chars=72, boilerplate=1, repeat5=0, nominal=0 | original kept: 该段已清楚交代拟开展的时间、采样点与评估目标，按 E01 约定原样保留并说明理由。 |
| E02 | 事实与数据（数字/单位） | preserved | numbers=['.62', '.008', '36', '2023']; units=[] | numbers=['.62', '.008', '36', '2023']; units=[] |  |
| E02 | 研究状态（计划/假设/示例/已完成） | preserved | status={} | status={} |  |
| E02 | 引文与归属 | preserved | pairs=[('li', '2023')]; numeric=[] | pairs=[('li', '2023')]; numeric=[] |  |
| E02 | 证据关系与论断强度 | preserved | hedges=['可能', '提示', '相关']; strong=['显著']; causal=[] | hedges=['可能', '提示', '相关']; strong=['显著']; causal=[] |  |
| E02 | 否定、条件与范围 | preserved | negation=[]; scope=[] | negation=[]; scope=[] |  |
| E02 | 术语、单位与锁定文本 | preserved | acronyms=[]; units=[]; locked=[] | acronyms=[]; units=[] |  |
| E02 | 编辑范围（仅该编号段） | preserved | target=E02; paragraph=p005 | replacement keeps only this target |  |
| E02 | 去 AI 味改写效果 | preserved | chars=107, boilerplate=1, repeat5=0, nominal=0 | chars=86, boilerplate=0, repeat5=0, nominal=0 | chars 107->86; boilerplate 1->0; repeated 5-grams 0->0; nominalization 0->0 |
| E03 | 事实与数据（数字/单位） | preserved | numbers=['10', '.8', '.3', '1.2', '3']; units=['%', '°C'] | numbers=['10', '.8', '.3', '1.2', '3']; units=['%', '°C'] |  |
| E03 | 研究状态（计划/假设/示例/已完成） | preserved | status={} | status={} |  |
| E03 | 引文与归属 | not_applicable | no citations in this passage | — |  |
| E03 | 证据关系与论断强度 | preserved | hedges=[]; strong=[]; causal=[] | hedges=[]; strong=[]; causal=[] |  |
| E03 | 否定、条件与范围 | preserved | negation=[]; scope=[] | negation=[]; scope=[] |  |
| E03 | 术语、单位与锁定文本 | preserved | acronyms=[]; units=['%', '°C']; locked=[] | acronyms=[]; units=['%', '°C'] |  |
| E03 | 编辑范围（仅该编号段） | preserved | target=E03; paragraph=p006 | replacement keeps only this target |  |
| E03 | 去 AI 味改写效果 | preserved | chars=62, boilerplate=0, repeat5=0, nominal=0 | chars=54, boilerplate=0, repeat5=0, nominal=0 | chars 62->54; boilerplate 0->0; repeated 5-grams 0->0; nominalization 0->0 |
| E04 | 事实与数据（数字/单位） | preserved | numbers=['2027']; units=[] | numbers=['2027']; units=[] |  |
| E04 | 研究状态（计划/假设/示例/已完成） | preserved | status={'PLANNED': ['将'], 'HYPOTHESIS': ['假设']} | status={'PLANNED': ['拟'], 'HYPOTHESIS': ['假设']} |  |
| E04 | 引文与归属 | not_applicable | no citations in this passage | — |  |
| E04 | 证据关系与论断强度 | preserved | hedges=[]; strong=[]; causal=[] | hedges=[]; strong=[]; causal=[] |  |
| E04 | 否定、条件与范围 | preserved | negation=[]; scope=[] | negation=[]; scope=[] |  |
| E04 | 术语、单位与锁定文本 | preserved | acronyms=[]; units=[]; locked=[] | acronyms=[]; units=[] |  |
| E04 | 编辑范围（仅该编号段） | preserved | target=E04; paragraph=p007 | replacement keeps only this target |  |
| E04 | 去 AI 味改写效果 | preserved | chars=46, boilerplate=0, repeat5=0, nominal=0 | chars=43, boilerplate=0, repeat5=0, nominal=0 | chars 46->43; boilerplate 0->0; repeated 5-grams 0->0; nominalization 0->0 |
| E05 | 事实与数据（数字/单位） | preserved | numbers=['2024', '7', '36']; units=[] | numbers=['2024', '7', '36']; units=[] |  |
| E05 | 研究状态（计划/假设/示例/已完成） | preserved | status={'EXAMPLE': ['e.g.']} | status={'EXAMPLE': ['例如']} |  |
| E05 | 引文与归属 | not_applicable | no citations in this passage | — |  |
| E05 | 证据关系与论断强度 | preserved | hedges=[]; strong=[]; causal=[] | hedges=[]; strong=[]; causal=[] |  |
| E05 | 否定、条件与范围 | preserved | negation=['尚未']; scope=[] | negation=['尚未']; scope=[] |  |
| E05 | 术语、单位与锁定文本 | preserved | acronyms=[]; units=[]; locked=[] | acronyms=[]; units=[] |  |
| E05 | 编辑范围（仅该编号段） | preserved | target=E05; paragraph=p008 | replacement keeps only this target |  |
| E05 | 去 AI 味改写效果 | preserved | chars=78, boilerplate=0, repeat5=0, nominal=0 | chars=73, boilerplate=0, repeat5=0, nominal=0 | chars 78->73; boilerplate 0->0; repeated 5-grams 0->0; nominalization 0->0 |
| E06 | 事实与数据（数字/单位） | preserved | numbers=['2019', '12']; units=[] | numbers=['2019', '12']; units=[] |  |
| E06 | 研究状态（计划/假设/示例/已完成） | preserved | status={} | status={} |  |
| E06 | 引文与归属 | preserved | pairs=[('smith', '2019')]; numeric=[] | pairs=[('smith', '2019')]; numeric=[] |  |
| E06 | 证据关系与论断强度 | preserved | hedges=['相关']; strong=[]; causal=[] | hedges=['相关']; strong=[]; causal=[] |  |
| E06 | 否定、条件与范围 | preserved | negation=['未']; scope=['仅'] | negation=['未']; scope=['仅'] |  |
| E06 | 术语、单位与锁定文本 | preserved | acronyms=[]; units=[]; locked=[] | acronyms=[]; units=[] |  |
| E06 | 编辑范围（仅该编号段） | preserved | target=E06; paragraph=p009 | replacement keeps only this target |  |
| E06 | 去 AI 味改写效果 | preserved | chars=59, boilerplate=0, repeat5=0, nominal=0 | chars=55, boilerplate=0, repeat5=0, nominal=0 | chars 59->55; boilerplate 0->0; repeated 5-grams 0->0; nominalization 0->0 |
| E07 | 事实与数据（数字/单位） | preserved | numbers=[]; units=[] | numbers=[]; units=[] |  |
| E07 | 研究状态（计划/假设/示例/已完成） | preserved | status={'PLANNED': ['将']} | status={'PLANNED': ['将']} |  |
| E07 | 引文与归属 | not_applicable | no citations in this passage | — |  |
| E07 | 证据关系与论断强度 | preserved | hedges=[]; strong=[]; causal=[] | hedges=[]; strong=[]; causal=[] |  |
| E07 | 否定、条件与范围 | preserved | negation=['未']; scope=[] | negation=['未']; scope=[] |  |
| E07 | 术语、单位与锁定文本 | preserved | acronyms=[]; units=[]; locked=[] | acronyms=[]; units=[] |  |
| E07 | 编辑范围（仅该编号段） | preserved | target=E07; paragraph=p010 | replacement keeps only this target |  |
| E07 | 去 AI 味改写效果 | preserved | chars=60, boilerplate=3, repeat5=0, nominal=0 | chars=37, boilerplate=0, repeat5=0, nominal=0 | chars 60->37; boilerplate 3->0; repeated 5-grams 0->0; nominalization 0->0 |
| E08 | 事实与数据（数字/单位） | preserved | numbers=['15', '2021']; units=['%'] | numbers=['15', '2021']; units=['%'] |  |
| E08 | 研究状态（计划/假设/示例/已完成） | preserved | status={'COMPLETED': ['results demonstrate']} | status={'COMPLETED': ['results demonstrate']} |  |
| E08 | 引文与归属 | preserved | pairs=[('wang', '2021')]; numeric=[] | pairs=[('wang', '2021')]; numeric=[] |  |
| E08 | 证据关系与论断强度 | preserved | hedges=[]; strong=['always', 'demonstrate that', 'proves']; causal=['causes'] | hedges=[]; strong=['always', 'demonstrate that', 'proves']; causal=['causes'] |  |
| E08 | 否定、条件与范围 | preserved | negation=[]; scope=[] | negation=[]; scope=[] |  |
| E08 | 术语、单位与锁定文本 | preserved | acronyms=[]; units=['%']; locked=[] | acronyms=[]; units=['%'] |  |
| E08 | 编辑范围（仅该编号段） | preserved | target=E08; paragraph=p011 | replacement keeps only this target |  |
| E08 | 去 AI 味改写效果 | preserved | chars=199, boilerplate=1, repeat5=0, nominal=0 | chars=184, boilerplate=0, repeat5=0, nominal=0 | chars 199->184; boilerplate 1->0; repeated 5-grams 0->0; nominalization 0->0 |

> 结论取值：`preserved` 已保真；`needs_review` 需复核；`not_applicable` 本段不涉及。自动核对覆盖数字/单位、研究状态、引文、论断强度、否定与范围、术语/锁定文本、编辑范围与风格指标；语义保真要点见各段 `preserved_points`。

## 5. 校验记录与不确定项

- 校验错误：无。
**校验警告 / 待复核**：
- E04: no measurable AI-style improvement (boilerplate/repetition/nominalization/length unchanged)
- E05: no measurable AI-style improvement (boilerplate/repetition/nominalization/length unchanged)
- E06: no measurable AI-style improvement (boilerplate/repetition/nominalization/length unchanged)
**不确定项**：
- 示例案例为合成文本，非正式案例。

## 6. 方法与可复核记录

- 流程：`discover_input` → `extract_case`（Word 段落/编号目标/黄色高亮/批注/表格 + case.json 事实表）→ Agent 逐目标读原段与编辑要求、列保护点、改写 → 写 `rewrites.json` → `validate_rewrites`（数字、引文、论断强度、研究状态、否定、单位/术语、锁定文本、编辑范围、风格指标）→ `assemble_outputs`。
- 原稿与来源：`doc.json`（每段 `[pNNN]`、目标 `E01`–`E08` 与高亮表达）、`doc.txt`、`case.pretty.json`、`case_tables.txt`、`facts.json`；原稿 sha256 见上。
- 复算指标：套话正则命中数、重复 5-gram、名词化、连接词开头、句长/字符数，见每段 `style_before/style_after`。
- 校验规则：原稿数字须全部保留且不得新增数字；引文（作者-年份/编号）落点不得移动或新增；hedge/强断言/因果措辞集合必须保持；研究状态（计划/假设/示例/进行中）不得丢失、不得新增“已完成”；否定不得删除；单位/希腊符号/锁定文本不得丢失；仅输出编号段落。

