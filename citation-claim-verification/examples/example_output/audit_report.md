# 引用与事实核验审查报告 — SYN-C01

> 由 `citation-claim-verification` Skill 生成；所有判定附原文定位串与逐字引文，可回到 `materials.txt` / `sources.json` 复核。示例输出不代表任何正式案例答案。

## 0. 结论摘要

| 角色 | 来源 | 标题 / 版本 | 标识 |
|---|---|---|---|
| under_review | `S2` | Sleep duration and attention in undergraduate students: a cross-sectional survey / synthetic manuscript (fictional) | not assigned (synthetic) |

- 运行状态：`answered`
- 审查条目：9（问题 7、已核查无问题 1、待复核 1）；六类覆盖：事实核验 2、引用支持 2、方法设计 1、统计报告 2、论证链 1、学术规范 1
- 问题严重度：critical 0、major 4、minor 3、info 0

## 1. 审查范围与方法

| 章节 | 已核查 | 备注 |
|---|---|---|
| abstract | ✓ | 因果表述与数值 |
| introduction | ✓ | 引用归因 |
| methods | ✓ | 设计、样本、测量、混杂 |
| results | ✓ | 样本量、效应量、p 值 |
| discussion | ✓ | 因果推断与政策建议 |
| references | ✓ | 条目一致性与可解析性 |
| data_availability | ✓ | 数据/伦理/声明 |

方法：逐段阅读手稿，抽取可核验主张；对照方法与结果段落、参考文献条目逐条判定；用 locate.py 校验引文；六类检查项逐类留痕。

材料与抽取（只读输入，不存在于输入的内容不补造）：

| 来源 | 路径 | 类型 | 抽取路径 | 页数 | 块数 | sha256 |
|---|---|---|---|---:|---:|---|
| `S1` | `case.json` | text | json-flatten | 1 | 1 | `69a55b3532f2e8cc…` |
| `S2` | `material.md` | text | text | 1 | 19 | `1711bc9ae6454f84…` |

## 2. 六类检查项覆盖

| 类别 | 覆盖状态 | 条目数 | 说明 |
|---|---|---:|---|
| 事实核验 (`factual_verification`) | `covered` | 2 | 摘要/结果均值与比例不一致，另有外部版本待复核 |
| 引用支持 (`citation_support`) | `covered` | 2 | 因果表述超出引文支持；一条引用条目核对无问题 |
| 方法设计 (`method_design`) | `covered` | 1 | 单条目自报睡眠、混杂未采集、无对照 |
| 统计报告 (`statistical_reporting`) | `covered` | 2 | 样本量 120/108、18%/22%、p 值报告不全 |
| 论证链 (`argument_chain`) | `covered` | 1 | 横断面关联被写成因果并推出强制政策 |
| 学术规范 (`academic_norms`) | `covered` | 1 | 伦理审批/知情同意未报告，数据共享不具体 |

## 3. 问题清单（按严重度与类别）

### F01 · 摘要因果表述超出横断面设计与所引研究

- **类别**：引用支持 (`citation_support`)  
- **状态**：问题 · **判定**：部分支持 (`partially_supported`) · **严重度**：`major` · **置信度**：`high`
- **被核验主张**：Our results show that sleep deprivation causes attention deficits in university students.
  - 定位：`S2:p1:b0005`
  - 原文：「Our results show that sleep deprivation causes attention deficits in university students.」
- **涉及引文**：Smith et al. (2018), Sleep restriction and vigilance in healthy adults, doi:10.9999/jsr.2018.0001
- **支持缺口**：手稿为单次横断面自报睡眠调查；所引 Smith (2018) 在文中仅被转述为限制睡眠后警觉性下降 20%，没有提供可推出因果的随机对照或机制证据。
- **证据**：
  - `S2:p1:b0009`：「We conducted a cross-sectional survey at one university in spring 2025.」 — 设计为横断面，只能支持关联
  - `S2:p1:b0013`：「Because the design was cross-sectional, we cannot exclude reverse causation」 — 作者自认无法排除反向因果，和摘要的 causes 直接冲突
- **判断依据**：摘要从横断面关联直接跳到 causes；引用只支持限制睡眠与警觉性下降的关联，不能支持因果方向；讨论部分也承认无法排除反向因果。
- **修改建议**：把摘要改为 'was associated with lower attention scores' 并写明横断面设计；引用 Smith (2018) 时补充其设计与样本，删除因果措辞。

### F04 · 混杂因素未采集，仅有单条目自报睡眠，缺少对照

- **类别**：方法设计 (`method_design`)  
- **状态**：问题 · **判定**：部分支持 (`partially_supported`) · **严重度**：`major` · **置信度**：`medium`
- **被核验主张**：Methods 只用一条自报问题测量睡眠，并明确未采集咖啡因、饮酒、年级和测试时段。
  - 定位：`S2:p1:b0009`
  - 原文：「Sleep duration was assessed with one self-report item:」
- **证据**：
  - `S2:p1:b0009`：「No information about caffeine intake, alcohol use, study year, or time of day of testing was collected.」 — 关键混杂因素均未采集
  - `S2:p1:b0013`：「we did not adjust for caffeine use or time of testing」 — 讨论承认未调整这些混杂
- **判断依据**：单条目自报睡眠容易受回忆与报告偏差影响；咖啡因、饮酒和测试时段都影响警觉性却没有采集或调整；横断面设计也没有可比对照组，关联难以归因于睡眠时长。
- **修改建议**：增加客观睡眠测量（如体动记录/睡眠日记）与测试时段固定；补采咖啡因、饮酒、年级等协变量并做调整；至少报告未调整与调整后的效应。

### F02 · 样本量 120 与 108 不一致且排除流程未说明

- **类别**：统计报告 (`statistical_reporting`)  
- **状态**：问题 · **判定**：与来源矛盾 (`contradicted`) · **严重度**：`major` · **置信度**：`high`
- **被核验主张**：Methods 称 120 人全部完成问卷与任务，Results 称排除 12 人后 108 人分析。
  - 定位：`S2:p1:b0009`
  - 原文：「Invitations were sent to 120 enrolled undergraduates; all 120 completed the online sleep questionnaire and the attention task.」
- **数值对照**：
  - 分析样本量（人）: 报告值 `120（方法：全部完成）`；另处/重算 `108（结果：排除 12 人后）`；未报告排除标准与流程图
- **证据**：
  - `S2:p1:b0011`：「After excluding 12 participants with incomplete task data, 108 participants remained for analysis.」 — 结果分析样本为 108，与方法的 120 冲突
- **判断依据**：方法说 120 人全部完成问卷和任务，结果又说排除 12 人后剩 108 人，两处对已完成样本量的报告互相矛盾，且没有说明 12 人的排除标准、时点或缺失机制。
- **修改建议**：在 Methods 写明 12 人被排除的具体原因与流程（如 CONSORT/STROBE 流程图），全文统一报告样本量并说明分析集定义。

### F05 · 讨论由关联推断因果并据此建议强制睡眠政策

- **类别**：论证链 (`argument_chain`)  
- **状态**：问题 · **判定**：不支持 (`not_supported`) · **严重度**：`major` · **置信度**：`high`
- **被核验主张**：讨论把横断面关联称作因果解释，并据此提出'学生必须睡够 6 小时'的政策要求。
  - 定位：`S2:p1:b0013`
  - 原文：「This causal interpretation is supported by the strong association observed in our sample.」
- **证据**：
  - `S2:p1:b0013`：「Because the design was cross-sectional, we cannot exclude reverse causation」 — 作者在同一段承认无法排除反向因果
  - `S2:p1:b0013`：「students should be required to sleep at least 6 hours per night」 — 政策建议建立在未经检验的因果假设上
- **判断依据**：用'强关联'支持'因果解释'是循环论证：关联本身不能区分因果方向；据此直接提出强制性政策要求，缺少剂量-反应、时序或干预证据，属于结论跳跃和过度外推。
- **修改建议**：将因果解释改为假设性表述；明确列出需要纵向/干预设计验证；把政策建议降级为'值得进一步检验的方向'，避免在摘要和讨论中使用 causes/required。

### F03 · 平均睡眠时长：摘要 6.2 h 与结果 5.9 h 不一致

- **类别**：事实核验 (`factual_verification`)  
- **状态**：问题 · **判定**：与来源矛盾 (`contradicted`) · **严重度**：`minor` · **置信度**：`high`
- **被核验主张**：摘要报告平均自报睡眠 6.2 小时/晚，结果报告分析样本 5.9 小时/晚。
  - 定位：`S2:p1:b0005`
  - 原文：「The mean self-reported sleep duration was 6.2 hours per night.」
- **数值对照**：
  - 平均睡眠时长（小时/晚）: 报告值 `6.2（摘要）`；另处/重算 `5.9（结果，分析样本 n=108）`；摘要数值来自全部 120 人还是分析样本未说明
- **证据**：
  - `S2:p1:b0011`：「The mean self-reported sleep duration in the analyzed sample was 5.9 hours per night.」 — 结果段给出的是 5.9 小时
- **判断依据**：摘要与结果对同一指标给出不同数字（6.2 vs 5.9），且未说明各自对应哪个样本；如果摘要用 120 人、结果用 108 人，也需要明确标注。
- **修改建议**：确认 5.9 是分析样本均值；统一摘要与结果数值，并在摘要注明 n=108 及排除情况。

### F08 · 摘要 18% 与结果 22% 不一致，p 值缺少效应量与区间

- **类别**：统计报告 (`statistical_reporting`)  
- **状态**：问题 · **判定**：与来源矛盾 (`contradicted`) · **严重度**：`minor` · **置信度**：`high`
- **被核验主张**：摘要报告短睡组注意力得分低 18%（Table 1），结果报告低 22%（Table 2），p 均为 0.04 且无效应量/置信区间。
  - 定位：`S2:p1:b0005`
  - 原文：「Participants reporting less than 6 hours of sleep had 18% lower attention scores than those reporting 6 hours or more (p = 0.04, Table 1).」
- **数值对照**：
  - 短睡组注意力得分差: 报告值 `18%（摘要，Table 1）`；另处/重算 `22%（结果，Table 2）`；同一比较出现两个数值；两表未随包提供
  - 统计报告: 报告值 `p = 0.04`；另处/重算 `无 t 值/自由度/效应量/CI`；无法判断差异的实际大小与不确定性
- **证据**：
  - `S2:p1:b0011`：「Short sleepers (<6 hours) scored 22% lower on the attention task than adequate sleepers (p = 0.04; Table 2).」 — 结果段为 22% 且指向 Table 2
  - `S2:p1:b0011`：「No effect size or confidence interval was reported.」 — 作者明确未报告效应量与区间
- **判断依据**：同一比较在摘要与结果中给出 18% 与 22% 两个数字，表格编号也互相矛盾（Table 1 vs Table 2）；只报 p 值而不报检验统计量、效应量与置信区间，读者无法判断差异的稳健性与实际意义。
- **修改建议**：统一为同一数值并统一表格编号；补报 t 值/自由度、Cohen's d（或均值差）及 95% 置信区间；在摘要注明比较的样本量。

### F06 · 伦理审批与知情同意未报告，数据共享安排不具体

- **类别**：学术规范 (`academic_norms`)  
- **状态**：问题 · **判定**：部分支持 (`partially_supported`) · **严重度**：`minor` · **置信度**：`medium`
- **被核验主张**：手稿只写数据可向通讯作者索取，未报告伦理审批、知情同意、数据许可或代码可用性。
  - 定位：`S2:p1:b0015`
  - 原文：「The data that support the findings of this study are available from the corresponding author upon reasonable request.」
- **证据**：
  - `S2:p1:b0009`：「Invitations were sent to 120 enrolled undergraduates; all 120 completed the online sleep questionnaire and the attention task.」 — 涉及学生人群与个人数据，却未见伦理审批/知情同意声明
- **判断依据**：涉及人类受试者与个人睡眠/注意力数据的研究需要伦理审批号和知情同意说明；'合理请求'式数据声明既未说明去标识化与许可，也未给出代码可用性，无法支撑可复现性。
- **修改建议**：补充 IRB/伦理审批号与知情同意方式；说明数据去标识化与共享许可（或受限原因），提供分析代码/仓库链接或明确不可共享的理由。

## 4. 已核查、未发现问题的条目

### F07 · 引用条目与参考文献列表一致，可解析

- **类别**：引用支持 (`citation_support`)  
- **状态**：已核查无问题 · **判定**：未发现问题 (`no_defect_found`) · **严重度**：`none` · **置信度**：`medium`
- **被核验主张**：正文 Lee (2019) 引用可对应到参考文献列表中的条目（作者、年份、标题、期刊、DOI 齐全）。
  - 定位：`S2:p1:b0007`
  - 原文：「Lee (2019) found that daytime napping improved attention scores by 15%.」
- **涉及引文**：Lee (2019), Daytime napping and attention in college students, Journal of Behavioral Sleep, doi:10.9999/jbs.2019.0042
- **证据**：
  - `S2:p1:b0020`：「Lee K. (2019). Daytime napping and attention in college students. Journal of Behavioral Sleep, 12(2), 88-95.」 — 参考文献条目存在且作者/年份/主题一致
- **判断依据**：仅就'引用可解析到参考文献条目'这一项检查：正文作者年份与文献表条目一致，条目含标题、期刊与 DOI，属于引用存在性合格；数值 15% 是否与原论文一致不在本条判断范围内，见 F09 待复核。
- **修改建议**：无需修改；若投稿，建议在正文同时核对 Lee (2019) 原文的样本与效应量。

## 5. 待复核 / 证据不足的条目

### F09 · 外部版本与撤稿状态无法离线核实（Smith 2018 数值，Lee 2019 状态）

- **类别**：事实核验 (`factual_verification`)  
- **状态**：待复核 · **判定**：无法判定 (`unverifiable`) · **严重度**：`none` · **置信度**：`low`
- **被核验主张**：引言转述 Smith (2018) 的 20% 警觉性下降，并引用 Lee (2019) 的 15% 改善；两条外部来源未随包提供全文。
  - 定位：`S2:p1:b0007`
  - 原文：「Smith et al. (2018) reported a 20% reduction in vigilance after a single night of restricted sleep.」
- **证据**：
- **判断依据**：包内只有参考文献列表，没有两篇被引论文的原文、版本或撤稿记录；离线环境无法访问数据库，不能确认 20%/15% 数值与原文一致，也不能确认是否存在更正或撤稿。
- **修改建议**：在有网络权限时用 Crossref/PubMed/出版社页面核对 DOI、版本与撤稿状态并保存快照；若无法访问，保持'待复核'并在稿件中避免把转述数值当已核实事实。

## 6. 不确定性与限制

- Table 1/2 未随包提供，无法核对组均值、标准差与 18%/22% 的表格来源
- Lee (2019) 是否被撤稿或更正、Smith (2018) 的 20% 是否与原文一致，均无法离线核实
- 单条目自报睡眠的回忆偏差方向无法从材料判断

- 限制：输入只是合成手稿文本，未随包提供 Table 1/2 与原始数据，表格中的均值/标准差无法核验
- 限制：离线未联网，Lee (2019) 撤稿状态与 Smith (2018) 原文数值无法核实（见 F09）
- 限制：只做引用与事实/方法/统计/论证/规范审查，不做语言润色或重新分析

## 7. 运行记录

- 流程：probe_env → discover_input → extract_sources → Agent 逐条核验 → validate_audit → build_audit。
- 产物：`audit_report.md`、`findings.json`、`claims.json`、`evidence.json`、`run_notes.md`、`result.json`。
- 离线环境不会访问外部数据库；外部撤稿/版本核验若无法在输入中找到依据，一律记为 `needs_review`，不写成已核实事实。

