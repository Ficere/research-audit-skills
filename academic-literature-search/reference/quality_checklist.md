# 发布前检查清单（对照评分维度）

## 实际效果（40）

- [ ] **任务完成度**：按约束完成一次真正的检索/筛选，交付 `candidates.json` + `result.json`
  （含契约每字段），不是一段"看起来像检索结果"的文字。
- [ ] **结果正确性**：候选全部来自实际结果文件/实际检索响应（`provenance_all` 有 file+pointer）；
  题录字段按来源真实填充；每条有 `relevance.reason` 与命中概念/位置；排序与规则一致。
- [ ] **结果完整性**：必要时覆盖了研究问题的主要概念/方面（看 `coverage_audit.concept_coverage`）；
  解释性排序不遗漏关键文献（看 `seed_coverage`，如有 seed）。
- [ ] **结果可核验性**：评审可按 `evidence_log.json`（查询）+ `ranked.json`（打分）+ `dedupe_report.json`
  （合并）+ `candidates.json`（provenance）独立复核每条结果。
- [ ] 计数自洽：identified → unique → included/maybe/excluded；`duplicates_removed = input − unique`；
  `candidates_returned` 与 `max_results` 一致。

## 使用增益（25）

- [ ] 相对基础 Agent：更少关键词遗漏/更少不相关结果/更少编造（固定词表扩展 + 概念打分 + 来源保留）。
- [ ] 效率：一条命令重跑 `search_collect → rank → audit`，相同输入字节一致；新增结果放 `$W/results/`
  后直接重跑；`next_round_terms.json` 驱动下一轮补查。
- [ ] 增益可验证：`coverage_audit`（概念覆盖、query precision proxy、seed recall）可直接比较加载 Skill
  前后的检索效果；公平对照可复现。

## 创新增益（15）

- [ ] 超过"多查几条"：概念拆解→扩展→多轮按库查询→可解释打分→覆盖/seed 召回审计→下一轮建议的闭环。
- [ ] 方法改进可验证：相同输入 + 显式阈值/权重可复算；`selfcheck.py` 含 44 项断言与去重/打分单测。

## 可靠体验（10）

- [ ] 触发与易用：`description` 覆盖中英文触发词与反例；Step 0–7 命令/输入输出完整。
- [ ] 稳定性：多种结果结构（OpenAlex/Crossref/EPMC/PubMed/S2/arXiv/通用/网页/CSV/JSONL）、空/错误响应、
  重复运行、无结果、无网络均有明确状态与处置。
- [ ] 异常处理：失败 429/超时、字段缺失、seed missed、查询未执行、年份冲突/窗外 → 有产物与说明；
  不静默、不编造。

## 生态贡献（10）

- [ ] `SKILL.md` + `reference/`（查询规划/排序筛选/覆盖与降级/契约/清单）+ `templates/` + `examples/` 齐备。
- [ ] 可复用：换研究问题只改 case/overrides；换库只改查询模板；`ranking_config.json` 可调权重阈值。
- [ ] 合成自检与示例输出（明确标注非正式案例）可被他人直接运行。

## 交付前命令复核

```bash
python3 "$SKILL/scripts/selfcheck.py" --work "$W"     # RESULT: PASS (44/44 checks)
ls -l /app/output                                      # 对照 output_contract
python3 -m json.tool /app/output/result.json > /dev/null
find /app/output -type f ! -name '*.json' ! -name '*.md' ! -name '*.csv' ! -name '*.txt'  # 应为空
grep -riE 'api[_-]?key|bearer|password|cookie' /app/output  # 应为空（凭据不入输出）
```
