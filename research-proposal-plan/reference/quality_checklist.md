# 交付前自检清单（开题报告与研究计划书）

对应题面：立得住（问题具体可证伪、缺口来自材料）、对得上（问题—目标—路线—验证—成果
一一对应）、排得开（周期/经费/数据/人员条件内）、说得清（风险有触发信号与备选、论断与
引用可追溯）；以及可编辑交付与来源映射。

## A. 七要素与对齐

- [ ] 研究背景：`known`/`unknown`/`gap` 三段齐全；gap 是「已知→未知→本研究验证」，不是
      文献罗列；关键事实带 `[K]`/`[C]`。
- [ ] 研究问题 1–3 个；每个有 `falsifiable`（否定条件含阈值/样本/时间口径）。
- [ ] 每个问题至少被 1 个目标 `maps_to`；每个目标 `metric`/`threshold`/`sample`/
      `control`/`timepoint` 五项齐全，`timepoint_month` ≤ 周期。
- [ ] 每个问题至少被 1 个工作包 `covers`；工作包有 `inputs`/`methods`/`outputs`/
      `depends_on`；依赖无环；输出能喂给下一步。
- [ ] 每个工作包至少被 1 个里程碑调度；里程碑有 `month`（≤ 周期）、`deliverable`、
      `acceptance`（指标+阈值）。
- [ ] 每个目标至少被 1 个预期成果 `maps_to`；成果有 `verification` 与 `month`（≤ 周期）。
- [ ] 风险覆盖数据/方法/进度/伦理（或合规）；每条有触发信号、影响、备选方案、决策点
      （`decision_month` ≤ 周期）。

## B. 计划可行性

- [ ] 周期、预算上限、人员/数据条件、伦理/截止日期来自指南/材料（`constraints.sources`），
      没有把设备上限当总预算，没有改数字凑平。
- [ ] 预算逐项 `amount` 为数字、`basis` 有数量×单价/依据；合计 ≤ 上限并给出剩余；
      每项 `months` ≤ 周期；大额项与样本量/机时一致。
- [ ] 里程碑时间与样本量/入组速度/测序周期/功能实验周期一致（如 12 例、2 例/月 → 至
      第 6 月入组 + 分析 1–2 月 → M2 第 12 月合理）。
- [ ] 目标阈值与样本量/功效一致（材料给「每组 64 例」时，阈值/样本/风险口径一致）。
- [ ] 最后里程碑不早于周期的 80%（否则用剩余时间或说明）。

## C. 证据与引用

- [ ] 每个关键论断在 `claims` 里有条目和 `evidence`；`source_data` 的 `quote` 逐字来自
      `file#Lx`（`validate_proposal.py` PASS）；`citation` 的 id 在 `citations` 里。
- [ ] `citations` 只列材料里真实出现的条目；未核验引用 `verified:false` 并进
      `uncertainties`；没有编造作者/年份/DOI。
- [ ] 假设/判断标 `assumption`/`judgment` + `why` + 低 confidence；没有把假设写成事实
      （例如入组速度、未验证的机制）。
- [ ] 每个 claim 至少被背景/问题/目标之一引用；没有孤立论断。

## D. 成稿与可编辑交付

- [ ] `proposal.md`：标题 + 11 个编号章节齐全；表格完整；`[K]`/`[C]` 标记可对应；
      没有遗留占位符（REPLACE / TODO / 待填）。
- [ ] `proposal.docx`：真实 Word（合法 zip、word/document.xml、≥15 段落、≥3 表格）；
      用 Word/LibreOffice 能打开；标题层级正确。
- [ ] `preview.png`（逐页）目视检查：中文无缺字、表格不溢出、编号连续、页面整洁。
- [ ] `proposal.pdf`：`%PDF` 头、≥1 页、可打开；记录是 LibreOffice 矢量还是页面图。
- [ ] `evidence_map.json` / `change_log.json` 与 `result.json` 一致。
- [ ] `result.json`：`case_id`、`status`、契约全部字段（`deliverable`、`preserved_facts`、
      `evidence_map`、`change_log` 等）+ `files` sha256；`finalize.py RESULT: PASS`。

## E. 诚实与边界

- [ ] 材料缺口（如未给入组速度/预算上限）、未核验引用、冲突、需用户/导师确认项都写进
      `uncertainties` 与 `change_log[].manual_confirmation`。
- [ ] 缺 python-docx/Pillow/LibreOffice 时在 `exceptions`/`changes.md` 写明降级（md+预览
      等）与限制，不伪造 Word/PDF。
- [ ] 合成示例/自检输出不冒充正式案例；不编造平台分数或评测结论。

## 一键复查

```bash
python3 /skills/weekly-skill/scripts/validate_proposal.py \
  --canonical /app/work/proposal.json --input /input --work /app/work
python3 /skills/weekly-skill/scripts/finalize.py \
  --input /input --work /app/work --output /app/output
```
