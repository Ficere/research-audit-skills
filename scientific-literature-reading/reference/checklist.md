# 交付前自查清单

## A. 任务与结果（对应「实际效果 40」）

- [ ] `reading_plan.questions` 覆盖 case.json 声明的每个问题与 task.md 的每个子任务；类型正确。
- [ ] 每个问题都有答案；至少 1 个 `ok`；材料未报告的问题标 `unanswerable` 且写了 `why_unanswerable`+`searched_scope`。
- [ ] 每个 `ok`/`partial` 答案的结论与证据引文一致，没有把「未报告」写成「没有」，没有把「无显著变化」写成「无影响」。
- [ ] 抽取字段完整（题目要求的字段全部出现；缺失写 `null` + 说明）；单位/口径与原文一致。
- [ ] 计算题有 `derivation`（formula/inputs/result）；答案数字可追溯到引文或推导。
- [ ] 翻译保留所有数字/单位/否定/强度；术语表译名在译文中出现；原句放 `evidence.quote`。
- [ ] 核验题列出双方原句与定位；不越出材料裁决真实效应。
- [ ] 每条证据可回查：`block_id` + `file` + `locator`（页码/段落/行号）齐全，`quote` 逐字。

## B. 可核验与效率（对应「使用增益」）

- [ ] 报告第 3 节每题都有证据表（块/文件/定位/逐字引文/说明）；第 5 节有证据索引；
      `result.json.evidence` 与报告一致。
- [ ] 复核者只凭 `materials.txt` + `answers.json` 能逐条核对结论；不需要重读整篇论文。
- [ ] 材料解析失败/无页码/扫描件在 `uncertainties.json` 与报告第 7 节如实写明。
- [ ] 同一输入重跑得到一致的 `answers`/`evidence`（确定性脚本，块 id 稳定）。

## C. 方法改进（对应「创新增益」）

- [ ] 数值硬约束：答案数字必须来自引文/问题/推导；不靠自述。
- [ ] 翻译数字不变 + 术语表校验；抽取字段与原文单位一致。
- [ ] 不可回答有「已核查范围」结构（files+queries），不是一句「没有」。
- [ ] 定位校验（file/locator/page）防止虚构页码与错配引用。
- [ ] `find_evidence.py` 检索（literal/grep/BM25）+ `--show` 让引用成本低于人工翻页。

## D. 可靠体验（对应「可靠体验 10」）

- [ ] 空材料、PDF 解析失败、超长文档、缺字段、冲突结论、翻译歧义都有处置（见 SKILL 异常表）。
- [ ] 命令行可复制；错误码有修法；门禁不通过时 `status=partial` 并输出可继续修的报告。
- [ ] 不联网；仅用 Python 标准库；不依赖作者个人文件。

## E. 生态贡献（对应「生态贡献 10」）

- [ ] `SKILL.md` 写清用途/适用/不适用/规则/工作流/异常/限制；`reference/` 解释 schema 与规则；
      `examples/` 有合成案例并标注非正式答案。
- [ ] 脚本无案例硬编码、无预置答案；`output_contract` 自动映射；产物全部文本（无 PDF/DOCX/PNG 进 outputs）。
- [ ] `SUBMISSION.md` 三节与提交版本一致；`GITHUB_URL.txt` 未登录可访问。
- [ ] 提交包仅文本扩展名（.md/.json/.py/.csv/.txt/.svg/.html/.yaml），≤50 文件，≤2MB。

## 常见返工点

1. 引文改写了原文（漏词/改数字/拼接）→ 从 `--show` 复制原句。
2. 答案里有原文没有的数字 → 补引文或推导；否则删掉或标 `unanswerable`。
3. `ok` 但没证据、`partial` 但没写限制、`unanswerable` 但没写范围 → 按 schema 补。
4. 把 `pdf` 页数猜错或无页码却写 `page` → 按块的 `locator` 写，`stream` 不写 page。
5. 翻译改了数字/术语表译名没出现 → 保留数字，按 glossary 译。
6. 计划漏掉 case.json 的问题 → 对照 `questions.json` 逐个补。
