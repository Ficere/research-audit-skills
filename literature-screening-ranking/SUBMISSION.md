# SUBMISSION — 文献筛选与智能排序：每条去留可复核，关键文献排前面

## 好任务

**真实问题**：检索返回的候选文献往往很多，而排序很容易被标题词面带偏——标题里有关键词的文献
实际研究对象、人群或研究设计并不匹配；综述与原始研究混在一起；预印本与正式发表版本被当成
两篇；真正关键的几篇可能落在第 40 位以后。更麻烦的是筛选过程不可解释：用户只看到一个顺序和
一个分数，不知道某篇为什么被排除、某篇为什么排第一，也无法判断换一批候选后这个顺序是否还
成立。于是“智能排序”退化成“看起来合理的顺序”，人工初筛成本没有真正下降。

**为什么值得做**：这个题考察的不是“多筛几篇、堆多少特征”，而是三件可验证的事——相关性判断
是否与可复核的标注标准一致；关键文献是否被放到用户真正会看的位置；每一条保留/待定/排除的
决定能否被他人复核。它直接对应科研初筛的高频环节，也是 Agent 能否被信任进入真实文献流程的
关键：同一批候选、同一套标准，换一个人按记录复跑，应得到可比较的纳入集与排序。

**边界**：本作品只做候选集内的相关性判断、分层筛选、去重/版本归并与可解释排序；不接数据库、
不做在线检索与全局召回，不做全文精读/写作/系统综述全流程。平台固定 3 个案例、基础 Agent 与
加载 Skill 的 Agent 在该案例上的实际对照由平台提供。

## 好作品

**入口**：`SKILL.md`（合法 YAML `name`/`description` frontmatter；触发条件、运行契约、
Step 0–6 可直接复制的命令、标签与边界规则、打分与平局链、异常处理、限制）。Agent 读取后能独立
照做，不依赖作者未说明的个人文件。

**文件清单**（约 30 个文本文件，<400KB，无二进制/符号链接，脚本只用 Python 3 标准库）：

| 路径 | 作用 |
|---|---|
| `SKILL.md` | 主流程、规则、工作流、异常处理与交付自检 |
| `scripts/discover_input.py` | 递归发现 case 中的记录数组/查询/标准/`output_contract`，规范化为 `records.json`（全量保留，含重复导出与 fixture 标记） |
| `scripts/extract_sources.py` | 盘点 `/input` 全部文件（txt/md/json/jsonl/csv/pdf/docx/html…），按块给出 `文件#bNNNN` 定位器并链接记录↔来源 |
| `scripts/make_worklist.py` | 生成逐条 record card 与空 judgment 模板（不含预制答案） |
| `scripts/screen_rank.py` | **硬门禁**：全量覆盖、枚举/范围、逐字引文、冲突升级、reason 非占位；确定性打分、版本合并、冲突队列、遗漏/不确定；输出 JSON/CSV |
| `scripts/assemble_outputs.py` | 再次门禁后写 `/app/output` 全部产物；按 `output_contract` 映射字段与文件名（含 JSON↔MD、CSV 适配、未知字段指针）；`result.json` = `case_id` + 全部 contract 字段 |
| `scripts/selfcheck.py` | 合成案例端到端 + 负例自检（32 项） |
| `scripts/probe_env.py`、`scripts/litlib.py` | 可选环境探测；共享的规范化/引文匹配/契约解析库 |
| `reference/*.md` | 字段与输出 schema、判定边界/版本合并/冲突升级细则、分项打分与算例、交付前检查 |
| `templates/*.json` | judgment / ranking / result 空白模板 |
| `examples/` | 合成输入 + 完整示例输出（明确标注示例，非正式案例答案） |

**关键流程**：`discover_input` → `extract_sources` → `make_worklist` → Agent 逐条写
`judgments.jsonl`（decision/tier/6 个分项/理由/逐字引文/条款命中/原因码/版本指向）→
`screen_rank`（门禁+打分+合并+排序）→ `assemble_outputs` → 交付前自检。

**针对评分点的设计**：

- **相关性判断与标准一致**：先拆问题要素（对象/人群/设计/结局/时间/类型），逐条对照输入标准写
  `reason`+`criteria_hits`；输入给了标签词表或条款就强制使用；标题关键词不作判据，关键词陷阱
  （标题命中但对象/设计不符）被明确排除并计入报告。
- **关键文献在用户会看的位置**：结构化分项 → 固定公式 → 固定平局链；include 按 core/method/
  background 分层；group 去重后只占一个排位；`k` 支持输入指定或默认；预印本不会把正式版挤走。
- **每条决定可复核**：每条记录都保留在 `screening.json/csv`；每条 include 至少一句逐字引文并
  定位到 `文件#bNNNN` 或 title/abstract；排除有原因码与理由；分数公式、平局键、k 依据写进
  `result.json` 与报告；同样输入+judgments 重跑结果确定（自检验证 sha 一致）。
- **去重与版本**：DOI/arXiv/PMID/PMCID + 标题/作者/年份规则合并，canonical 正式发表版 > 预印本 >
  更完整元数据；同名不同作者不强行合并（进 ambiguities）；agent hint 需相似度/共享标识支持。
- **冲突处理**：输入互相矛盾的 reviewer 意见不取平均、不静默裁定；默认 `maybe`+`needs_human_review`
  并进 human_review 队列；覆盖必须写 `override_reason` 并给证据；synthetic fixture 只当规则测试。
- **信息不足与异常**：缺摘要/元数据/范围模糊 → `maybe` + 原因码，不为了缩小待定区而猜；空候选、
  PDF 无法解析、契约未知字段、大量同分均有明确处置；`status` 诚实。
- **生态与复用**：无案例硬编码；输入 schema 不固定也由 discovery 规范化并保留 `supplied` 原字段；
  模板、字段表、算例、负例自检齐全，其他人可直接套用到别的候选集/标准。

## 好效果

**已做的本地真实执行（合成案例，非平台分数）**：

- `python3 scripts/selfcheck.py --work /tmp/lit_selfcheck` → **PASS (32/32 checks)**：覆盖 8 条
  记录全量筛选、include=4/maybe=2/exclude=2、预印本+正式版合并（canonical=正式版）、k=3、
  关键对题 RCT 排第 1、标题关键词陷阱被排除、冲突记录进入人工复核、缺摘要进入 omissions、
  关键词偏差报告、重跑排序 sha 一致、9 个 contract 字段全部映射到非空文件、未知字段生成指针、
  4 个负例（漏判、伪造引文、冲突被静默 include、confidence 越界）全部被门禁拒绝。
- 合成案例上的**朴素词面基线**（只按标题与问题关键词重叠排序、不去重、不读摘要）前三为
  `pub-1`、`preprint-1`、`conflict-1`：同一篇 RCT 的预印本重复占掉一个位置；小鼠标题的
  `trap-1`（4 个词面命中）排在第 4，反超真正有用的 `method-1`（2）与 `bg-1`（0），且冲突记录
  未标人工复核。本 Skill 的前三为 `pub-1`（正式 RCT，预印本合并进同一组）、`method-1`（方法
  参考）、`bg-1`（背景），`trap-1` 以 `wrong_population`/`wrong_outcome` 排除，`conflict-1`
  进 human_review 队列并写入报告。这只是自检中的**合成对照**，用于证明机制；**不是平台评测
  结果，也不代表正式案例得分**。

**真正由平台产生的证据**：题目由平台在 3 个固定案例上、用官方 DeepSeek Harness 分别运行基础
Agent 与加载本 Skill 的 Agent（3 次重复），按实际效果/使用增益/创新增益/可靠体验/生态贡献
评分，并固定白板对照。本提交包不预置、不冒充任何平台分数；`SUBMISSION.md` 与输出中未写入
任何凭证或 API Key。

**可独立复现**：`python3 scripts/selfcheck.py --work /tmp/lit_selfcheck`（仅标准库，无网络）；
合成输入与输出位于 `examples/`；在正式案例上按 `SKILL.md` 的 Step 0–6 依次执行即可产生
`/app/output` 的 `result.json` 与全部产物。
