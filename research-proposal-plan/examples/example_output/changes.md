# 来源与修改记录 — SYN-PROPOSAL-01

**文稿**：X 基因调控肿瘤免疫微环境的机制与标志物研究（合成示例） ｜ **版本**：v1 ｜ **周期/预算**：24 个月 / 600000 CNY

## 1. 摘要

按输入材料抽取周期/预算/伦理等约束与真实引用，生成七要素齐全的开题报告与研究计划书（Markdown + Word），所有关键论断带证据映射（引用 / 源数据摘录 / 显式假设），并校验目标-问题-路线-里程碑-风险-成果的一致性与周期/预算可行性。

## 2. 约束与可行性

- 周期：24 个月（来源：guidelines.md#L4, guidelines.md#L5, guidelines.md#L9, guidelines.md#L13）
- 预算：600000 CNY（来源：同上）
- 预算合计：560000.0；上限：600000；未超支
- 伦理/合规要求：需要；截止：2027-03-31
- 人员条件：2 名博士生；1 名博士后
- 数据条件：公开单细胞转录组队列（GEO）；12 例临床配对样本

## 3. 七要素覆盖

| 要素 | 内容数 |
|---|---|
| 研究背景与问题缺口 | known=4, unknown=2 |
| 研究问题 | 2 |
| 研究目标 | 3 |
| 技术路线（工作包） | 3 |
| 阶段计划（里程碑） | 4 |
| 风险与备选方案 | 4 |
| 预期成果 | 3 |

## 4. 论断与证据映射（8 条论断 / 3 条引用）

| 论断 | 内容 | 证据 | 置信度 |
|---|---|---|---|
| K1 | X 在肿瘤组织中相对癌旁高表达（log2FC=1.8, p=0.004） | source_data:prelim_data.md#L3（log2FC=1.8（p=0.004））；citation:C1 | moderate |
| K2 | 公开队列中 X 高表达组 3 年生存率低于低表达组（52% vs 71%） | source_data:prelim_data.md#L4（3 年生存率 52% vs 71%） | moderate |
| K3 | 每组 64 例可在 α=0.05、power=0.8 下检出 0.8 的效应量 | source_data:prelim_data.md#L5（每组 64 例） | moderate |
| K4 | X 可能通过改变肿瘤-免疫互作促进免疫逃逸 | assumption: | low |
| K5 | 10x Genomics 单细胞测序每样本约 6000 个细胞，可满足分析需求 | source_data:prelim_data.md#L6（约 6000） | moderate |
| K6 | 按 28 例样本与 12 个月检测期估算，预算可覆盖主要检测与验证成本 | judgment: | moderate |
| K7 | 体外敲低/共培养体系与组合模型验证在方法上可行 | citation:C2 | low |
| K8 | 该瘤种发病率与死亡负担支持开展预后标志物研究 | citation:C3 | low |

### 引用列表

- [C1] Zhang et al., 2023, Nature Cancer. doi:10.1038/s43018-023-00512-x · references.md#L3（未核验）
- [C2] Smith et al. 2022, Cell Reports. doi:10.1016/j.celrep.2022.110123 · references.md#L4（未核验）
- [C3] 国家癌症中心 2024 年度报告. https://example.org/registry-2024 · references.md#L5（未核验）

## 5. 交付与导出检查

- proposal.md：11902 bytes；章节齐全=True；表格行=44
- proposal.docx：43212 bytes；段落=260；表格=7；XML 合法=True
- preview.png：[1654, 2339]；非空白
- proposal.pdf：924226 bytes；3 页；后端=pillow-pages(3)
- evidence_map.json：8 条论断映射

## 6. 校验结果

- 内容模型校验：PASS（问题 2 / 目标 3 / 工作包 3 / 里程碑 4 / 风险 4 / 成果 3 / 预算项 6 / 论断 8 / 引用 3；源数据摘录核对 4 条）
  - 警告：citation C1 is marked verified=false; record it in uncertainties and do not rely on it for a key claim
  - 警告：citation C2 is marked verified=false; record it in uncertainties and do not rely on it for a key claim
  - 警告：citation C3 is marked verified=false; record it in uncertainties and do not rely on it for a key claim
  - 警告：claim K1 relies on unverified citation C1
  - 警告：claim K7 relies on unverified citation C2
  - 警告：claim K8 relies on unverified citation C3

## 7. 不确定性与需人工确认

- 合成示例引用 C1–C3 未实际核验（verified=false），正式使用前需逐条核对原文与 DOI。
- 临床样本入组速度未在材料中给出，按 2 例/月假设（见风险 R1 与 prelim_data.md#L7）。
- X 促进免疫逃逸为待验证假设（K4），不作为已证实结论。

## 8. 修改记录

- draft：依据指南、前期数据与文献生成初稿
- align_objectives：为 O2 增补样本量与时间点、为 O3 增补对照组，保证目标-问题-成果一一对应（人工确认：导师确认样本量估算（每组 64 例））
- risk_register：按数据/方法/进度/伦理四类补充触发信号、备选方案与决策点

## 9. 文件清单

- 路径与 sha256 见 `result.json` 的 `files`。
