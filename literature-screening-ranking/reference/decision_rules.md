# 判定细则（decision_rules）

## 1. 先拆研究问题，再逐条对照

从研究问题/输入标准里提取可判定的要素并写进 `reason`/`criteria_hits`：

1. **对象/人群（P）**：疾病、物种、年龄、是否人类、临床/实验材料。
2. **干预/暴露（I）**：具体处理、剂量、持续时间、对照类型。
3. **结局（O）**：测量指标（如临床缓解、缓解率、生存等）与报告方向。
4. **设计/方法（S）**：RCT、队列、荟萃分析、综述、动物实验、方法学论文等。
5. **范围约束（T/L）**：时间窗、语言、文献类型、是否同行评议。

输入给了纳排条款编号时，`criteria_hits` 用条款 ID；没有就写要素描述。**标准优先于个人偏好**；
题面/任务书与 case.json 冲突时，以 task.md 的明确要求为准并在报告写明。

## 2. include / maybe / exclude 的边界

| 情形 | 判定 | 建议 codes |
|---|---|---|
| 对象、设计、结局都与问题匹配，摘要报告了结果 | include（core） | direct_evidence / key_paper |
| 对象匹配但设计是相邻类型（如单臂 vs RCT），只能间接支持 | include（method/background，视角色）或 maybe | borderline_method |
| 提供评价工具、报告规范、测量方法，不直接回答疗效 | include（method） | method_reference |
| 仅背景/流行病学/机制综述 | include（background）或 exclude（若问题只要原始证据） | background / not_primary_study |
| 标题有词但对象/人群不对（动物、其他疾病、其他年龄） | exclude | wrong_population / wrong_object |
| 摘要清晰但结局不匹配（无问题所需终点） | exclude | wrong_outcome |
| 文献类型不匹配（评论/社论/纯综述且问题要原始研究） | exclude | not_primary_study / not_peer_reviewed |
| 超出时间/语言/类型范围（且标准规定硬性排除） | exclude | out_of_time_range / wrong_language |
| 缺摘要/元数据不足，无法确认设计或对象 | maybe | abstract_missing / metadata_incomplete |
| 范围表述模糊、对象边界或方法边界不清 | maybe | ambiguous_scope / borderline_population |
| 同一论文的预印本与正式版/重复导出 | 两条都判断（内容同）→ 同组只占一 rank | duplicate_version |
| 输入 reviewer 标注互相冲突 | maybe + needs_human_review | conflicting_annotations |
| 输入明确标为 synthetic fixture | 照常判断并保留 flags；冲突按上一行处理 | synthetic_fixture |

**不要**因为“看起来像综述/方法论文”就习惯性排除：如果研究问题需要方法参考或背景，这类可以是
include 的 method/background 层；如果只要直接证据，则 exclude + `not_primary_study`。

## 3. 版本与重复合并

- 强标识：DOI（规范化）、arXiv（去版本号）、PMID、PMCID、OpenAlex/S2 等。强标识相同 → 同组。
- 标题规则：规范化标题相同（去大小写/标点）且第一作者姓氏相容或年份相差 ≤1 → 同组。
- 标题相同但第一作者不同且无共享强标识 → **不合并**，进 `ambiguities`（人工确认是否同名不同文）。
- Agent hint（`version_of` / `duplicate_of`）：标题 4-gram Jaccard ≥ 0.55 或共享标识才接受，否则拒绝
  并进 ambiguities。
- canonical 顺序：正式发表版（journal-article/article/review/conference）> 预印本（preprint/
  posted-content/working-paper）> 元数据更完整 > 原始 source_rank 更靠前 > record_id 字典序。
- group 决策：取组内成员中**最好**的决策（include < maybe < exclude），分数取该决策成员的最高分；
  group 只占一个排位。因此重复导出不会让同一研究占两个位置、也不会稀释排名。
- 合并报告写出每个成员的 role（primary / duplicate_export / preprint_version / alternate_version）
  与 basis，供复核。

## 4. 冲突（supplied opinions）

- 触发：输入记录/容器里带 `opinions`/`annotations`/`judgments`/`labels` 等多名 reviewer 的标签，
  经规范化（include/keep/retain/纳入→include；exclude/reject/不相关→exclude；maybe/uncertain→maybe）
  后出现 ≥2 种不同值；或输入标了 fixture 冲突。
- 默认：`decision="maybe"`、`tier="none"`、`needs_human_review=true`、`reason_codes` 加
  `conflicting_annotations`；写入 `conflicts.json` 的 human_review 队列；报告并列展示双方意见。
- 覆盖：只有 `override_reason` 非空（且理由有引文/证据支持）才允许 include/exclude。脚本会把
  override_reason 写进 conflicts 项，供人复核。
- fixture 的冲突只是输入测试，不是标准答案；不得把其中一个 reviewer 的标签直接当金标准。

## 5. 信息不足与“待定区”控制

- 真正信息不足才 maybe：缺摘要且标题不能明确判越界；元数据缺到无法确认对象/设计；或存在未解决
  冲突。缺年份但对象/设计/结局清楚且时间不是硬约束 → 可 include 并在 `missing_metadata` 记 year。
- 不要用 maybe 逃避判断：若摘要清楚显示对象错误 → exclude + 对应 code。目标是“待定区最小但不是零：
  只留给真正需要人看的记录”。

## 6. 排序、k 与平局

- 分数公式与分项见 `scoring.md`；脚本 deterministic 计算，不手填。
- 排序键（完整链）：`decision(include<maybe<exclude)` → `score` 降序 → `tier(core<method<background<
  none)` → `confidence` 降序 → `year` 降序 → `source_rank` 升序（缺失排最后）→ `record_id` 升序。
- k：输入有 `k/top_k/topk/cutoff/show_first/max_results` 就用（脚本读入 `input_model.k`；也可用
  `--k` 覆盖）；否则 `min(10, n_include)`。`top_k` 只列 include group。
- 并列：分数相同由链上后续键决定；报告必须打印完整链，别人可复算。

## 7. 遗漏与范围声明（必须写）

- `scope_note`：有限快照；只筛输入候选；未连接实时数据库；不声称全局召回；未编造人工筛选。
- `not_retrieved`：列出的文献之外未检索，不能把“未列出”当作不存在。
- `omissions.json` 列：缺元数据、无摘要、maybe 清单、排除理由计数、未合并的可疑版本、标题关键词
  陷阱（标题词面高但排除）、非词面命中但纳入（反关键词偏差证据）、fixture。
- 若输入里有查询输入（`queries.json`），报告里原样引用，不补写未提供的检索式/数据库命中数。
