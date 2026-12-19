# 前瞻性检索/筛选协议与可复跑记录

## 1. 为什么先写协议

本题评测的是「研究问题被拆成哪些可独立检索的子问题、每条结论能否回链到具体文献段落、
路径能否按记录复跑」。检索计划与筛选协议写在读来源之后、写结论之前（前瞻性），
使纳入/排除决定不随结论需要而改变；平台/评审可据此复跑。

## 2. 协议字段（`search_plan.protocol` + `screening.criteria`）

- `pre_registered: true`（必须）；`registration_note` 写清楚何时/依据什么定下协议
  （例如「在阅读 5 条记录摘要前，根据 case.json 的纳排标准确定」）。
- `screening_stage`: 如 `title_abstract_fulltext`（两阶段）。
- `date`: 协议日期（YYYY-MM-DD）。
- `criteria.inclusion/exclusion`: 从 `case.json` 抄入或细化；每条给编号（IC1/EC1…），
  筛选决策的 `criterion` 引用编号或原文（校验做包含/前缀匹配）。

## 3. 查询计划（`search_plan.queries`）

每条查询：`id`、`subquestion_id`、`query`（检索式/关键词/同义词）、`scope`（来源范围/数据库/
文件集）、`order`（1..n）、`depends_on`（前置查询）、`stop_condition`（停止条件）。

- 每个子问题至少一条查询；查询依赖无环。
- 先主干后分支：先查确定核心效应的证据，再查时间/范围/反例；避免多个子问题重复查同一批。
- 停止条件要具体：如「所有记录均完成筛选且每个子问题有证据或显式 gap」「检索无新增相关
  来源」「时间预算内已覆盖 X 个来源」。
- 由于本题来源是 `/input` 提供的固定材料，`scope` 写实际覆盖的来源范围（如 `S1-S4`，
  education/psychology literature），并允许在 `search_gap` 中说明未覆盖范围。

## 4. 筛选台账（`screening.decisions`）

每条记录一条：`record_id/decision/criterion/reason/stage`。

- `reason` 要具体到记录特征（样本、设计、结果测点、是否重复数据集…），不能只写「符合标准」。
- 排除项必须对应排除标准编号；纳入项对应纳入标准编号。
- 汇总（自动生成于 `screening_log.json`）：`identified → screened → included / excluded` 与
  `exclusion_reasons` 计数，可用于 PRISMA 式流程图/报告。
- 记录清单来自 `read_case.py`（`case.json.records` 或 records 文件；缺失时回退为每来源一条
  记录）。所有记录（含无法获取全文的）都必须有判定，不能静默丢弃。

## 5. 复跑

```bash
python3 scripts/probe_env.py --work /app/work
python3 scripts/read_case.py --input /input --work /app/work
python3 scripts/extract_sources.py --input /input --work /app/work
python3 scripts/grep_sources.py --work /app/work --query "..."
# 写 analysis.json（含协议、筛选、引文、结论）
python3 scripts/validate_evidence.py --work /app/work
python3 scripts/assemble_outputs.py --input /input --work /app/work --output /app/output
```

他人拿到同样的 `/input` 与 `analysis.json` 可重跑 `validate_evidence`/`assemble_outputs`
得到同样的矩阵、报告与结果；`source_inventory.json` 记录每个来源的 sha256 与文本块数。
