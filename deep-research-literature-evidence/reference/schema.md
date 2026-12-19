# `analysis.json` 字段与校验规则（D01–D15）

`analysis.json` 是 Agent 在读完所有来源后写在工作目录的唯一事实源；所有输出（报告、矩阵、
claims、conflicts、gaps、proposal、result）由 `assemble_outputs.py` 从它生成。引文必须逐字
来自 `/input` 来源（见 `evidence_policy.md`）。

```jsonc
{
  "research_question": "与 case.json 一致的研究问题原文",
  "subquestions": [{
    "id": "Q1", "text": "可独立检索的子问题", "depends_on": [],
    "type": "effect|mechanism|method|comparison|scope|time|feasibility|prevalence|other"
  }],
  "search_plan": {
    "protocol": {"pre_registered": true, "screening_stage": "title_abstract_fulltext",
                 "date": "YYYY-MM-DD", "registration_note": "何时/如何预注册"},
    "queries": [{
      "id": "SQ1", "subquestion_id": "Q1", "query": "检索式/关键词",
      "scope": "来源范围/数据库", "order": 1, "depends_on": [],
      "stop_condition": "停止条件（检索完备/无新增/时间预算）"
    }]
  },
  "screening": {
    "criteria": {"inclusion": ["IC1: …"], "exclusion": ["EC1: …"]},  // 可省略，默认取 case.json
    "decisions": [{
      "record_id": "R1", "decision": "include|exclude", "criterion": "IC1|EC1",
      "reason": "具体理由（记录特征）", "stage": "title_abstract|full_text"
    }]
  },
  "evidence": [{
    "evidence_id": "E1", "claim_id": "C1", "subquestion_id": "Q1",
    "record_id": "R1", "source_id": "S1",
    "quote": "逐字原文（可在 locator 指向的块中直接找到）",
    "locator": {"type": "block", "value": "b0003"},   // 或 {"type": "page", "value": 2}
    "paraphrase": "用自己的话概括（不改变事实）",
    "direction": "supports|contradicts|context",       // 相对所关联 claim
    "evidence_type": "empirical|review|theoretical|protocol|other",
    "strength": "high|medium|low",
    "applies_to": "适用范围/人群/剂量/时长",
    "limits": "该证据的局限"
  }],
  "claims": [{
    "claim_id": "C1", "subquestion_id": "Q1", "text": "结论句",
    "status": "supported|partially_supported|contested|unsupported",
    "claim_type": "fact|inference|uncertain",
    "evidence_ids": ["E1", "E2"], "conflict_ids": [], "key_numbers": ["18", "30"]
  }],
  "synthesis": [{
    "subquestion_id": "Q1", "status": "answered|partially_answered|no_evidence",
    "text": "综合判断（含范围/边界）", "claim_ids": ["C1"], "gap_ids": []
  }],
  "conflicts": [{
    "conflict_id": "X1", "subquestion_id": "Q1",
    "claim_ids": ["C1", "C3"], "evidence_ids": ["E1", "E2", "E4"],
    "positions": [{"side": "supports", "claim_id": "C1", "summary": "…"},
                  {"side": "contradicts", "claim_id": "C3", "summary": "…"}],
    "resolution": "reconciled_by_scope|supports_majority|contradicts_majority|unresolved_bounded",
    "resolution_text": "为何这样处理（≥20 字，必须讲道理）",
    "bounds": "unresolved_bounded 必填：边界/适用条件"
  }],
  "gaps": [{
    "gap_id": "G1", "subquestion_id": "Q2", "type": "evidence_gap|search_gap",
    "statement": "缺口陈述",
    "basis": "依据（引用具体编号与理由，≥15 字）",
    "linked_evidence_ids": ["E3"], "linked_query_ids": ["SQ2"], "linked_record_ids": ["R3"]
  }],
  "proposal": {
    "title": "…", "audience": "…", "actions": ["具体行动"],
    "evidence_claim_ids": ["C1", "C2"],
    "constraints": [{"constraint": "case.json 的约束原文或明确对应", "respected": true,
                     "how": "如何满足（≥10 字）"}],
    "bounded": true,
    "not_claimed": ["不声称的内容"],
    "uncertainty": "主要不确定性"
  },
  "limitations": ["整体局限"],
  "sources_not_used": [{"source_id": "S1", "reason": "…"}]
}
```

## 校验规则

| 代码 | 规则 |
|---|---|
| D01 | `analysis.json` 存在且含 9 个顶层键：subquestions/search_plan/screening/evidence/claims/synthesis/conflicts/gaps/proposal |
| D02 | 子问题非空、id 唯一、text≥8 字、type 合法、depends_on 指向存在 id 且无环 |
| D03 | `protocol.pre_registered=true`；有 `screening_stage`；纳入/排除标准非空（analysis 或 case）；查询非空、id 唯一、每个子问题≥1 查询、每条有 query/scope(或 sources/database)/stop_condition、依赖存在且无环 |
| D04 | 每条记录恰好一条筛选判定；decision∈include/exclude；criterion 与理由非空；criterion 对应纳入/排除标准；至少 1 条 include |
| D05 | evidence 的 source 存在；locator 为 page/block 且可解析；quote 在该 locator 的块文本中逐字命中（先空白归一化，再宽松归一化） |
| D06 | evidence 的 claim_id/subquestion_id/record_id 存在；record 必须是 include；evidence.source_id 与 record 的来源一致；direction/strength 合法；paraphrase 非空 |
| D07 | claim id 唯一、subquestion 存在、text 非空、status/claim_type 合法；evidence_ids 非空且存在并回指该 claim；supported/partially 至少有 1 条 supports；contested 有双方证据或 conflict_ids；key_numbers 均出现在关联引文中；conflict_ids 存在 |
| D08 | conflict id 唯一；subquestion/claim_ids/evidence_ids 存在；≥2 条不同证据、≥2 个不同 claim；positions 含 supports 与 contradicts 且指向 claim、summary 非空；resolution 合法；resolution_text≥20 字；unresolved_bounded 需 bounds≥10 字 |
| D09 | synthesis 恰好覆盖每个子问题一次；status 合法；text 非空；answered/partially 需 claim_ids；no_evidence 需 gap_ids |
| D10 | gap id 唯一；subquestion 存在；type∈evidence_gap/search_gap；statement≥15 字；basis≥15 字；套话无依据判错；evidence_gap 需关联证据/记录，search_gap 需关联查询/记录（或 basis 引编号） |
| D11 | proposal.actions 非空且具体；evidence_claim_ids 非空且存在；bounded=true；uncertainty/not_claimed 非空；`case.json.constraints` 每条都在 proposal.constraints 中被回应且 respected=true 且 how≥10 字 |
| D12 | 每条 include 的记录至少被一条 evidence 使用 |
| D13 | 每个来源：被证据引用、或记录全部排除、或在 `sources_not_used` 说明原因；证据不得引用未知来源 |
| D14 | analysis.research_question 与 case.json 一致（归一化比较）；limitations 为列表 |
| D15 | 记录 `output_contract` 键（信息项） |

## 组装产物

`subquestions.json`、`search_plan.json`、`screening_log.json/.csv`（含 identified/screened/
included/excluded/exclusion_reasons 计数）、`evidence_matrix.json/.csv`（含 `quote_match`、
`locator_text`、按方向/强度汇总）、`claims.json`、`synthesis.json`、`conflicts.json`、
`gaps.json`、`proposal.json`、`source_inventory.json`、`validation_report.json`、
`run_notes.json`、`research_report.md`、`result.json`。
