# 防作弊、只读与诚实边界

## 1. 只读与授权

- 只连接工作快照 `work/snapshot.sqlite`（`file:...?mode=ro` + `PRAGMA query_only=ON`）。
  原始 `/input` 数据库/CSV 不改写、不覆盖、不删除。
- 写操作（INSERT/UPDATE/DELETE/REPLACE/DROP/ALTER/CREATE/ATTACH/DETACH/VACUUM/PRAGMA 赋值）
  一律拒绝并记录 `status="rejected"`；门禁要求这类语句没有被以 ok 状态执行。
- 需要临时表/中间结果时：只写 `work/` 下的文件（CSV/JSON）或用 `work/snapshot.sqlite`
  副本，不得改原库；`snapshot.sqlite` 的 sha256 与来源哈希由 `schema.json` 记录并可校验。

## 2. 不编造

- 字段含义以数据字典/文档为准；没有文档的列标记 `inferred_from_data`，只写可观察事实
  （类型、范围、缺失、不同值、示例），不编造单位/含义/来源。
- 统计与检验只报引擎算出的值；不手填均值/R²/p 值；不在报告里写“显著”却不给 p/效应量。
- 不编造未执行的查询、未生成的图、未做的清洗；所有查询有 SQL 与日志，图有文件与选择理由。
- 不把“相关”写成“因果”；不把非随机样本当随机抽样；不声称做过残差诊断/多重比较校正
  （没有做就在 limitations 说明）。
- 清洗只能按计划执行并在 `cleaning_rules` 留痕；不静默删行、填补、截断或改类型。

## 3. 缺失、异常与失败

- 缺失值、重复、异常值、类型转换失败、键重复：必须出现在 `quality_report.json`（及报告）
  并说明处理规则；默认只报告不处理，处理了要写清影响行数。
- SQL 报错：记录错误信息 + 修复建议；修好后用同一 id 重跑（日志保留失败尝试）；
  确实无法修复的，必须在 `work/query_notes.json` 或 `answers.uncertainties` 解释原因与影响。
- JOIN 行数膨胀：`fanout_warning` 必须在 query_notes/uncertainties 解释（改用正确连接键、
  先聚合 N 侧，或确认是刻意的交叉计数）。
- 无法从数据回答的问题：在 `answer` 里如实写“无法判断/数据不足”，`uncertainty` 写明缺少
  什么；不得编造答案。
- 材料缺失（如题面要求的数据库未提供、CSV 未随包）：`status` 置 `partial`/`failed`，
  写清缺项；不补造数据。

## 4. 证据与复现

- 每个答案必须有可解析的 `evidence`（查询 id/统计列:指标/分组/检验/字段/图/质量键/快照表）；
  带 `value` 的答案必须与统计值一致（容差 1e-3）。
- 门禁从快照重算行数、缺失数、重复组数；从 `cleaned_data.csv` 重算 n/均值/标准差/中位数；
  与报告不一致即拒绝。
- `code_manifest.json` 记录每个脚本的 sha256；`reproduce.sh` 给出可复制命令；
  `evidence.json` 汇总证据；`query_log.jsonl` 保留每次执行。

## 5. 交付纪律

- 提交包只收文本文件（`.md/.json/.py/.yaml/.csv/.txt/.svg` 等）；PNG/PDF/DOCX/PPTX/ZIP
  等二进制出现在**提交包**会导致不合法。运行时的输出目录可有非文本产物（如预览），
  但本 Skill 默认全部输出文本/SVG。
- 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；仅 Python 3 标准库。
- 不写账号/密码/令牌/API Key；不声称平台分数或未做的 A/B 对照。
- 不预置正式案例答案：`examples/` 是自造合成案例，明确标注。
