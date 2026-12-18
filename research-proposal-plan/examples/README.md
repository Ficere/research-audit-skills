# examples — 合成自检样例（不是正式案例结果）

`scripts/selfcheck.py` 用这些文件复现完整流水线：**全部为虚构的合成样例**，不代表平台
隐藏案例，也不能当成正式提交的答案。

## synthetic_case/

| 文件 | 说明 |
|---|---|
| `guidelines.md` | 合成项目指南：24 个月、60 万元、2 博士生 + 1 博士后、公开队列 + 12 例配对样本、伦理审查、截止 2027-03-31 |
| `prelim_data.md` | 合成前期数据：log2FC=1.8（p=0.004）、3 年生存率 52% vs 71%、每组 64 例功效、约 6000 细胞/样本、入组 2 例/月假设 |
| `references.md` | 合成引用 C1–C3（DOI/URL；`verified=false`，仅作格式示例） |
| `task.md` | 合成任务说明 |
| `case.json` | 字段→说明契约：`case_id/deliverable/preserved_facts/evidence_map/change_log` |
| `proposal.json` | 提案内容模型：2 问题 / 3 目标 / 3 工作包 / 4 里程碑 / 4 风险 / 3 成果 / 6 预算项（合计 56 万）/ 8 论断 / 3 引用 |

重跑：

```bash
python3 scripts/selfcheck.py --work /tmp/proposal_selfcheck --export-examples
```

自检会生成 `input/`、`work/`、`output/`，跑完整链路与 16 个反例门禁（预算超限、里程碑
超周期、问题无目标、不可证伪、目标缺指标、风险缺触发/伦理类、成果未映射、引用不在
列表、源数据摘录不符、缺七要素、证据类型非法、缺预算上限、缺周期、工作包依赖环、
目标时间点超周期），并验证 Markdown/证据映射确定性。

## example_output/

| 文件 | 说明 |
|---|---|
| `proposal.md` | 可编辑 Markdown 成稿（11 章节 + 表格 + `[K]`/`[C]` 标记） |
| `proposal.docx` | 可编辑 Word（Heading/表格/列表；7 表格、260 段落） |
| `preview.png` / `preview_p*.png` | 真实排版预览页（1654×2339，3 页）— **运行时生成**，因二进制体积不随包分发 |
| `proposal.pdf` | PDF（本机无 LibreOffice → Pillow 页面图 PDF，3 页）— **运行时生成**，不随包分发 |
| `evidence_map.json` | 论断 → 证据 → 引用/源数据映射与引用使用表 |
| `change_log.json` | 修改动作/原因/人工确认 + 系统动作 |
| `changes.md` | 来源与修改记录（约束/可行性、七要素覆盖、证据表、引用、导出检查、校验、不确定性） |
| `result.json` | 契约全部字段 + `proposal` + `checks` + 文件 sha256 |
| `proposal.json` / `validation_report.json` | 本次运行的内容模型与校验报告 |

> 这些输出是**示意输出**，仅展示接口与完整流程，不冒充正式案例结果。
> `result.json.files` / `checks` 记录的是完整运行（含运行时生成的 `preview*.png` 与
> `proposal.pdf`）；后两者因体积原因未随包分发，运行 `render_proposal.py` 即会生成。
