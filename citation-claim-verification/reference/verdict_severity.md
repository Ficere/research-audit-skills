# 判定（verdict）、状态（status）与严重度（severity）

## 1. 三个状态

| `status` | 含义 | 典型情形 | 必填 |
|---|---|---|---|
| `issue` | 已立证的问题 | 数字矛盾、引文不支持、方法缺陷、规范缺失 | `why`、`suggestion`、至少一条本地证据、`severity` ∈ critical/major/minor |
| `no_issue` | 已核查未发现问题 | 核对了数字/引文/声明且一致 | `why` 写清核查范围与为何没问题；`severity=none` |
| `needs_review` | 无法在输入内判定 | 原文未随包、撤稿状态查不到、只有摘要 | `why` 写清缺什么、怎样能查；`suggestion` 写核查动作；`severity=none` |

## 2. 判定与状态必须一致

| `status` | 允许的 `verdict` | 说明 |
|---|---|---|
| `issue` | `partially_supported` / `not_supported` / `contradicted` | 引文部分支持/不支持，或主张与来源矛盾 |
| `no_issue` | `supported` / `no_defect_found` | 引文完整支持，或核查项未发现缺陷 |
| `needs_review` | `unverifiable` | 输入不足、外部信息无法核验 |

- `contradicted` 用于「材料内两处互相矛盾」或「主张与已给来源直接冲突」；不能凭记忆说
  某文献与主张矛盾。
- `unverifiable` 不得伪装成 `not_supported`，也不得把「没找到」写成「不存在」。

## 3. 严重度（只对 issue）

| `severity` | 含义 | 例子 |
|---|---|---|
| `critical` | 动摇核心结论或诚信 | 编造引用/数据、核心结果与表格矛盾且无法解释、把撤稿研究当主依据、无伦理审批的人体数据 |
| `major` | 影响主要结论的可信度 | 因果结论无设计支持、关键混杂未控、样本量/主要终点自相矛盾、引文完全不支持核心主张 |
| `minor` | 局部问题、不改变主结论 | 摘要与结果单个数字不一致、次要引用过度转述、报告缺效应量、声明不完整 |

`severity=info` 仅用于不构成缺陷的提示；问题条目不要用 `info`。

## 4. 判定的决策顺序（避免误报）

1. **先定位**：把主张句在原文找出来，记录定位串和逐字引文。
2. **再找证据**：材料里是否有直接支持/反驳的文字（引文原文、方法、结果、声明）？
3. **再判支持度**：引文/数据支持到哪一步？不一致的写 `support_gap` 或 `quantities`。
4. **不够判 → `needs_review`**：不要升级成 `unsupported`，也不要凭训练记忆补原文。
5. **最后定级**：看该问题对主结论的影响，不按「字数」或「工具调用数」定级。

## 5. 误报清单（校验会直接拒绝）

- 引用逐字不在定位块中（拼错、改词、跨块拼接）。
- 定位块不存在或来源/页码对不上。
- `issue` 没有本地可验证证据（只有外部链接）——应改为 `needs_review`。
- `covered` 的类别没有 finding，或 `no_issue_found` 的类别却有 finding。
- 建议为空话（只有「完善/改进/优化」而没有具体动作）。
- `statistical_reporting` 的 issue 没有 `quantities`；`citation_support` 的 issue 没有
  `support_gap` / `cited_work`。
