# 深度研究报告：综合证据，也说明边界

- case_id: `SYN-DR-001`
- 研究问题：Does spaced retrieval practice improve retention compared with massed practice in undergraduate STEM courses, and for how long?
- 范围：Undergraduate STEM courses; retention outcomes measured at 7 days or longer
- 生成时间：2026-12-19T01:22:03Z
- 状态：**ok**（校验 15/15 通过）

## 1. 问题拆解（可独立检索的子问题）

| 子问题 | 类型 | 依赖 | 文本 |
|---|---|---|---|
| Q1 | effect | — | Does spaced retrieval practice improve retention compared with massed practice in undergraduate STEM courses? |
| Q2 | time | Q1 | How durable is the benefit beyond 30 days, and what limits the evidence? |
| Q3 | scope | Q1 | Does the evidence generalize to engineering and mathematics courses? |

## 2. 检索计划与前瞻性筛选协议

- 预注册协议：是（prospective protocol defined before screening the 5 identified records）
- 筛选阶段：title_abstract_fulltext；日期：2026-01-15
- 纳入标准：IC1: primary study or systematic review comparing spaced retrieval with massed practice；IC2: undergraduate students in a STEM course；IC3: retention outcome measured at 7 days or longer
- 排除标准：EC1: duplicate or preliminary report of an already-included dataset；EC2: not an undergraduate STEM sample

| 查询 | 子问题 | 查询式 | 来源范围 | 顺序 | 依赖 | 停止条件 |
|---|---|---|---|---|---|---|
| SQ1 | Q1 | spaced retrieval retention undergraduate | provided sources S1-S4 (education/psychology literature) | 1 | — | all identified records screened and Q1 has evidence or an explicit gap |
| SQ2 | Q2 | retention beyond 30 days spaced practice | provided sources S1-S4 | 2 | SQ1 | stop when no further included source reports retention beyond 30 days |
| SQ3 | Q3 | engineering mathematics spaced retrieval | provided sources S1-S4 | 2 | SQ1 | stop if no included study covers engineering or mathematics |

### 筛选台账（全部记录）

识别记录 5 条 → 纳入 4 条 / 排除 1 条。

| 记录 | 来源 | 判定 | 标准 | 理由 |
|---|---|---|---|---|
| R1 Spaced retrieval and long-term retention in undergraduate biology | S1 | include | IC1 | primary classroom comparison of spaced retrieval with massed study; 30-day outcome reported |
| R2 A two-semester cohort study of spaced retrieval | S2 | include | IC1 | primary two-semester cohort study of spaced retrieval and final-exam outcomes |
| R3 Review of retrieval practice studies | S3 | include | IC1 | systematic review of 23 retrieval-practice studies |
| R4 Randomized trial of spaced practice | S4 | include | IC1 | randomized trial of spaced practice with a 7-day retention outcome |
| R5 Conference abstract: spaced retrieval in undergraduate biology | S1 | exclude | EC1 | conference abstract reporting the same 214-student dataset as R1 |

## 3. 证据矩阵（逐条可回到原文定位）

| 证据 | 子问题/结论 | 来源·定位 | 方向 | 强度 | 原文摘录（verbatim） | 解读 |
|---|---|---|---|---|---|---|
| E1 | Q1 / C1 | S1 b0002 | supports | medium | Spaced retrieval practice improved 30-day retention by 18 percentage points compared with massed practice. | Classroom comparison reporting an 18 percentage-point 30-day retention advantage for spaced retrieval. |
| E2 | Q1 / C1 | S2 b0002 | supports | medium | In a two-semester cohort study, students who used spaced retrieval scored 0.42 SD higher on the final exam (n=412). | Cohort study reporting a 0.42 SD final-exam advantage for spaced retrieval (n=412). |
| E3 | Q2 / C2 | S3 b0002 | supports | medium | The review of 23 studies found moderate evidence for spacing effects, but only 6 studies measured retention beyond 30 days. | The review rates the evidence as moderate but notes only 6 of 23 studies measured retention beyond 30 days. |
| E4 | Q1 / C3 | S4 p.1 | supports | medium | A randomized trial with 96 undergraduates found no significant difference at 7 days (d = 0.05, p = 0.41). | A randomized 7-day trial (n=96) found no significant difference between conditions. |
| E5 | Q3 / C4 | S3 b0003 | supports | medium | Most included studies were conducted in psychology and biology courses; engineering and mathematics courses were rarely represented in the included studies. | Included studies come mostly from psychology and biology; engineering and mathematics are rarely represented. |

## 4. 冲突证据与处理

### X1（Q1）
- 双方证据：E1, E2, E4
  - [supports] C1: A 30-day classroom study and a two-semester cohort report benefits of spaced retrieval.
  - [contradicts] C3: A randomized 7-day trial with a single 20-minute session found no significant difference.
- 处理方式：**reconciled_by_scope**
- 理由：The two results refer to different retention windows and dose: the positive evidence is at 30 days or longer, while the null result is a single 20-minute session measured at 7 days. Keep the positive claim bounded to 30-day-or-longer outcomes and the null claim bounded to 7 days.
- 边界：7 days vs 30+ days; the 30-day evidence is quasi-experimental/cohort, not randomized.

## 5. 综合结论（逐子问题）

### Q1 — answered
At 30 days and at final exam, spaced retrieval is associated with better retention in undergraduate biology/psychology, but a randomized 7-day trial found no short-term benefit; the effect depends on the retention window and study design.
- **C1**（supported，fact）Spaced retrieval is associated with higher retention than massed practice in undergraduate biology and psychology, with a 30-day advantage of 18 percentage points and a 0.42 SD final-exam advantage. [S1 b0002] [S2 b0002]
- **C3**（supported，fact）A randomized 7-day trial found no significant difference between spaced and massed practice. [S4 p.1]

### Q2 — partially_answered
Evidence beyond 30 days is thin: only 6 of 23 reviewed studies followed retention beyond 30 days, and the included classroom study stopped at 30 days.
- **C2**（supported，fact）Only 6 of 23 reviewed studies measured retention beyond 30 days. [S3 b0002]
- 缺口：G1

### Q3 — partially_answered
Generalization to engineering and mathematics is not established: the included studies come mainly from psychology and biology.
- **C4**（supported，fact）The evidence base is concentrated in psychology and biology courses; engineering and mathematics are rarely represented. [S3 b0003]
- 缺口：G2

## 6. 研究空白（区分检索缺口与证据缺口）

| 缺口 | 子问题 | 类型 | 陈述 | 依据 |
|---|---|---|---|---|
| G1 | Q2 | evidence_gap | Few included studies measure retention beyond 30 days: only 6 of 23 reviewed studies. | E3 (R3) reports 6 of 23 studies beyond 30 days; S1 explicitly states its follow-up ended at 30 days. |
| G2 | Q3 | search_gap | No included study covers engineering or mathematics courses; the search was limited to the four provided education/psychology sources. | Query SQ3 over S1-S4 returned no eligible engineering/mathematics study; E5 (R3) confirms rare representation. |

## 7. 有边界的建议

**Embed brief spaced retrieval quizzes in existing undergraduate course schedules**（course coordinators in biology and psychology）

- add three short retrieval quizzes per week for six weeks within existing class time, reusing current cohorts
- measure 30-day retention with the same outcome used in R1 so results are comparable
- report 7-day and 30-day outcomes separately and do not extrapolate beyond 30 days

| 约束 | 是否满足 | 如何满足 |
|---|---|---|
| proposal must use existing course cohorts only (no new randomized trial) | 是 | the plan embeds quizzes in existing sections, adds no new randomized trial, and uses current cohorts and routine assessments |
| class time added must not exceed 8 weeks | 是 | the plan runs for six weeks, below the 8-week limit |
| must not claim effects beyond the measured retention window | 是 | actions claim 30-day retention only and report 7-day outcomes separately without extrapolation |

- 证据支撑的结论：C1, C2, C3
- 不声称（not claimed）：no claim that spacing works beyond 30 days；no claim for engineering or mathematics courses
- 不确定性：The 30-day evidence is quasi-experimental/cohort (self-selection), and only 6 of 23 studies measured retention beyond 30 days.

## 8. 不确定性与限制

- Only the four provided sources were assessed; no external database search was performed.
- The 30-day evidence is observational/quasi-experimental; self-selection limits causal inference.
- Generalization to engineering and mathematics is not supported by the included sources.

## 9. 来源清单

| 来源 | 类型 | 标题 | sha256(12) | 证据条数 |
|---|---|---|---|---|
| S1 | text | Spaced Retrieval and Long-Term Retention in Undergraduate Biology | 700fa6b3f37a | 1 |
| S2 | text | Two-semester cohort study | 56499ff2c068 | 1 |
| S3 | html | Review of retrieval practice studies | f922185ae53a | 2 |
| S4 | pdf | source_d_protocol | debf2b1785c8 | 1 |

## 10. 复跑命令

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_sources.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/grep_sources.py" --work "$W" --query "<关键词>"
# Agent 写 $W/analysis.json（拆解/检索计划/筛选/证据/冲突/缺口/建议）
python3 "$SKILL/scripts/validate_evidence.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```
