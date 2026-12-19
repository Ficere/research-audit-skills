# 输出契约与字段说明

## 1. 外层字段（统一要求）

所有案例输出都必须有：

| 字段 | 类型 | 要求 |
|---|---|---|
| `case_id` | string | 固定案例编号（C01/C02/C03 或输入 case.json 的 case_id） |
| `result` | object | 主结果：逐候选判断列表 + 计数 + 范围说明（不得用外层字段替代逐候选字段） |
| `evidence` | array | 证据登记：每条含 candidate_id、逐字引文、定位、理由 |
| `status` | string | `成功` / `部分完成` / `无法判断` / `失败`（另给 `status_code`: ok/partial/unable/failed 与 `status_reason`） |
| `uncertainties` | array | 未报告、冲突、权限/范围、材料缺失、提取警告、适用边界 |

`result.json` 同时保留 `source_document`（文件名、sha256、块数）、`output_files`、
`output_contract_map`（若输入给出 output_contract）。

## 2. 逐候选判断（`result.judgments[]`）

| 字段 | 必需 | 说明 |
|---|---|---|
| `id` | 是 | 候选编号，必须来自输入候选清单/组映射（如 `C01-3`、`C01-8`）；不多不少各一次 |
| `verdict` | 是 | **仅二选一**：`应修改` 或 `应保留` |
| `verdict_en` | 自动生成 | `revise` / `keep` |
| `observed_features` | 是 | 观察到的表达特征（字符串数组）；普通语言描述形式，至少 1 条 |
| `context_function` | 是 | 语境功能：本句/本候选在本文此处的功能（≥4 字，落到具体内容） |
| `evidence` | 是 | 数组，至少一条 `{quote, locator, rationale}`；`quote` 必须原稿逐字，`locator` 形如 `¶12 第2句`/`批注101` |
| `handling` | 是 | 处理方向：应修改写“仅删除/收紧/限定……，保留……”；应保留写“保留原文，不改；……承担……功能” |
| `protected_content` | 建议 | 不可丢失的信息（应修改项必填或体现在 handling 中） |
| `uncertainty` | 建议 | 该候选的不确定点；没有则空字符串 |
| `scope_note` | 可选 | 编辑边界说明（范围外/锁定等） |
| `anchor` | 自动 | 候选原文锚点（来自提取结果） |
| `paragraph_index` | 自动 | 候选所在段/块编号（0 起，与 `document.txt` 的 `[¶n]` 一致） |
| `sentence` / `paragraph_text` | 自动 | 决策所依据的上下文，便于复核 |

## 3. `evidence` 字段

```json
{
  "quote": "原稿中的逐字原文（可含候选所在句/相邻句/批注文字）",
  "locator": "¶12 第2句",
  "rationale": "为什么这条原文支持该判断（语境功能/删除后丢失什么/是否越界）"
}
```

- `quote` 会做空白与引号规范化后**逐字匹配**原稿：候选所在段、相邻段、小节标题或
  批注。写不进原文的引文会被 `validate_judgments.py` 拒绝。
- 不得把规则定义、评分指令、脚本触发说明冒充原文证据。
- 至少一条；建议“候选所在句 + 关键限定/相邻句”各一条。

## 4. `handling` 写法

| 判断 | 推荐写法 | 禁止 |
|---|---|---|
| 应修改 | “仅删除句首强调语‘值得注意的是’，保留其后观察对象、比较关系与统计结果；不改写原句” | “改写为：……”“重写整段”“全部删除” |
| 应修改（越界结论） | “仅限缩‘证明’为‘提示’，保留样本条件与观察性设计说明” | 保留越界强度或删除限定 |
| 应保留 | “保留原文，不改；该比较词给出组间方向与显著性，属于结果证据” | “删除该比较词，使句子更简洁” |
| 应保留（范围外/锁定） | “保留原文，不改；该段有【锁定】标记，不在作者编辑范围内” | 修改锁定内容 |

`validate_judgments.py` 会检查：
- 应修改必须说明保留什么（`protected_content` 或 handling 含“保留/不变/其余不动”等）；
- 应保留的 handling 不得以“删除/移除/弱化”开头；
- 锁定段落（显式锁定标记）判应修改会报错。

## 5. 候选组（`candidate_groups`）

输入 `candidate_groups` 的组 id（如 `C01-8`、`C03-12`）是一个候选：
- 只输出该组 id 一次；`anchor` 为组跨度原文；`observed_features` 描述“段内序数枚举”；
- 不要把组成员（如“其一，”“其二，”）单独作为候选输出；
- 处理方向针对整组（保留/修改该列举结构），不针对单个词。

## 6. `status` 取值规则（脚本自动计算）

| 值 | 条件 |
|---|---|
| `成功` | 全部候选已判定、证据均可在原稿定位、校验通过 |
| `部分完成` | 有候选缺判断，或校验存在未解决问题；写明缺项 |
| `无法判断` | 材料缺失/不可读、候选清单无法建立（写明需要什么） |
| `失败` | 流程错误或无法产出结构化结果（写明错误） |

材料缺失、提取失败或锚点未定位时，**不要编造**：写进 `uncertainties`，并尽量给出可复核的
部分结果（`部分完成`）。

## 7. 文件清单（`/app/output`）

| 文件 | 内容 |
|---|---|
| `result.json` | 外层五字段 + `result.judgments` + 计数 + 范围/限制 + 输出契约映射 |
| `judgments.json` | 归一化后的逐候选判断（case_id + judgments + status + uncertainties） |
| `evidence.json` | 扁平证据登记（candidate_id/quote/locator/rationale/段落号/来源） |
| `candidate_table.md` | 一候选一行的核对表（编号/锚点/特征/判断/语境功能/依据/处理方向） |
| `judgment_report.md` | 完整可读报告（范围、逐候选、限制） |
| 其他 | 按 `output_contract` 字段映射的文件（脚本自动生成） |

## 8. 最小示例

```json
{
  "case_id": "C01",
  "result": {
    "case_id": "C01",
    "candidate_count": 8,
    "judged_count": 8,
    "verdict_summary": {"应修改": 2, "应保留": 6},
    "judgments": [
      {
        "id": "C01-1",
        "verdict": "应修改",
        "observed_features": ["句首强调提示语（值得注意的是）"],
        "context_function": "句首强调包装：仅引出后文已给的观察结果，不承担限定或因果信息",
        "evidence": [
          {"quote": "……原稿原句……", "locator": "¶12 第2句", "rationale": "删除提示语后命题与限定完整"}
        ],
        "handling": "仅删除强调语，保留其后的观察对象、比较关系与限定；不改写原句",
        "protected_content": ["观察对象", "比较关系", "证据限定"]
      }
    ]
  },
  "evidence": [],
  "status": "成功",
  "uncertainties": []
}
```

完整样例见 `examples/example_output/result.json`（合成示例，非正式案例）。
