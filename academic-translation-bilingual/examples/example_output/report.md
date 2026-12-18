# 学术翻译与双语写作报告

- **case_id**: `SELF-TR-01`
- **status**: `ok` — all source segments translated; checks passed (flags acknowledged with human confirmations if any)
- **language**: en → zh
- **segments**: source 21 | translated 21 | omitted 0
- **flags**: total 0 | unacknowledged 0 | acknowledged 0 | by_type {}
- **glossary terms**: 8 | **claims**: 4

## 摘要

21 个源段落已译为中文并逐段对齐；输入术语表 3 条与 8 条锁定术语在译文中一致；数字、单位、引用与模糊限制语/否定核验无未确认标记；参考文献原样保留。

## 术语表（锁定译法）

| source term | target term | locked | source segments | missing | exceptions |
|---|---|---|---|---|---|
| Visible light | 可见光 | yes | 1 | 0 | 0 |
| TiO2 | TiO2 | yes | 3 | 0 | 0 |
| Rhodamine B | 罗丹明 B | yes | 4 | 0 | 0 |
| adsorption capacity | 吸附容量 | no | 1 | 0 | 0 |
| removal efficiency | 去除率 | no | 2 | 0 | 0 |
| catalyst | 催化剂 | no | 1 | 0 | 0 |
| reusability | 可重复使用性 | no | 1 | 0 | 0 |
| dye | 染料 | no | 1 | 0 | 0 |

## 数字、单位、引用与语义边界核验

| 检查 | 说明 | 未确认标记 |
|---|---|---|
| 数字 | 每段源文数值与译文数值一一比对（科学计数、千分位、万/亿、million/billion） | 0 |
| 单位 | 规范单位（mg/L、%、°C、min、USD 等及中文对应）保留 | 0 |
| 引用 | 数字引用 [n]/[a–b] 与作者—年份（含“等”）保留 | 0 |
| 术语 | 锁定源术语出现时目标术语必须出现 | 0 |
| 模糊限制语/否定 | 源文 hedge / 否定在译文中的保留与不增译 | 0 |

_未产生任何核验标记。_

## 关键论断与来源映射

- **C1**（s003）：TiO2 removes 92.5% of rhodamine B within 30 min at 25 °C. 
  - 原文：“removes 92.5% of rhodamine B within 30 min at 25 °C”
  - 译文：“在 25 °C 下于 30 min 内去除了 92.5% 的罗丹明 B”
- **C2**（s004）：The maximum adsorption capacity was 45.2 mg/g. 
  - 原文：“The maximum adsorption capacity was 45.2 mg/g”
  - 译文：“最大吸附容量为 45.2 mg/g”
- **C3**（s005）：The process is not effective at pH 2. 
  - 原文：“it is not effective at pH 2 [1,2]”
  - 译文：“在 pH 2 时并不有效 [1,2]”
- **C4**（s017）：The reusability test was not performed at 5 °C. 
  - 原文：“The reusability test was not performed at 5 °C”
  - 译文：“可重复使用性测试未在 5 °C 下进行”

## 修改记录、人工确认与未解决项

- 修改（s015）：将 'no significant loss' 译为 '未观察到活性显著损失' — 原因：保留否定范围与不确定性，避免误读为“无损失”
- 术语决策：TiO2 — 保留化学式 TiO2，不译成中文名称

## 缺口与限制

- 合成自检案例，非隐藏/正式案例。
- 未做学科专家逐句审校。

## 来源与复用

- `manuscript.txt` (text, ok, text-read, 1114 chars)
- 逐段对齐：`bilingual.md`；可编辑译文：`translation.md`；核验数据：`preserved_facts.json`；
  论断来源：`evidence_map.json`；修改/确认记录：`change_log.json`；重跑：`validate_outputs.py` → `assemble_outputs.py`。
