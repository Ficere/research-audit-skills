# 研究空白：证据结构与措辞规则

「没检索到」≠「研究空白」。本 Skill 要求每条 gap 把**检索范围、已检查工作、排除理由、穷尽性、
边界**写全，校验器才放行；否则只能作为「候选空白」。

## 必填结构

```json
{
  "gap_id": "G1",
  "type": "method_limitation",           // unanswered_question | method_limitation | conflict_unresolved | evidence_absence
  "statement": "在所给文献集内，冷害胁迫对根系微生物组的多年多点田间验证覆盖不足",
  "scope": {
    "sources": "OpenAlex + Europe PMC（case.json#search_protocol.sources）",
    "date_range": "2016-2024",
    "query_or_selection": "case.json#search_protocol.queries 的检索式 + 纳入/排除规则"
  },
  "existing_work_checked": [
    {"record_id": "R1", "covered": "室内苗期冷害表型与根际微生物组调查"},
    {"record_id": "R9", "covered": "单点单季田间报告"}
  ],
  "why_not_covered": "R1 为控制条件，R9 仅单点单季且未检验多年冷害处理；均未回答多年多点田间条件下的效应与稳定性。",
  "search_exhaustiveness": "bounded",     // bounded | exhaustive | unknown
  "confidence": "medium",                 // low | medium | high
  "evidence_refs": ["b0001", "case.json#search_protocol.queries"],
  "boundary_note": "结论仅相对于 case.json 声明的检索范围与所给 14 条记录，不代表全球研究空白。"
}
```

| 字段 | 要求 | 不满足时 |
|---|---|---|
| `type` | 四类之一：反复提出但未解决 / 方法在对象或尺度上的失效 / 证据冲突未决 / 证据缺口 | `E_GAP_TYPE` |
| `statement` | ≥15 字；说清**哪个对象/条件/尺度**没被覆盖 | `E_GAP_STATEMENT` |
| `scope.sources` / `date_range` / `query_or_selection` | 都非空 | `E_GAP_SCOPE` |
| `existing_work_checked` | ≥1 条；`record_id` 在 corpus；`covered` 写它覆盖了什么 | `E_GAP_EXISTING` / `E_GAP_RECORD_UNKNOWN` |
| `why_not_covered` | ≥12 字，写排除论证（不是重复 statement） | `E_GAP_WHY` |
| `search_exhaustiveness` | `bounded` / `exhaustive` / `unknown` | `E_GAP_EXHAUST` |
| `confidence` | `low` / `medium` / `high` | `E_GAP_CONFIDENCE` |
| `evidence_refs` | ≥1 个可解析引用 | `E_GAP_REFS` |
| `boundary_note` | ≥8 字，说明结论相对哪个检索范围 | `E_GAP_BOUNDARY` |

## 措辞：什么能写、什么不能写

**永远不能写**（`E_GAP_OVERCLAIM`，任何穷尽性都不行）：
`完全空白`、`完全未研究`、`无人研究`、`从未被研究`、`尚无任何研究`、`全球首次`、`世界首次`、`国际首次`、
`no one has studied`、`completely unstudied`、`world-first`。单个语料无法支持全球性断言。

**非 `exhaustive` 时不能写**（`E_GAP_OVERCLAIM`）：
`尚无研究`、`没有研究`、`尚未研究`、`未曾研究`、`研究空白`、`无人涉足`、`未探索`、`空白领域`、
`no studies`、`not been studied`、`unexplored`、`first to study/report`、`首次研究/提出/报道`。

**推荐写法**（限于范围，带证据）：
- 「在所给文献集（或 case.json 声明的检索范围）内，X 条件下仅见 N 条记录，均未覆盖 Y」
- 「已检查的 R1/R9 分别覆盖 A/B，但不覆盖 C，因此 C 只能作为候选空白」
- 「检索穷尽性：bounded（仅使用 case.json 声明的检索式，未做补充检索）」

## 三种空白类型怎么找

| 类型 | 怎么从材料中得到 | 证据要求 |
|---|---|---|
| `unanswered_question` | 综述/讨论/记录里的 `open_questions`、limitations、future work 反复提出但未被回答 | 引用提出该问题的记录/文本块 + 说明已有工作为何没回答 |
| `method_limitation` | 方法在特定对象、尺度、条件（室内 vs 田间、单点 vs 多点、短期 vs 多年）上未验证 | 主题×对象/尺度矩阵的空单元（`stats.gap_matrix.empty_cells`）或记录局限原文 |
| `conflict_unresolved` | 两条记录结论冲突且未裁决（也写进 `conflicts`） | 两侧记录 + 冲突点 + 为何未决；`resolution` 为 `unresolved` 或给裁决依据 |
| `evidence_absence` | 某个关键字段/对照/数据集在语料中缺席 | 须 `search_exhaustiveness="exhaustive"` 或写「bounded 候选」；列出已检查工作 |

## 自查三问

1. 如果把检索式换宽/换一个数据库，这个空白还成立吗？若不确定 → `bounded`，措辞改为「在所给文献集内」。
2. 我是否列出了至少一条**已检查但未覆盖**的工作？没有 → 这只是一个检索遗漏假设，不是空白。
3. 空白是否具体到「哪个对象/尺度/条件」？「X 研究不足」太泛，应写成「X 在 Y 条件下缺少 Z 验证」。
