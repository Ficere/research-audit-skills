# 证据、定位器与最小充分证据

## 1. 定位器格式

```
S<source_id>:p<page>:b<block_id>@<start>-<end>
```

- `S1`：`sources.json` 里的第一个来源（按输入文件顺序）；`p3`：第 3 页（TXT/HTML 为 p1）；
  `b0011`：该页第 11 个块（`materials.txt` 里 `[S1:p3:b0011]`）；`@start-end`：块内字符区间
  （块文本按空白归一化后计）；`quote` 是该区间的逐字文本。
- 证据必须来自**来源块**；`claims-to-verify.json`、`case.json`、`task.md` 不是证据来源。
- 校验器会核对：格式、来源/页/块存在、页号一致、`quote` 逐字出现在块中、quote 与原子有内容重叠
  （或含原子数字）、quote 不是过短片段（≥12 个归一化字符）。

## 2. 最小充分证据

- 选**一个句子**或同一块内**相邻两句**（`retrieve_evidence.py` 同时给单句与两句窗口候选），
  覆盖该原子需要的数量/方向/否定/范围即可；不要整页/整段复制。
- 比较类 claim：引文应同时包含两个比较对象/方向（“reduced … compared with dim light”）。
- 数值类：引文需包含 claim 中全部被引用的数量（样本量可在同一来源的另一句作为 context 证据补上）。
- 因果类：引文需含因果/实验措辞（caused/led to/effect of/randomized…），仅 “associated with” 不够。
- 范围/人群：引文需含相同人群/时长；若 claim 的人群原文未研究，不要伪造范围证据，降为 partial。
- 跨页/跨段：写成多条证据（每条各自 locator+quote），在 rationale 里说明衔接；**不要把两块拼成
  一条 quote**。

## 3. 证据关系（relation）

| relation | 作用 |
|---|---|
| `supports` | 支持该原子（用于 supported 的主证据或 partial 的支持部分） |
| `contradicts` | 明确相反/否定（用于 contradicted 或冲突反方） |
| `context` | 补充范围/人群/方法/样本量等上下文（不单独构成支持） |
| `limits` | 限定适用条件/给出限制（可配合 partial） |

同一原子同时有 supports 与 contradicts 时必须写 `conflicts[]`，claim 级不能 plain supported。

## 4. 常见引文错误

| 错误 | 为什么被拒/应避免 |
|---|---|
| 改写/省略/中英意译的引文 | 不是逐字；校验会拒绝 |
| 引文来自另一篇文献的 reference list/标题 | 不是该来源正文块；在校验中查无此块 |
| 引文只主题相关（同一关键词，不同结果） | 内容重叠低或 outcome/方向不符；应降为 insufficient/partial |
| 引文跨两个不连续块拼接 | 无法锚定；分开引用 |
| quote 只有单词/符号 | 过短，不足以作为证据 |
| 用摘要句判定“after 12 months” | 时长在正文未被支持 → 不能 supported |
| 用“not measured”当 contradicted 依据 | 未测量不是证否；应 insufficient_evidence |

## 5. 自查（不看门禁也能做）

1. 把 `quote` 粘回 `materials.txt` 对应 `[S1:p3:b0011]`，逐字核对（包括数字、单位、p 值）；
2. 确认 `locator` 的页/块确实是该句所在（PDF 可在 `materials.txt` 搜 `--- page N ---`）；
3. 确认 `preserved` 里的每个约束都在 rationale/证据里被处理；
4. 有冲突时两边都列出；有范围差异时写 limitations；没找到时写 searched/unverified。
