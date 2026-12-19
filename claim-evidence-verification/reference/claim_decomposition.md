# 论断拆解（split_claims.py）

## 1. 什么算“可独立核验的子判断”

- 一个子判断只断言一件事（一个结果/比较/因果/范围关联），能被一句或相邻两句原文支持或反对；
- 并列的两个结果（“降低了 A 且增加了 B”）必须拆开，否则一个 verdict 会掩盖另一半；
- 转折/对比（“but / whereas / while / however / yet / 但是/而/然而”）、分号、条件并列
  （“in trial X, A reduced … and increased …”）拆开；
- “and” 只在两侧都含可核验内容（比较/数字/动词结果）时拆；`older adults and children` 这类名词并列
  不拆；
- 组织方若在 claim 对象里给了 `subclaims`/`atoms`/`parts`，**优先使用**（`pre_split`）。

## 2. 自动拆解规则（确定性）

1. 按句末标点切句（避免小数点拆句）。
2. 按 `;`、`but`、`whereas`、`while`、`however`、`yet`、`although` 及中文 `；，但是/然而/而/并且` 拆。
3. 对 `and`：当左/右都含比较词或数字，且右侧以动词性结果词开头（increased/decreased/reduced/was/
   were/showed/led/resulted…）时拆开。
4. 过短片段（<8 字）并入前一个原子。
5. 多原子 claim：抽取句首条件/时间短语（如 “In the 2024 trial,”），传播到后续原子（并写入
   `preserved.conditions`），避免后续原子在错误试验/队列中检索。

## 3. 每个原子抽取的约束

| 字段 | 规则 | 例 |
|---|---|---|
| `type` | 因果词 → causal；关联词 → association；比较/百分比 → comparison；数字 → numeric；范围/时长 → scope；否则 factual | “causes lasting improvements” → causal |
| `comparator` | 比较词（higher/lower/reduced/increased/compared with/versus/associated…） | “reduced” |
| `direction` | increase: higher/greater/more/increase/improved/rose/elevated…；decrease: lower/less/reduced/decreased/declined/fell…；同时出现 → mixed | “reduced” → decrease |
| `negation` | not/no/never/without/fail to/didn't/cannot/无/未/并非… | “did not reduce” → true |
| `significance` | p 值、95% CI、significant/显著、置信区间 | “p=0.004” |
| `quantities` | 数字+单位/百分比/p 值/CI 范围；剔除纯年份 | “64”, “7.5 minutes”, “p=0.004” |
| `scope` | 人群/样本量/时长（in adults, older adults, n=64, after 12 months） | “older adults”, “after 12 months” |
| `conditions` | 句首条件、compared with、时间/地点短语；多原子时传播句首条件 | “In the 2024 trial,” |
| `required_evidence` | 按类型列出需要什么证据（数量/方向/因果/范围/否定…） | 见 atoms.json |
| `search_terms` | 去停用词后的内容词（含数字） | 用于检索 |

## 4. 人工修正建议

- 自动拆解漏了/多了：直接在 `work/atoms.json` 修改后重跑 `retrieve_evidence.py`；
  保持 `atom_id` 结构（`<claim_id>.A<n>`）与 `preserved` 完整；
- 原子文本过短丢失主语时，补上对象（“increased total sleep time” → “rhythmic light increased total
  sleep time in the 2024 trial”），避免检索到别的结果；补的内容来自原 claim，不改含义；
- 问句 claim：保留问句，但判定围绕它要验证的命题；不可把问句中的前提当事实；
- 非英文：按中文标点/连接词拆分；必要时手工补充原子与 preserved（比较词表以英文为主）。
