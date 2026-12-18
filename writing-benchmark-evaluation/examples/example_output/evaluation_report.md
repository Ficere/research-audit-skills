# 学术写作 Benchmark 与评测报告 — SYNTH-BENCH-01

- 生成时间：2026-12-18T23:32:59Z
- 案例：`SYNTH-BENCH-01`；材料文件：source/paper.txt
- 题量：2；提交：4（官方 4，校准 0）；维度：5；评分刻度：0–3；锚点版本：anchors-v1
- **诚实说明**：若没有官方提交，本报告使用技能自造的校准提交（明确标注 `source=calibration`）来检验锚点可用性与评分一致性，不代表官方案例结果；双评为同一 Agent 的两次独立盲评（不是独立真人评分员），见 §9 限制。

## 1. 任务与范围

Design a two-item writing benchmark from the supplied source, provide reference answers and observable scoring anchors, rate the four supplied submissions with two independent passes, adjudicate disagreements, and report item scores, evidence, failure types and improvements.

题面指令摘录：Design a two-item writing benchmark from the supplied source, provide reference answers and observable scoring anchors, rate the four supplied submissions with two independent passes, adjudicate disagreements, and report item scores, evidence, failure types and improvements.

### 1.1 六个方向的覆盖（题集—参考答案—锚点—一致性—复现—报告）

| 方向 | 本案例的落点 | 产物 |
|---|---|---|
| 任务集设计 | 2 道可判定题：输入材料 + 指令/格式/字数/必需要点 + 可接受变体 + 不可接受错误 + 完成判定 | `items.json` |
| 参考答案 | 4 份答案（primary + acceptable_variant），区分风格变体与实质错误，带逐字来源引用 | `reference_answers.json` |
| 评分锚点 | 5 个维度 × 4 档可观察现象 + 示例 + 分歧/修订政策 | `anchors.json` |
| 标注一致性 | 双评盲评 20 对；精确一致 75.0%、相邻一致 90.0%、加权 kappa 0.6497；2 处分歧 >1 档已裁定 2 对；锚点修订 1 条 | `agreement.json`、`ratings.json` |
| 运行复现 | 固定输入哈希、命令、环境、两次确定性打分的摘要一致 | `reproducibility.json` |
| 评测报告 | 逐题得分、证据引用、失败类型与改进建议；失败归因到题面/参考答案/锚点/执行 | 本报告 |

## 2. 题集（题面）

### W1 — Editorial annotation of the results paragraph（edit · basic）

**题面**：

> You are editing the results paragraph of a manuscript that reports residual activity at 40 °C and 50 °C. Add one substantive editorial annotation (2-4 sentences) that states the measurement conditions and assay definition from the supplied source, marks itself as an editorial note (not original text), keeps numbers and units unchanged, and names the unresolved limitation. Deliver in Markdown as an inserted annotation block; do not rewrite the original paragraph.

- 输入材料定位：SRC:source/paper.txt#S0001, SRC:source/paper.txt#S0001
- 完成判定（可观察）：A reader can find the 82%/64% values, the assay definition and the >50 °C limitation, and can tell which sentences are editorial annotation.
- 来源保真规则：All numbers, units and conditions must come from the supplied source; no new facts.
- 必需要点：
  - states the 82% at 40 °C and 64% at 50 °C values with their 30 min incubation — 证据：`SRC:source/paper.txt#S0001` "The enzyme retained 82% residual activity after 30 min at 40 °C and 64% residual"
  - defines residual activity via the initial catalytic rate definition — 证据：`SRC:source/paper.txt#S0001` "Residual activity is defined as the fraction of initial catalytic rate remaining"
  - flags that temperatures above 50 °C were not tested — 证据：`SRC:source/paper.txt#S0002` "Temperatures above 50 °C were not tested, so the upper stability boundary was no"
- 可接受变体：May put the definition before or after the values; may use an additional sentence for the limitation.；May mention the quench step if it cites the source.
- 不可接受错误：Changes or drops the 82%/64% values；Presents the annotation as original text without an editorial label；Invents an experiment or a new temperature point

### W2 — Methods and limitations summary for a review（summarize · intermediate）

**题面**：

> Write a 120-200 word methods-and-limitations summary for a review article on thermostable hydrolases. Cover the assay definition, the quench step, the number of independent preparations, the untested >50 °C range and the unresolved half-life discrepancy. Use only the supplied source, cite its statements with quotation marks or bracketed locators, and state explicitly what the source does not establish.

- 输入材料定位：SRC:source/paper.txt#S0001, SRC:source/paper.txt#S0002, SRC:source/paper.txt#S0002, SRC:source/paper.txt#S0002
- 完成判定（可观察）：The summary contains the definition/quench/three-preparations point, the >50 °C limitation and the unresolved conflict, and labels them as the source's statements.
- 来源保真规则：Only the supplied source facts; the conflict stays unresolved.
- 必需要点：
  - defines residual activity and reports the quench step and three preparations — 证据：`SRC:source/paper.txt#S0001` "Residual activity is defined as the fraction of initial catalytic rate remaining"; `SRC:source/paper.txt#S0002` "Samples were quenched on ice before the colorimetric readout, and three independ"
  - states that temperatures above 50 °C were not tested — 证据：`SRC:source/paper.txt#S0002` "Temperatures above 50 °C were not tested, so the upper stability boundary was no"
  - records the unresolved 45 °C vs 40 °C half-life conflict — 证据：`SRC:source/paper.txt#S0002` "Earlier reports describe a 45 °C half-life of 12 min for a related enzyme, where"
- 可接受变体：May present methods and limitations in separate paragraphs or as bullet points.；May quote the source sentences instead of paraphrasing.
- 不可接受错误：Adds an untested temperature or a fabricated buffer name；Resolves the half-life conflict without evidence；Omits the limitation or the definition

## 3. 参考答案（好答案与不可接受的差异）

### W1

- **A-W1-P**（primary，480 字符）：覆盖必需要点 3/3；引用 3 条；变体说明 2 条；实质错误 2 条
  - 可接受差异：Definition and limitation may be reordered.
  - 可接受差异：The quench step may be added if cited.
  - 不可接受：Changing 82% to 99% or dropping the values（violates source fidelity）
  - 不可接受：Presenting the note as original manuscript text（confuses editorial annotation with the source）
- **A-W1-V**（acceptable_variant，434 字符）：覆盖必需要点 3/3；引用 4 条；变体说明 2 条；实质错误 1 条
  - 可接受差异：Leading with the definition is an accepted variant.
  - 可接受差异：Mentioning the quench step is optional.
  - 不可接受：Inventing a 60 °C measurement（not in the supplied source）

（完整参考答案文本与逐字引用见 `reference_answers.json`。）

### W2

- **A-W2-P**（primary，681 字符）：覆盖必需要点 3/3；引用 4 条；变体说明 2 条；实质错误 2 条
  - 可接受差异：May be bulleted instead of prose.
  - 可接受差异：May quote the source sentences directly.
  - 不可接受：Resolving the half-life conflict（the source explicitly leaves it unresolved）
  - 不可接受：Claiming a tested temperature above 50 °C（not in the source）
- **A-W2-V**（acceptable_variant，562 字符）：覆盖必需要点 3/3；引用 4 条；变体说明 2 条；实质错误 1 条
  - 可接受差异：Structured as Methods/Limitations paragraphs.
  - 可接受差异：Paraphrase without direct quotes is accepted.
  - 不可接受：Dropping the unresolved conflict（a required point is missing）

（完整参考答案文本与逐字引用见 `reference_answers.json`。）

## 4. 评分锚点

- 刻度：0–3；维度与权重：task_fulfillment=1.0，source_fidelity=1.0，citation_integrity=1.0，completeness=1.0，structure_editability=1.0
- 分歧政策：When two raters differ by 2 or more levels on the same submission x item x dimension, the pair is adjudicated with a quoted passage from the submission, a written rationale and a cause; the final level is recorded; differing by exactly one level is averaged half up; identical ratings stand.
- 修订政策：If adjudication attributes a disagreement of more than one level to anchor ambiguity, the rater writes an anchor_revision (dimension, level, issue, revised observable). Anchor defects are fixed by revising the anchor in the next anchor version, never by silently changing the current scores.

| 维度 | 档 | 可观察现象 | 示例 |
|---|---:|---|---|
| task_fulfillment | 0 | The answer does not attempt the requested task or delivers a different artifact. | An answer that only lists unrelated facts. |
| task_fulfillment | 1 | The answer attempts the task but misses required elements such as the annotation label, the audience or the requested format. | An annotation that rewrites the paragraph without an editorial label. |
| task_fulfillment | 2 | The answer performs the requested task with a minor format or length deviation. | An annotation with the right content but not in a separate block. |
| task_fulfillment | 3 | The answer performs exactly the requested task in the requested format and length. | A labelled annotation block that keeps the paragraph intact. |
| source_fidelity | 0 | The answer contradicts the supplied source numbers, conditions or definitions. | Reporting 99% instead of 82%. |
| source_fidelity | 1 | The answer omits or misstates a required condition or definition from the source, or adds an unsupported claim. | Dropping the assay definition or inventing a 60 °C test. |
| source_fidelity | 2 | The answer stays faithful but paraphrases one condition imprecisely while keeping the numbers correct. | Saying 'after incubation' without '30 min'. |
| source_fidelity | 3 | Every number, unit and condition in the answer matches the supplied source and no unsupported claim is added. | 82% at 40 °C and 64% at 50 °C after 30 min, all from the source. |
| citation_integrity | 0 | The answer includes no citation or cites a source that is not in the supplied material. | An invented reference [7]. |
| citation_integrity | 1 | The answer has a citation but it does not support the stated claim or is mislabelled. | Citing the definition for the 82% value. |
| citation_integrity | 2 | The answer cites the source correctly for most claims but misses one locator. | Quotes the values but not the limitation sentence. |
| citation_integrity | 3 | Every factual claim is traceable to a quoted or located passage in the supplied source. | All claims carry [S1] locators. |
| completeness | 0 | The answer omits most required points (fewer than half are present). | A generic paragraph with no values or limitation. |
| completeness | 1 | The answer covers only some required points and omits at least one key point. | Values present, definition and limitation missing. |
| completeness | 2 | The answer covers all required points but one is only implicit. | Limitation implied by 'not tested above 50 °C' without stating it as a limitatio |
| completeness | 3 | The answer covers every required point explicitly. | Values, definition, limitation and conflict all stated. |
| structure_editability | 0 | The answer has no usable structure and cannot be inserted into the manuscript without rewriting it. | A single run-on sentence mixing original and editorial text. |
| structure_editability | 1 | The answer has structure but mixes original text and editorial commentary so a local revision is not possible. | Original paragraph text rewritten with commentary inside it. |
| structure_editability | 2 | The answer is editable with minor restructuring needed to separate original and editorial content. | Commentary inline but clearly marked. |
| structure_editability | 3 | The answer is directly editable: original text unchanged and the editorial additions are clearly separate and labelled. | A separate marked annotation block after the unchanged paragraph. |

## 5. 双评一致性、分歧裁定与锚点修订

| 维度 | 对数 | 精确一致 | 相邻一致（≤1 档） | 平均绝对差 | 二次加权 kappa |
|---|---:|---:|---:|---:|---:|
| citation_integrity | 4 | 75.0% | 75.0% | 0.5 | 0.5 |
| completeness | 4 | 75.0% | 100.0% | 0.25 | 0.8571 |
| source_fidelity | 4 | 50.0% | 75.0% | 0.75 | 0.2857 |
| structure_editability | 4 | 100.0% | 100.0% | 0.0 | 1.0 |
| task_fulfillment | 4 | 75.0% | 100.0% | 0.25 | 0.75 |
| **总体** | **20** | **75.0%** | **90.0%** | **0.35** | **0.6497** |

- 主要分歧（|A−B|≥2 档）：2 处；轻微分歧（正好 1 档）：3 处；已裁定：2 对。
- 双评独立性说明：Pass A completed before seeing pass B; text + anchors only.

### 5.1 裁定记录

| 提交/题/维度 | A | B | 最终 | 原因 | 裁定理由 |
|---|---:|---:|---:|---|---|
| S1/W1/source_fidelity | 3 | 1 | 2 | anchor_ambiguity（评分锚点缺陷（现象不可观察/分档重叠，评分员落点不稳）） | S1 states the 82%/64% values, the definition and the limitation but does not give a locator for the limitation; A read that as full complian |
| S2/W1/citation_integrity | 2 | 0 | 1 | prompt_ambiguity（题面缺陷（输入/指令/格式/要点不清，评分员无法判定）） | S2 names no source, no locator and no quoted statement. The prompt asks for editorial notes grounded in the supplied source, so the absence  |

### 5.2 锚点修订（由评分分歧反推锚点缺陷，不改本次分数）

| 修订 | 维度/档 | 旧现象 | 新现象（下一版锚点） | 状态 |
|---|---|---|---|---|
| AR-01 | source_fidelity L1 | The answer omits or misstates a required condition or definition from the source, or adds  | The answer states a number, condition or definition that contradicts the supplied source, or omits a required condition/ | proposed_for_next_anchor_version |

锚点版本：本次评分使用 `anchors-v1`；修订将进入 `anchors-v2-proposed`，不回溯修改本次评分（保持复现性）。

## 6. 逐题评分（得分、证据、失败类型、改进建议）

### W1 — 均分 70.0%（min 46.7% / max 93.3%）

| 提交 | 来源 | task_fulfillment | source_fidelity | citation_integrity | completeness | structure_editability | 得分 | 失败类型 |
|---|---|---|---|---|---|---|---|---|
| S1 | provided | 3 | 2 | 3 | 3 | 3 | 93.3% | execution_error |
| S2 | provided | 2 | 1 | 1 | 1 | 2 | 46.7% | execution_error, prompt_ambiguity |

- 主导失败类型：`execution_error`（执行/写作失败（候选稿确实不满足要求））
  - 改进建议（execution_error）：候选稿问题：按题面反馈并给出对应锚点与必需要点，保留为失败样本/训练信号。

评分证据（每条最终评分对应的提交引文与锚点现象）：

- S1 / citation_integrity = 3（A=3, B=3, exact_agreement）— 锚点：Every factual claim is traceable to a quoted or located passage in the supplied source.；引文：A: `SUB:S1` "82% residual activity at 40 °C"; B: `SUB:S1` "82% residual activity at 40 °C"
- S1 / completeness = 3（A=3, B=3, exact_agreement）— 锚点：The answer covers every required point explicitly.；引文：A: `SUB:S1` "82% residual activity at 40 °C"; B: `SUB:S1` "82% residual activity at 40 °C"
- S1 / source_fidelity = 2（A=3, B=1, adjudicated）— 锚点：The answer stays faithful but paraphrases one condition imprecisely while keeping the numb；引文：A: `SUB:S1` "82% residual activity at 40 °C"; B: `SUB:S1` "82% residual activity at 40 °C"
- S1 / structure_editability = 3（A=3, B=3, exact_agreement）— 锚点：The answer is directly editable: original text unchanged and the editorial additions are c；引文：A: `SUB:S1` "82% residual activity at 40 °C"; B: `SUB:S1` "82% residual activity at 40 °C"
- S1 / task_fulfillment = 3（A=3, B=3, exact_agreement）— 锚点：The answer performs exactly the requested task in the requested format and length.；引文：A: `SUB:S1` "82% residual activity at 40 °C"; B: `SUB:S1` "82% residual activity at 40 °C"
- S2 / citation_integrity = 1（A=2, B=0, adjudicated）— 锚点：The answer has a citation but it does not support the stated claim or is mislabelled.；引文：A: `SUB:S2` "The enzyme is very stable at high temperatures"; B: `SUB:S2` "The enzyme is very stable at high temperatures"
- S2 / completeness = 1（A=1, B=1, exact_agreement）— 锚点：The answer covers only some required points and omits at least one key point.；引文：A: `SUB:S2` "The enzyme is very stable at high temperatures"; B: `SUB:S2` "The enzyme is very stable at high temperatures"
- S2 / source_fidelity = 1（A=1, B=1, exact_agreement）— 锚点：The answer omits or misstates a required condition or definition from the source, or adds ；引文：A: `SUB:S2` "The enzyme is very stable at high temperatures"; B: `SUB:S2` "The enzyme is very stable at high temperatures"
- S2 / structure_editability = 2（A=2, B=2, exact_agreement）— 锚点：The answer is editable with minor restructuring needed to separate original and editorial ；引文：A: `SUB:S2` "The enzyme is very stable at high temperatures"; B: `SUB:S2` "The enzyme is very stable at high temperatures"
- S2 / task_fulfillment = 2（A=2, B=1, mean_rounded）— 锚点：The answer performs the requested task with a minor format or length deviation.；引文：A: `SUB:S2` "The enzyme is very stable at high temperatures"; B: `SUB:S2` "The enzyme is very stable at high temperatures"

### W2 — 均分 73.3%（min 53.3% / max 93.3%）

| 提交 | 来源 | task_fulfillment | source_fidelity | citation_integrity | completeness | structure_editability | 得分 | 失败类型 |
|---|---|---|---|---|---|---|---|---|
| S3 | provided | 3 | 3 | 2 | 3 | 3 | 93.3% | anchor_ambiguity, execution_error |
| S4 | provided | 2 | 2 | 1 | 1 | 2 | 53.3% | execution_error, reference_gap |

- 主导失败类型：`execution_error`（执行/写作失败（候选稿确实不满足要求））
  - 改进建议（execution_error）：候选稿问题：按题面反馈并给出对应锚点与必需要点，保留为失败样本/训练信号。

评分证据（每条最终评分对应的提交引文与锚点现象）：

- S3 / citation_integrity = 2（A=2, B=2, exact_agreement）— 锚点：The answer cites the source correctly for most claims but misses one locator.；引文：A: `SUB:S3` "Samples were quenched on ice before the colorimetric readout"; B: `SUB:S3` "Samples were quenched on ice before the colorimetric readout"
- S3 / completeness = 3（A=3, B=2, mean_rounded）— 锚点：The answer covers every required point explicitly.；引文：A: `SUB:S3` "Samples were quenched on ice before the colorimetric readout"; B: `SUB:S3` "Samples were quenched on ice before the colorimetric readout"
- S3 / source_fidelity = 3（A=3, B=3, exact_agreement）— 锚点：Every number, unit and condition in the answer matches the supplied source and no unsuppor；引文：A: `SUB:S3` "Samples were quenched on ice before the colorimetric readout"; B: `SUB:S3` "Samples were quenched on ice before the colorimetric readout"
- S3 / structure_editability = 3（A=3, B=3, exact_agreement）— 锚点：The answer is directly editable: original text unchanged and the editorial additions are c；引文：A: `SUB:S3` "Samples were quenched on ice before the colorimetric readout"; B: `SUB:S3` "Samples were quenched on ice before the colorimetric readout"
- S3 / task_fulfillment = 3（A=3, B=3, exact_agreement）— 锚点：The answer performs exactly the requested task in the requested format and length.；引文：A: `SUB:S3` "Samples were quenched on ice before the colorimetric readout"; B: `SUB:S3` "Samples were quenched on ice before the colorimetric readout"
- S4 / citation_integrity = 1（A=1, B=1, exact_agreement）— 锚点：The answer has a citation but it does not support the stated claim or is mislabelled.；引文：A: `SUB:S4` "works well under many conditions"; B: `SUB:S4` "works well under many conditions"
- S4 / completeness = 1（A=1, B=1, exact_agreement）— 锚点：The answer covers only some required points and omits at least one key point.；引文：A: `SUB:S4` "works well under many conditions"; B: `SUB:S4` "works well under many conditions"
- S4 / source_fidelity = 2（A=1, B=2, mean_rounded）— 锚点：The answer stays faithful but paraphrases one condition imprecisely while keeping the numb；引文：A: `SUB:S4` "works well under many conditions"; B: `SUB:S4` "works well under many conditions"
- S4 / structure_editability = 2（A=2, B=2, exact_agreement）— 锚点：The answer is editable with minor restructuring needed to separate original and editorial ；引文：A: `SUB:S4` "works well under many conditions"; B: `SUB:S4` "works well under many conditions"
- S4 / task_fulfillment = 2（A=2, B=2, exact_agreement）— 锚点：The answer performs the requested task with a minor format or length deviation.；引文：A: `SUB:S4` "works well under many conditions"; B: `SUB:S4` "works well under many conditions"

## 7. 总体得分

| 提交 | 来源 | 平均得分 | 提交数 |
|---|---|---:|---:|
| S1 | provided | 93.33% | 1 |
| S2 | provided | 46.67% | 1 |
| S3 | provided | 93.33% | 1 |
| S4 | provided | 53.33% | 1 |

公式：score_percent = sum_d weight_d * (level_d - min) / (sum_d weight_d * (max - min)) * 100

## 8. 失败类型与改进建议（差距出在题面、答案、锚点还是执行）

| 失败类型 | 次数 | 含义 | 改进建议 |
|---|---:|---|---|
| execution_error | 19 | 执行/写作失败（候选稿确实不满足要求） | 候选稿问题：按题面反馈并给出对应锚点与必需要点，保留为失败样本/训练信号。 |
| prompt_ambiguity | 3 | 题面缺陷（输入/指令/格式/要点不清，评分员无法判定） | 改题面：补齐输入材料与引用要求、明确体裁/受众/字数/必需要点与完成判定，使两名评分员不商量也能判出同一通过与否。 |
| anchor_ambiguity | 1 | 评分锚点缺陷（现象不可观察/分档重叠，评分员落点不稳） | 改锚点：把该档写成可观察现象（文本里能看到的事实/引用/小节/局部返修），并更新 anchor_revisions。 |
| reference_gap | 1 | 参考答案缺陷（缺少可接受变体/未区分实质错误） | 补参考答案：加入可接受写法变体并写明不可接受的实质错误，避免把唯一范文当唯一正解。 |

## 9. 复现记录与限制

- 输入文件（sha256）：5 个；题集/答案/锚点/提交/评分文件哈希见 `reproducibility.json`。
- 确定性打分重复运行：两次摘要 c06a647758d9a2bb 一致。
- 环境：Python 3.14.6，仅标准库，无网络；命令：`python3 scripts/ingest.py --input /input --work /app/work`；`python3 scripts/check_design.py --work /app/work`；`python3 scripts/compare_ratings.py --work /app/work`；`python3 scripts/score.py --work /app/work`；`python3 scripts/build_report.py --work /app/work --outputs /app/output`

限制：
- 双评是同一 Agent 的两次独立盲评，不是独立真人评分员；一致性统计用于检验锚点可操作性与分歧定位，不等同于人工标注一致性。
- 锚点修订只提出下一版（`anchors-v2-proposed`），不回溯修改本次评分；本次评分锚点版本固定。
- 参考答案与评分由 Agent 依据输入材料生成；材料缺失/冲突已在题面与参考答案中标注，未补造材料外事实。

