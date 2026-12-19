# 来源解析与证据检索

## 1. 来源解析（extract_docs.py）

- 读取 `/input` 下论文/材料（PDF/DOCX/HTML/TXT/MD/JSON/CSV）；排除 `claims-to-verify.json`、
  `case.json`、`task.md`、`README.md` 与 `output/`/`submission/`（它们不是证据来源）。
- PDF 路由（按可用性）：`pdftotext -layout` → `pypdf`/`PyPDF2` → `fitz` → `pdfplumber` →
  内置回退（FlateDecode + `Tj`/`TJ` 操作符）。DOCX 用 zip+XML；HTML 去标签；JSON 展平；CSV 行。
- 每个来源：`source_id`、`path`、`sha256`、`kind`、`route`、`errors`、`pages[{page, blocks[]}]`。
  每个块：`block_id`、`text`、`section`（根据标题行/常见章节名推断：Abstract/Introduction/
  Methods/Results/Discussion/References 等）。
- 扫描 PDF 无文本层 → `route=failed` + errors；用运行时 OCR/PDF 工具转文本后重跑，不编造。
- HTML 会被转成文本块（不做 DOM 结构）；如需网页片段/图表定位，配合 HTML 解析或运行时工具。

## 2. 检索（retrieve_evidence.py）

- 候选单位：来源中每句 + 同块相邻两句窗口；都带块内字符区间（用于 locator）。
- 打分（**只是候选排序，不是判定**）：
  - 内容词 IDF 覆盖率（越稀有、越匹配的术语权重越高）最高 55 分；
  - 数字/数量匹配：每个数字 12 分，全部数量出现 +10；p 值/显著性匹配 +8；
  - 比较方向匹配：同向 +6，反向 −4；
  - 否定：claim 为否定且引文含否定 +4；
  - 范围：每个匹配的 scope 词 +3；
  - 相邻两句窗口若把肯定比较与否定混在一起且原子非否定：−8；
  - 过短（<40 字）片段 −8；标题/主区/References 不作为单元（所有块都可检索，但 section 会
    标注 References，Agent 应优先正文/摘要/结果，不把参考文献表当证据）。
- 每个原子保留 top 8 候选（同文去重），带：
  `score`、`term_coverage`、`quantity_match`、`all_quantities_present`、`direction_in_quote`、
  `negation_in_quote`、`significance_match`、`scope_hits`、`causal_markers_in_quote`、
  `mixed_polarity_in_quote`、`locator`、`quote`、`source_id`、`page`、`block_id`、`source_heading`。
- **限制**：不做语义嵌入/同义扩展；同义改写可能排在后面（用 `materials.txt` 全文补找）；
  数字词规范化（sixty-four→64）；范围匹配是词元级 60% 放宽。

## 3. 草稿（suggest_verdicts.py）不是最终判定

`--write` 根据信号生成可编辑草稿：

- 无候选/低分 → insufficient；
- “not measured/not assessed”且未给出结果 → insufficient；
- claim 为否定而 top 为肯定同向 → contradicted；
- 方向相反 → contradicted；null 结果（did not differ）+ claim 断言效应 → contradicted；
- 信号冲突（近分候选方向相反）→ partially_supported + 双方 conflicts；
- 因果缺因果措辞、数量缺失、范围未覆盖、引文混合极性 → partial；
- 数量全中且方向匹配/方向匹配、覆盖率高 → supported。

已知盲点：**草稿只看词面/数字，可能把另一结果/另一队列的同类句当支持**（例如把“增加潜伏期”
误配给“增加总睡眠时间”）。所以必须逐条读 top 候选的完整块上下文（`materials.txt`），必要时自己
在 `assessments.json` 改判并重写 rationale/证据。`draft: true` 与 `hint` 字段应在最终版本去掉。

## 4. 多来源/冲突

- 同一 claim 的证据可来自不同来源；`conflicts[]` 记反方；`claim.verdict_qualified` 写限定语；
- 来源差异原因（人群/设备/方案/剂量/时长）写入 `limitations`；无法确定哪方推广写入
  `unverified_aspects`；
- 不因“文献 A 更权威”而丢弃 B，除非任务明确要求层级。
