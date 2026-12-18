# 翻译规则、单位规范与误判防护

## 术语

- **来源优先级**：输入术语表（锁定）> 学科惯例 > 原文自定缩写。输入表给了目标译法就必须逐字
  沿用（含空格、大小写风格，如 `罗丹明 B` 不写 `罗丹明B`）。
- **全篇一致**：标题、摘要、正文、图表题注、结论、附录共用同一译法；不要同一段用「去除率」、
  另一段用「清除效率」。`check_translation.py` 逐段检查；同义词/上位词不要混入。
- **保留原文**：化学式（TiO2、CO2）、基因/蛋白/材料名、软件名、统计量符号、单位符号、缩写
  首次出现可写「中文（English Abbrev.）」，之后按术语表。
- **作者自定译法**：确需偏离术语表时，只在对应段用 `term_exceptions`（`segment_id`,
  `source_term`, ≥8 字理由），并在 `change_log.term_decisions` + `human_confirmations` 记录，
  `overview.status` 设 `partial`。

## 数字

- 保留数值、精度与写法：`92.5%`、`45.2 mg/g`、`0.50 mg/L`、`3 replicates`、`Table 1`、年份。
  不四舍五入、不把 `0.50` 写成 `0.5` 之后又改数值、不把 `≤` 写成 `≈`。
- **默认保留阿拉伯数字**（中文学术写作惯例）；`n = 3` 可写 `n = 3`；`Table 1`→`表 1` 数字不变。
- **量级换算**：`1.5 million` ↔ `150 万`（数值等价，通过）；`billion`↔`十亿`；`万`↔`10^4`；
  科学计数 `3.2 × 10^4`（含 `×10`、上标/`^`）会归一化为数值。
- 范围/区间保持数值不变（`5–10 °C` → `5~10 °C` 均可；数值 5、10 必须都在）。
- 数字以中文词表达（「三次」）或日期改写导致数字缺失/多出 → 用 `acknowledged_flags` + 理由 +
  人工确认；或改回阿拉伯数字。
- **引用编号也是数字**：删除/新增引用会同时触发 citation_* 与 number_* 标记；保持引用标记即可。

## 单位规范表（校验器接受的等价）

| 规范 | 可接受写法（示例） |
|---|---|
| `%` | `%`、`percent`、`百分比`、`百分之` |
| `°C` | `°C`、`℃`、`degrees Celsius`、`摄氏度` |
| `h` | `h`、`hr`、`hour(s)`、`小时` |
| `min` | `min`、`minute(s)`、`分钟` |
| `s` | `s`、`sec`、`second(s)`、`秒` |
| `d` | `d`、`day(s)`、`天` |
| `yr` | `yr`、`year(s)` |
| `mg/L` | `mg/L`、`mg L-1`、`mg·L-1`、`mg l-1`、`毫克/升` |
| `g/L` | `g/L`、`g L-1`、`g·L-1`、`g L−1`、`克/升` |
| `µg/L` | `µg/L`、`μg/L`、`ug/L`、`µg L-1`、`μg L-1` |
| `mg/g` | `mg/g`、`mg g-1`、`mg·g-1`、`mg g−1`、`mg·g−1`、`毫克/克` |
| `mL` / `µL` / `L` | `mL`/`ml`/`毫升`；`µL`/`μL`/`uL`/`微升`；`L`/`liter(s)`/`litre(s)`/`升` |
| `mM`/`µM`/`nM`/`M` | `mM`、`mmol/L`、`毫摩尔`；`µM`、`μM`、`uM`、`µmol/L`、`微摩尔`；`nM`、`nmol/L`；`M`、`mol/L`、`摩尔/升` |
| `mol`/`mmol` | `mol`/`mole(s)`/`摩尔`；`mmol`/`millimole(s)` |
| `J`/`kJ`/`K`/`Pa`/`kPa`/`MPa`/`W`/`kW` | `J`/`joule(s)`/`焦耳`；`kJ`/`千焦`；`K`/`kelvin`/`开尔文`；`Pa`/`pascal`/`帕`；`kPa`/`千帕`；`MPa`/`兆帕`；`W`/`watt(s)`/`瓦`；`kW`/`千瓦` |
| `cm`/`mm`/`nm`/`µm` | `cm`/`厘米`；`mm`/`毫米`；`nm`/`纳米`；`µm`/`μm`/`um` |
| `mL/min`/`rpm`/`Hz`/`eV` | `mL/min`/`mL min-1`；`rpm`/`r min-1`/`转/分`；`Hz`/`hertz`；`eV`/`电子伏 |
| `USD`/`CNY` | `USD`/`US$`/`dollar(s)`/`美元`；`CNY`/`RMB`/`yuan`/`人民币` |

未列出的单位不会被校验（不报错也不换算）；不要求把 `mg/L` 改成 `毫克/升`，保持一致即可。
**不要**把 `mg/L` 改成 `mg/mL`、把 `µg` 写成 `mg`、把 `%` 写成 `‰`。

## 引用

- 数字引用：`[1]`、`[1,2]`、`[1–3]`、`[1, 2]` 原样保留（`[1–3]` 等价于 `[1,2,3]`，范围可保持或
  展开）。全角 `［1］` 视为同一引用。不得删编号、改编号、合并到正文叙述。
- 作者—年份：`(Smith et al., 2019)` → 允许 `（Smith 等，2019）`、`(Smith 等, 2019)`、`Smith 等
  （2019）`（后者 `（2019）` 不带作者会丢作者匹配 → 建议保留括号内作者）；作者姓氏与年份不变；
  `et al.`→`等`、`and`→`与`、`&`→`与`。多篇 `(Lee, 2020; Wang, 2018)` 建议逐篇保留。
- 参考文献（`kind=reference`）整段原样保留；不改编号、不改作者列表、不改期刊缩写。
- 上标数字引用（如正文句末上标）文本抽取时通常是 `sentence.12` 形式，不在核验范围；请人工保持。

## 否定与模糊限制语（hedge）

| 类型 | 英文标记（启发式） | 中文标记（启发式） |
|---|---|---|
| hedge | may, might, could, suggest(s/ed), indicate(s/d), likely, possibly, probably, appear(s), seem(s), propose(s/d), hypothesize, potentially, perhaps, approximately, roughly, tend(s) to | 可能, 或许, 也许, 提示, 表明, 暗示, 似乎, 看似, 推测, 估计, 大约, 潜在, 有望, 倾向于, 大致 |
| negation | not, no, never, neither, nor, without, cannot, can't, unable, fail(s/ed) to, lack(s/ing), absent, none | 没有, 未, 无, 非, 并非, 不能, 无法, 未能, 并不, 尚未, 不是, 不再, 缺乏, 缺少, 从未, 还没, 尚无, 莫, 勿 |

规则：

- 源段有 hedge → 译段应有 hedge 标记；源段无 → 译段不应新增（例如不要在普通陈述里加「大约」）。
- 源段有否定 → 译段应有否定；源段无 → 不应新增否定。
- 注意复合词：`无`/`未` 可能出现在普通词（如「无显著差异」本身是否定；「未来」含“未”但通常表示
  future！若出现 `negation_added` 属误报，可确认并说明）。`non-`、`unclear`、`limitation` 不在
  否定词表内。
- 有 `hedge_*`/`negation_*` 标记时：首选改译文；确为有意选择（如满足中文表达习惯、源文本身
  隐含）→ `change_log.acknowledged_flags` + 理由 + `human_confirmations`，`overview.status`
  可保持 `ok`（已确认标记不阻塞；仍建议写 limits）。

## 语言与整篇

- 中文译文至少含 CJK 字符（每段 ≥2 个且 CJK 字符数不少于拉丁字母数的 1/5）；英文译文以拉丁
  字母为主、CJK 极少。参考文献/公式/表格不查语言。
- 标题/章节标题也要译（章节标题中的数字「1.」保留 → 数字核验通过）。
- 整篇覆盖：不能只译摘要；`omissions` 必须有理由（≥8 字），并 `status=partial`。

## 误判/编造防护

| 风险 | 防护 | 位置 |
|---|---|---|
| 漏译段落 | 覆盖校验 + missing_translation（不可确认） | check_translation / validate |
| 改原文数字/单位后翻译 | source_text 与源段逐字比对（source_mismatch，不可确认） | check_translation / validate |
| 数字/单位/引用被改 | 逐段数值匹配、规范单位多重集、引用标记集合 | check_translation |
| 术语每次意译 | 锁定术语表 + 逐段 term_missing + 输入表冲突报错 | check_translation / validate |
| 否定/限定被弱化或强化 | hedge/negation 启发式标记，必须修或带理由确认 | check_translation |
| 编造 claim 引文 | source_quote / translation_quote 逐字校验 | validate |
| 悄悄略过问题 | acknowledged_flags 必须有理由 + human_confirmations；unresolved/omissions 时 status 不能 ok | validate |
| 术语表空白/太薄 | 有效术语 ≥3 且至少 1 条出现在源文 | validate |
| 改了源文却声称忠实 | source_text 校验 + 校验器重算（不信任自述的 checks 文件） | validate |
