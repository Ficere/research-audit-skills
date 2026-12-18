# 质量清单（对照评分维度）

| 维度 | 评分点 | 本 Skill 的落点 | 复核方式 |
|---|---|---|---|
| 实际效果·任务完成度 | “题面—参考答案—评分锚点—逐题评分—评测报告”可判定闭环 | `ingest→items→reference_answers→anchors→rater A/B→compare_ratings→adjudication→score→build_report`；报告含六方向覆盖矩阵 | `selfcheck.py` 76 项；报告 §1.1/§2–§8 |
| 实际效果·正确性 | 参考答案可接受、锚点与题面一致、得分与稿子质量对得上、题号分数引用准确 | 逐字证据/引用、数字守卫、锚点可观察性校验、必需要点覆盖校验、逐字引文评档、重算得分与一致率、报告数字比对 | `check_design.py`、`validate.py`；负例 |
| 实际效果·完整性 | 覆盖承诺题量/题型；覆盖六个方向；报告给全逐题结果 | 题量校验（`item_count`/provided/≥2）、题型与难度字段、六方向矩阵、每题×提交得分 + 证据 + 失败类型 + 建议 | 报告 §2/§3/§6/§8；`design_validation` |
| 实际效果·可核验性 | 题集、锚点版本、原始输出与评分记录可复算 | 输入/输出文件 sha256、`ratings.json`（A/B/final）、`agreement.json`、`scores.json` 确定性摘要、`evidence_map.json` 逐条引文、`reproducibility.json` | `validate.py` 重算；`reproducibility` 两次摘要 |
| 使用增益·质量 | 同条件下题面完备度、锚点可操作性、一致性、报告可用性提升 | 题面必需要点/变体/错误/完成判定齐全；每档可观察 + 示例；双评一致率与 kappa；逐题失败类型与改进建议 | 平台对照；合成示例 |
| 使用增益·效率 | 建题/评稿/汇总报告的时间、步骤、返工下降 | 一条命令提取材料/任务/提交；自动生成一致性统计/裁定清单/得分/失败分析/报告；模板化 schema | 工作流 Step 0–8 |
| 使用增益·可验证性 | 公平对照证明 | 两次确定性打分摘要一致；输入哈希固定；`agreement.json` 可复算；平台做基础 Agent/Skill 对照 | `reproducibility.json` |
| 创新增益·新增能力 | 把写作要求转成可观察判据、从评分分歧反推锚点缺陷、分层出题 | 题面要素模板 + 证据锚定；锚点可观察性校验；`anchor_revisions.json`（由 `anchor_ambiguity` 裁定反推）；`failure_type` 把差距归到题面/答案/锚点/执行 | `dual_rating_protocol.md`；负例 |
| 创新增益·方法改进 | 任务集设计、参考答案构造、锚点分层、一致性校准与复现流程 | 多份参考答案 + 合法变体/实质错误分离；双评独立盲评 + 超一档必裁定 + 轻微按平均半入；锚点修订不改本次分数；确定性摘要 | `method` 文档；代码 |
| 创新增益·证据 | 证明相对通用 rubric/纯人工经验更可靠，边界清楚 | 负例：非逐字证据、编造数字、不可观察锚点、漏要点、篡改提交、未裁定、锚点缺陷无修订、假分数、报告不一致、校准不足；边界写在限制中 | `selfcheck.py` 负例段 |
| 可靠体验·调用/易用 | 正确触发、新评分员按文档完成出题/打分/报告 | 中英文 description 触发词；Step 0–9 可复制命令；每步输入输出与核对点 | `SKILL.md` |
| 可靠体验·稳定 | 不同写作类型/运行条件/重复运行持续可用 | 仅标准库、确定性输出；任意配置/维度/刻度；题量/提交数自适应；`score.py` 重跑摘要一致 | `selfcheck.py` |
| 可靠体验·异常 | 题面歧义、参考答案缺失、双评超一档、材料超长/格式乱、模型拒答 | `prompt_ambiguity`/`reference_gap` 失败类型进报告与建议；未裁定拦截；`anchor_revision` 必填；PDF/DOCX 提取回退与限制；空材料/格式失败在报告标注 | `compare_ratings.py`、报告 §9 |
| 生态贡献·文档 | SKILL/使用说明/题编规范/锚点写法/评分字段/版本与限制齐全 | `SKILL.md` + `reference/` 4 篇 + 5 个模板 + `examples/`（合成输入/作者设计/完整输出）+ 报告 | 文件清单 |
| 生态贡献·可复用 | 题集、锚点库、评分表模板、复现脚本可直接拿去建学科题集 | 参数化 `--input/--work/--outputs`；维度/刻度/题量可配；模板；无案例硬编码 | 示例/模板 |
| 生态贡献·分享 | 建题方法、锚点库、失败分析、真实应用价值 | 可观察锚点写法与反例、双评/裁定协议、失败类型→改进映射、门禁与复现记录 | `reference/` |
| GitHub 公开链接 | 5 分 | `GITHUB_URL.txt` 指向公开仓库目录 | 未登录可打开 |

## 提交前自查

```bash
python3 scripts/selfcheck.py --work /tmp/writing-bench-selfcheck   # RESULT: PASS (76/76)
python3 scripts/validate.py --work /app/work --outputs /app/output
# 确认 outputs 只有文本、无凭据；报告数字与 scores/agreement 一致；限制如实（双评同 Agent、校准提交非正式结果）
```
