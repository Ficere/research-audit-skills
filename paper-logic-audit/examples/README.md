# 示例（合成案例，非正式案例答案）

- `synthetic_case/`：自造的虚构论文（约 370 词，故意埋了 8 处问题：横断面设计+因果结论、
  摘要 63% 与结果 58% 不一致、引言承诺的 5 年 incident diabetes 分析未交付、引用 [7] 无条目、
  p 值缺检验/n、“significant” 与 p=0.11 矛盾、讨论称“客观测量”而方法为自报、缺 Limitations/
  数据可用性声明）、对应的 `case.json`（含 `output_contract`）与 `task.md`。
- `example_output/`：用本 Skill 在合成案例上生成的**示例输出**（`review_report.md`、
  `findings.json`、`evidence.json`、`checklist.json`、`claims.json`、`result.json` 和 Agent
  输入的 `findings.input.example.json`）。`case_id = SELF-01`，**不是任何正式案例的结果**。

复现：

```bash
cd /path/to/skill   # 本目录的上一级（含 scripts/）
python3 scripts/selfcheck.py --work /tmp/audit-selfcheck
```

`selfcheck.py` 会重新生成合成案例（TXT/DOCX/PDF/内联 JSON）、跑完抽取→扫描→校验→组装，
并检查负例（伪造引文、泛泛建议、错误块定位）和异常路径（空 PDF、无稿件）。
