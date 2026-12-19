# SUBMISSION — 科研检索：找到文献，也保留筛选依据

## 好任务

**真实问题**：文献检索的交付物常被写成“我找到了 N 篇相关论文”，但读者看不到：研究问题怎么拆、检索式是什么、用了哪些数据库/过滤条件、每条结果为什么算相关、重复导出怎么合并、两个来源元数据冲突时保留了什么、还有什么没找到。本题（`challenge-baddb1f9`，文献检索领域总课题）公开范围说明：固定研究问题、九篇真实署名论文、实际查询输入与全记录筛选；明确声明是有限快照、不要实时数据库/全局召回/虚构人工复核，且 search09 的合成重复导出与冲突意见是**标注过的输入 fixture**，不是期望答案。做成 Agent 可调用的 Skill 后，平台会在 3 个固定案例上比较加载前后的结果。

**为什么值得做**：可追溯性必须落在结构上——每个原始命中都映射到一个唯一簇、每个簇都有一条带逐字证据/原因码的决策、每个纳入项有可解释排序、每个冲突/遗漏都有去处。本 Skill 把检索链固化为 `ingest → dedupe → screen（先标准后筛选，全记录）→ finalize（冲突/遗漏/报告/门禁）` 的确定性流水线，任何人可按产物复核每条结论。

**边界**：不联网、不补造文献、不合并同题不同作者、不裁决冲突或 fixture 意见、不做系统综述质量/偏倚评价；不声称实时数据库或全局召回。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、运行契约、Step 0–6 工作流、标准/决策/排序规则、异常表、限制）。资源：41 个 UTF-8 文本文件，约 390 KB。

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 主流程、何时触发、每步命令、决策/排序/冲突纪律、异常处理、限制 |
| `scripts/common.py` | 契约字段展开、case_id、JSON/哈希、DOI/PMID/arXiv/标题归一、分词、逐字引用校验（空白/标点归一） |
| `scripts/discover.py` | 输入清单 + sha256 + `output_contract` 字段 + 任务提示（只读） |
| `scripts/ingest.py` | 递归抽取研究问题/实际查询/导出记录/输入意见/标准；PDF/TXT 全文抽取（pdftotext→pypdf→pymupdf→预提取）；每条记录带文件/JSON 路径/数据库/查询/rank 来源；缺字段不补 |
| `scripts/dedupe.py` | 可解释去重（DOI/PMID/arXiv；标题+年；标题+第一作者+年差≤1）；同题不同作者不合并；字段冲突、标题碰撞、待仲裁全部入账；raw→簇 一一映射 |
| `scripts/screen.py` | 生成 all-record `screening_sheet.csv` + 词命中信号（仅辅助）；校验每簇决策：逐字引用必须真实存在、exclude 必须合法原因码、缺/多/未知簇失败；计算透明排序（权重/分项/证据强度由证据来源定） |
| `scripts/finalize.py` | 构建 `conflicts.json`（字段冲突/标题碰撞/意见与 fixture 全部 unresolved、fixture label）、`omissions.json`（零命中、无记录库、元数据缺口、无全文、未覆盖 facet、未执行下轮查询、范围限制）、`evidence_log.json`、`report.md`；按契约自动填字段并组装 `result.json` + `validation.json` 门禁 |
| `scripts/selfcheck.py` | 合成案例端到端自检（59 条断言，含 4 组负例 + 确定性） |
| `reference/screening_rules.md` | 先标准后筛选、决策/原因码、证据强度、排序公式、冲突/fixture 纪律、遗漏口径 |
| `reference/data_model.md` | 输入别名、中间/输出 JSON 结构、provenance、手工 records_raw 入口 |
| `reference/quality_checklist.md` | 交付前清单 |
| `templates/*.json` | criteria / screening_decisions / records_raw 模板 |
| `examples/synthetic_case/` | 合成输入：问题 + 3 查询（1 零命中）+ 3 库导出（10 原始记录、重复冲突）+ 全文 + 2 条 fixture 意见 |
| `examples/example_output/` | 该输入的真实运行产物（明确为示例，非正式答案） |

**关键设计（逐条对应评分点）**：
- **任务完成度**：全记录筛选（簇 8/8）；`finalize.py` 自动把 `research_questions/search_plan/queries/criteria/records/screening/ranking/conflicts/omissions/report/evidence_log/status` 等契约字段填为真实产物，缺字段 FAIL；`case_id` 必有。
- **结果正确性**：去重有明确规则且不丢记录；**逐字引用硬校验**（空白/标点归一后子串；伪造引用直接拒）；exclude 原因码枚举；`facets_matched` 必须来自已定义 facet；evidence_strength 由引用实际来源（全文/摘要/标题）决定，不允许自报更高；排序分数=分项×权重，可复算。
- **结果完整性**：覆盖问题/查询/导出/全文/意见/manifest 各类输入；字段冲突、同题碰撞、零命中、无记录库、元数据缺口、无全文、未覆盖 facet 全部出现在产物。
- **可核验性**：每个簇保留每个成员记录的 provenance（文件/路径/数据库/查询/rank）与 `record_to_cluster`；引用验证结果入 `screening.json`；排序分项/权重入 `ranking.json`；输入 sha256 在 manifest/sources；`evidence_log.json` 串起 5 个阶段；重跑字节一致。
- **使用增益**：把「盘点 → 抽取 → 去重 → 写标准 → 全记录决策 → 校验/排序 → 冲突/遗漏/报告」固化为固定命令；没有标准/没有证据/漏记录都会被门禁拦住，减少漏筛、错引、误合并、遗漏冲突。
- **创新增益**：fixture 感知（自动识别输入意见/冲突为 fixture 并标 `input_fixture_not_ground_truth`，不采信）、身份字段冲突与标题碰撞的分离处理、证据位置自动判定强度、遗漏与范围声明由产物自动生成（含「未执行」的下一轮查询）、零第三方依赖。
- **可靠体验**：任意嵌套导出递归抽取；PDF 多级回退并在失败时明确提示用 harness 工具补全文；空结果/缺字段/未知结构有明确报错与手工入口；所有脚本 `--input/--work/--output` 参数化、幂等。
- **生态贡献**：规则/模板/示例/自检/数据模型齐全；换问题/数据库/导出仅需重写 `criteria.json` 与 `screening_decisions.json`；无案例硬编码。

**最小调用示例**（合成，非正式案例）：
```bash
SKILL=/skills/weekly-skill; I=/input; W=/app/work; O=/app/output
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/discover.py" --input "$I" --output "$O"
python3 "$SKILL/scripts/ingest.py"   --input "$I" --work "$W"
python3 "$SKILL/scripts/dedupe.py"   --work "$W"
# 读产物与 task.md → 写 $W/criteria.json
python3 "$SKILL/scripts/screen.py"   --work "$W"     # 生成 all-record 清单
# 逐条判断 → 写 $W/screening_decisions.json
python3 "$SKILL/scripts/screen.py"   --work "$W"
python3 "$SKILL/scripts/finalize.py" --input "$I" --work "$W" --output "$O"
```
示例在 `examples/`（`SELF-LIT-01`，自造）。

**适用条件**：输入提供研究问题/查询/文献导出或论文全文，要求筛选、排序、去重、冲突/遗漏说明与可复核结果；Python 3.9+ 仅标准库（PDF 抽取可选依赖 pdftotext/pypdf/pymupdf）。

## 好效果

**本地真实执行证据（合成自备案例，非隐藏/正式案例）**：
`python3 outputs/scripts/selfcheck.py --work work/selfcheck` → **`RESULT: PASS (59/59 checks)`**：
1. **抽取**：1 问题 / 4 查询（含 1 条从导出容器推导并标记的 SemanticScholar 查询）/ 10 原始记录 / 2 条 fixture 意见（2/2 识别）；
   全文 `paper_g7.txt` 被归为 provided_paper；
2. **去重**：10 → 8 簇（DOI 重复合并 1、全文按 DOI 归并 1）；`a1` 簇 year(2020/2021)、venue(Materials/Materials Letters)
   双冲突 + 待仲裁；同题不同作者 2 簇**未合并**并生成 `title_collision_not_merged`；raw→簇映射 10/10；
3. **筛选**：首跑只生成清单（退出 3 提示写决策）；补齐后 8/8 簇均有决策：include 3 / maybe 1 / exclude 4；
   引用在空白/标点归一后可定位；`locator` 与真实位置一致（全文引用→strong、摘要→medium）；
4. **排序**：score = 0.40·facet_coverage + 0.25·evidence_strength + 0.15·metadata_completeness +
   0.10·design_match + 0.10·recency；全文簇 0.9 排第 1、两个摘要簇 0.8 随后；分项/权重全部落盘；
5. **冲突/遗漏**：`conflicts.json` 4 条（字段冲突、2 条同题碰撞、fixture 冲突意见）全部 unresolved，
   意见冲突带 `input_fixture: true` + `label: input_fixture_not_ground_truth`，两条意见原样保留；
   `omissions.json` 含零命中 Crossref 查询、`databases_without_records=[Crossref]`、元数据缺失计数、
   无全文纳入簇、未覆盖 facet 与 `proposed_not_executed` 下轮查询、范围限制；
6. **门禁与确定性**：`finalize.py` PASS（case_id + 8 个契约字段自动填充 + 9 项检查全过）；重跑全链
   `screening.json`/`ranking.json` 字节一致；负例——伪造引用被拒、exclude 缺原因码被拒、缺一条决策被拒、
   契约含未知字段时 finalize FAIL。

**尚未验证 / 限制**：
- 未在平台 3 个固定隐藏案例上运行，**没有平台分数**；未做本地「基础 Agent vs Skill Agent」对照（由平台产生）；
- 隐藏案例的导出 schema/字段名未公开：`ingest.py` 用别名+递归容器启发式抽取，若结构特殊，需按
  `reference/data_model.md` 手工写 `records_raw.json`/`questions.json`；抽错/漏抽会被后续计数与校验暴露；
- 相关性判定由 Agent 完成（脚本只算词命中信号并校验证据/原因码）；本包不自动做语义相关性或偏倚风险评价；
- PDF 抽取依赖环境工具：本机无 pdftotext/pypdf/pymupdf，自检用 TXT 全文；真实环境若 PDF 工具缺失，需按
  SKILL 用 harness PDF 工具补 `work/fulltext/<stem>.txt`，否则该记录如实标 `extraction_failed`。

## GitHub

`GITHUB_URL.txt` → `https://github.com/Ficere/research-audit-skills/tree/main/traceable-literature-search`（团队公开仓库新目录；未登录 200 复核；入口 `SKILL.md`）。
