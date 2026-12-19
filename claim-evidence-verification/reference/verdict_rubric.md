# 四级判定规则（supported / partially_supported / contradicted / insufficient_evidence）

## 1. 定义（判的是“该子判断”）

| 判定 | 含义 | 需要什么 |
|---|---|---|
| `supported` | 来源明确陈述了子判断的**全部关键内容** | 同一 outcome、同一比较方向/否定、数量/显著性与原文一致、人群/时长/条件一致（或原文明确覆盖） |
| `partially_supported` | 只支持一部分 | 数量对但范围/人群/时长的证据不同或未覆盖；比较对但因果只到关联；复合子句只支持其一；只支持方向不支撑数值显著性 |
| `contradicted` | 来源明确给出相反结果 | 明确的相反方向（increase vs decrease）、肯定/否定的直接相反（“did not reduce” vs “reduced”）、或明确的 null 结果否定所断言的效应（“total sleep time did not differ” 否定 “increased total sleep time”）。**必须写清相反信号** |
| `insufficient_evidence` | 没有足够证据、只主题相关、未测量、推断超出原文、无法由原文确定 | rationale 写清“哪里没有”；**不是被实验证否** |

**核心界线**：
- “主题相关但没陈述该结果” ≠ supported（→ insufficient_evidence 或 partial）；
- “未测量/无显著差异/超出研究范围” ≠ contradicted（除非原文明确否定该效应或给出相反结果）；
- “关联” ≠ 因果；因果 claim 只有 association 证据 → 至多 partially_supported；
- 冲突来源不平均：保留双方，claim 级 often `partially_supported` + `verdict_qualified`；
- 一个子判断只有部分证据时，不拔高 claim 级：任一 supported 且有其他 → partially_supported。

## 2. 必须保留的约束

| 约束 | 例子 | 判定影响 |
|---|---|---|
| comparator / direction | “higher than”, “reduced by 7.5 minutes” | 方向相反 → contradicted；方向未出现 → partial/insufficient |
| negation | “did not reduce”, “no significant difference” | 原文肯定而 claim 否定（同一结果）→ contradicted；原文未提否定 → 不能 supported |
| significance | “p=0.004”, “95% CI 4.1-10.9”, “significant” | claim 引用显著性而原文没有 → 降级；方向支持但 p 不同 → partial（或 contradicted 若明确相反） |
| quantities | “64 healthy adults”, “7.5 minutes”, “12 months” | supported 要求都出现在证据中（`sixty-four` 与 `64` 等价）；缺样本量可用人群上下文证据补齐 |
| scope / population / duration | “older adults with insomnia”, “after 12 months” | 原文只研究 healthy adults 18-45 / 14 天 → partial + limitations |
| conditions | “in the 2024 trial”, “compared with dim light”, “in mice” | 多子句共享条件时传播到每个原子；检索时用来定位正确试验 |
| causal vs associative | “causes” vs “associated with” | 因果 claim 需因果/实验措辞；只有关联 → partial，reason 写明 |

## 3. 示例（合成，非正式案例）

| claim / 子判断 | 来源 | 判定 |
|---|---|---|
| 2024 试验 64 健康成人，节律光使入睡潜伏期缩短 7.5 分钟（p=0.004） | 原文同时给出 64 人、−7.5 分钟、95% CI、p=0.004 | supported |
| 同一试验中节律光使潜伏期**增加** 7.5 分钟 | 原文为缩短 7.5 分钟 | contradicted（方向相反） |
| 节律光使**老年失眠者**缩短 7.5 分钟 | 原文只研究 18-45 健康成人且明确未测老年/失眠 | partially_supported（数值来自另一人群；范围不支撑） |
| 节律光在 12 个月后改善记忆 | 原文“记忆未评估”“无 14 天以上随访” | insufficient_evidence（不是 contradicted） |
| 2024 试验中节律光降低潜伏期(p=0.004) **且**增加总睡眠时间 | 总睡眠时间“did not differ (p=0.41)” | A1 supported + A2 contradicted → claim partially_supported |
| 节律光降低成人入睡潜伏期 | 2024 试验 −7.5 分钟；另一队列 +2.1 分钟 | partially_supported + conflicts（双方位置）+ verdict_qualified |
| 2024 试验中节律光**没有**降低潜伏期 | 原文明确 −7.5 分钟 | contradicted（否定被肯定结果否定） |
| 节律光**导致**睡眠质量持久改善 | 原文未测长期睡眠质量/因果机制 | insufficient_evidence（原因果未检验） |

## 4. claim 级判定推导（校验器会核对）

- 全部子判断 `supported` → `supported`
- 有 `supported` 且还有其他 → `partially_supported`
- 无 `supported`，有 `partially_supported` → `partially_supported`
- 无 supported/partial，有 `contradicted` → `contradicted`
- 否则 → `insufficient_evidence`

存在 `conflicts[]` 时 claim 级不能是 `supported`，必须有非空 `verdict_qualified`。

## 5. 冲突处理

- 写 `conflicts[]`：反方每条 `{relation:"contradicts", locator, quote}`（或与主判定相反的一方），
  同时 `evidence[]` 保留支持方与反对方；
- claim 级 `verdict_qualified` 形如：
  `"partially_supported — supported in the 2024 healthy-adult trial but opposite direction in the community cohort; both locations kept"`；
- 不平均、不选择“更权威”的一方（除非 task.md/材料给出明确层级）；把差异原因（人群/设备/方案）
  写入 `limitations`；把哪一方可推广写入 `unverified_aspects`。
