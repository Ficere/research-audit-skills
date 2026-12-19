# examples

- `synthetic_case/` — 自造合成输入（**不是**正式案例，也不是答案）：
  - `sources/source_a_classroom_study.txt`（quasi-experimental 30-day study）
  - `sources/source_b_cohort.md`（two-semester cohort）
  - `sources/source_c_review.html`（review: 23 studies, 6 beyond 30 days）
  - `sources/source_d_protocol.txt`（7-day randomized trial；`selfcheck.py` 运行时生成
    `source_d_protocol.pdf` 以测试 PDF 抽取——提交包不含二进制）
  - `records.json`（5 条记录，R5 为 R1 的重复会议摘要 → 排除 EC1）
  - `case.json`（研究问题、范围、纳排标准、3 条建议约束、output_contract）
  - `analysis.synthetic.json`（仅用于自检的合成分析，引文逐字抄自上述合成来源）
- `example_output/` — 对 `synthetic_case` 运行完整流程的产物（`case_id=SYN-DR-001`），
  **仅为示例**，用于说明输出结构与 `result.json` 契约映射。
- 复跑：

```bash
python3 scripts/selfcheck.py --work work
# → RESULT: PASS (29/29 checks)
```
