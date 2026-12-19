# Capture report — SELF-BROWSER-01

- 生成时间（UTC）：2026-12-19T00:46:37Z
- 状态：`ok`
- 输入：2 个文件；页面 1 个；PDF/文档 2 个
- 证据校验：`PASS`（通过 27 项，违规 0 项）

## 1. 当前论文引文（不是参考文献列表条目）

| 字段 | 值 | 来源 | 置信度 |
|---|---|---|---|
| title | Effects of Rhythmic Light on Sleep Onset in Adults: A Randomized Crossover Trial | meta[citation_title] | high |
| authors | Wei Chen; Maria Garcia | meta[citation_author] | high |
| journal | Journal of Synthetic Sleep Research | meta[citation_journal_title] | high |
| year | 2024 | meta[citation_publication_date] | high |
| volume | 12 | meta[citation_volume] | high |
| issue | 3 | meta[citation_issue] | high |
| pages | 210-224 | meta[citation_firstpage/citation_lastpage] | high |
| doi | 10.5555/jsyn.2024.001 | meta[citation_doi] | high |
| abstract | We tested whether rhythmic light exposure shortens sleep onset latency in healthy adults in a randomized crossover trial (n=64). | meta[citation_abstract] | high |

## 2. 参考文献收集

- 原始条目 5，去重后 4，合并重复 1。
- R001 [medium] Alvarez, J., & Patel, R. (2021). Light exposure timing and sleep architecture. Sleep Medicine Reviews, 56, 101-112. https://doi.org/10.5555/smr.2021.056
- R002 [low] Chen, W. (2022). Circadian phase shifting in shift workers. Journal of Sleep, 15(2), 88-97.
- R003 [medium] Kim, S., & Lee, H. (2020). Blue light filters and insomnia: a meta-analysis. Sleep, 43(4), e100-e115. https://doi.org/10.5555/sleep.2020.043
- R004 [low] Trial registration: ClinicalTrials.gov NCT00000000. (2023).
- 重复合并：Alvarez J, Patel R. Light exposure timing and sleep architec → doi:10.5555/smr.2021.056

## 3. 页面定位

- **Figure 2**（figure，matched）→ `P1:b0012@0-116`；section: 2. Methods；quote: 'Figure 2. Sleep onset latency (minutes) in the rhythmic light and dim light conditions. Bars show means with 95% CI.'
- **Table 1**（table，matched）→ `P1:b0016@0-68`；section: 3. Results；quote: 'Table 1. Baseline characteristics of the 64 randomized participants.'
- **Methods**（section，matched）→ `P1:b0009@0-10`；section: 2. Methods；quote: '2. Methods'
- **The response rate was 82.4%**（text，matched）→ `P1:b0014@51-78`；section: 3. Results；quote: 'The response rate was 82.4%'
- **Figure 9**（figure）→ `not_found`；未编造锚点。

## 4. 失败与恢复

- [cross_origin_iframe] https://ads.example.net/widget.html not readable from top document
- [locator_not_found] not found in main text / reference entries / PDF blocks. Do not fabricate a location; report target_not_found and offer headings/sections that do exist.

恢复路径：
- cross_origin_iframe → excluded from main fields; request optional host permission for that origin or record inaccessible; never invent frame content（人工接管：user confirms whether frame content is required）

## 5. 权限与边界

- 最小权限：activeTab, scripting, storage；按用户触发申请。
- 可选 host 权限：journal.example.org
- 受限：cross_origin_iframe — frame src=https://ads.example.net/widget.html cannot be read from the top document by a content script; content not included in current-paper fields

## 6. 限制与不确定项

- 静态 HTML 解析看不到 JS 动态渲染/Shadow DOM；动态站点必须用实时浏览器捕获或由运行时浏览器工具保存 DOM 后重跑。
- 当前论文的启发式字段只取 main 区；若页面把正文放在无标记的容器里，main 区可能选错，此时应结合实时浏览器定位并人工核对。
- 参考文献条目的结构化解析是尽力而为（parse_confidence 标注）；出处永远保留原文 raw 与定位器。
- 未联网核对 Crossref/PubMed/DOI 解析；DOI 只做语法（及数字后缀 mod-11）校验。
- 未做加载/不加载 Skill 的对照评分（由平台在隐藏案例上产生）。
