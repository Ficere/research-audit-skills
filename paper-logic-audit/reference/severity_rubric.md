# 严重度分级与问题类型（可解释、可复核）

严重度不是“我觉得重要”，而是三个问题的组合答案：

1. **是否影响主结论**（`affects_main_conclusion`）：不修的话，论文核心结论是否不成立或无法被评审接受；
2. **无需新实验即可修正**（`fixable_without_new_experiment`）：改措辞/补报告/补引用就能修，还是必须补实验/补数据；
3. **是否影响可复现性**（`affects_reproducibility`）：别人能否按论文复现分析。

| 严重度 | 判定规则（满足任一） | 典型例子 |
|---|---|---|
| `critical` | 影响主结论且不能靠改一句话掩盖；或核心设计无法回答研究问题；或同一数据被用来支持相反方向的主结论 | 横断面/观察性设计 + 全文主结论宣称因果；无对照却宣称疗效；关键分母/样本量自相矛盾导致结果不可解释 |
| `major` | 明显削弱一个主要主张但主结论仍可能成立；或影响可复现性；或可定位的错误引用/统计矛盾 | 摘要与结果数字不一致；引言承诺的分析未交付；p ≥ 0.05 写成 significant；“proves” 但只有单中心小样本；引用了不存在的文献编号；p 值缺检验/样本量 |
| `minor` | 不影响主结论、不改也能读懂；主要是规范/表述/补充说明 | 缺 Limitations/数据可用性声明；缩写未定义；单句措辞可更严谨但结论不变；未说明测量细节 |

写 finding 时给出 `severity_basis`（三个布尔值 + 一句 `text`），并保证与 `severity` 一致：

- `critical` 一般 `affects_main_conclusion = true`；
- `minor` 一般 `affects_main_conclusion = false`；
- 若自评 `confidence = low` 却标 `critical`，请改 `status = needs_review` 或先核实。

**防止“全是中”**：一批 finding 里同一严重度不应占 80% 以上；按上面的规则逐条校准。
若确实都同档，在报告/`run_notes.json` 里说明理由。

---

## 问题类型（`type`）——与“是否成立”分开记录

| type | 含义 | 例子 |
|---|---|---|
| `error` | 可以直接判定为错的陈述/引用/统计措辞 | 数字前后矛盾；引用 [7] 不存在；p = 0.11 写成 significant；方法说自报、讨论说客观测量 |
| `insufficient_evidence` | 陈述可能对，但现有证据/报告不足，不能支撑该强度 | 结论超出设计；承诺分析未交付；p 值缺检验与 n；没有对照 |
| `norm` | 学术规范/声明缺失（多为 minor） | 缺 Limitations、数据可用性、利益冲突、伦理审批；缩写未定义 |
| `suggestion` | 不是错误，而是可执行的改进建议（需明确标出是建议） | 建议报告效应量与置信区间；建议补充敏感性分析 |
| `unverifiable` | 现有输入无法确认（引用无法获取、图表未提取、被截断的章节） | 参考文献表解析失败；扫描件无文本；原文段落缺失 |

规则：
- 待复核的条目 `type = unverifiable` 或 `status = needs_review`，**不要伪装成确定错误**；
- 不要为了凑覆盖把 `suggestion` 写成 `error`；
- 一个问题只报一次：同一句同时触发多个 check 时，选最贴切的类别（例如 p 值与措辞矛盾 →
  `statistics/error`；观察性设计 + 因果结论 → `argument/error`）。引文数字不一致归 `consistency`。

---

## 严重度示例（反面 vs 正面）

- ❌ “结论过强，建议修改。”（无定位、无依据、不可执行）
- ✅ `argument/error/major`：quote = “Our findings demonstrate that short sleep causes impaired
  glucose tolerance.”；locator = Discussion · b0010 · 句 1；why = 方法为横断面调查且未随机化，
  无法识别因果；suggestion = 将 “causes” 改为 “is associated with”，并在 Discussion 明确
  横断面设计不能建立因果，删去 “will prevent diabetes” 的预测句。

- ❌ “p 值有问题。”
- ✅ `statistics/insufficient_evidence/major`：quote = “…(6.8 vs 5.9 mmol/L; p = 0.03)”；why =
  未给检验名称、统计量、自由度、各组 n 或 95% CI，无法复现；suggestion = 报告检验方法、
  统计量与自由度、两组样本量及差值 95% CI。
