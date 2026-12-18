# SUBMISSION — 学术写作 Benchmark 与评测工具（A Skill for Benchmarking and Evaluating Academic Writing）

## 好任务

**真实问题**：要评测“学术写作好不好”，最常见的失败不是分数低，而是分数没有意义：
题面没带够输入材料/指令/格式/必需要点，两名评分员不商量就判不出同一个通过与否；
参考答案只认一篇范文，把合法写法变体当错、把实质错误当风格；评分锚点写成“准确、完整”
这种不可观察的形容词，评分员各落各档；同一批题重跑一次一个样；报告只有一个总分，
看不出差距出在题面、参考答案、锚点还是执行。本课题明确聚焦这五个问题（题能判定、
答案站得住、锚点打得齐、跑得可复现、报告说得清），并把“任务集设计/参考答案/评分锚点/
标注一致性/运行复现/评测报告”六个方向作为评分重点。

**为什么值得做**：写作评测结果要能用于真实评审、模型对比或教学反馈，必须可判定、
可复算、可定位问题。本 Skill 把设计、双评、裁定、锚点修订、确定性评分与报告固化为一条
可重复运行的流水线，每个结论都有可核对的输入材料引文或提交引文，每个失败都有类别和
改进方向。

**边界**：不替用户写论文正文、不调用外部评分模型/联网、不做真人被试实验；双评是同一
Agent 的两次独立盲评（不是独立真人评分员）；无官方提交时只用自造校准提交检验锚点与
流程（明确标注非正式结果）。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；五个问题的对应机制、不可违反
规则、运行契约、Step 0–9 命令、输入映射与容错、限制）。

**文件清单**（`outputs/` 只含文本；运行时在 `/app/work` 与 `/app/output` 写产物）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程、规则、命令、异常处置 |
| `scripts/probe_env.py` | 环境与输入盘点 |
| `scripts/bmlib.py` | 材料/提交块切分、逐字 quote 匹配、评分汇总、一致性统计（精确/相邻/平均差/二次加权 kappa）、最终档位、逐题/提交得分、失败类型与建议、PDF/DOCX 文本回退 |
| `scripts/ingest.py` | 自动识别材料/已给任务/提交/评分表/配置（题量/刻度/维度/权重/重复次数），生成 `inputs.json`、`source_blocks.json`、`inputs_report.json` |
| `scripts/check_design.py` | 设计门禁：题面要素、必需要点逐字证据、参考答案覆盖/变体/实质错误/数字守卫、锚点可观察性与档位齐全、provided 提交保真、校准提交要求 |
| `scripts/compare_ratings.py` | 双评校验（键集/档位/逐字引文/失败类型与档位一致）、一致性统计、主要分歧列表、裁定校验（证据/理由/原因/锚点修订）、最终档位 |
| `scripts/score.py` | 确定性逐题/提交得分、失败类型分析（双评合计 + 逐题主导 + 建议）、锚点修订生成、确定性摘要 |
| `scripts/build_report.py` | 组装 15 个交付物、评测报告、证据映射、复现记录与 `result.json`，自动跑输出门禁 |
| `scripts/validate.py` | 重算一致性/最终档位/得分/失败次数/锚点修订，核对报告数字、输出哈希与契约字段 |
| `scripts/selfcheck.py` | 自造合成案例端到端自检（76 项断言，12 组负例） |
| `reference/` | 设计 schema、双评协议、输入映射与配置、交付物/门禁、质量清单 |
| `templates/` | items / reference_answers / anchors / rater / adjudication 模板 |
| `examples/` | 合成输入（1 合成论文/2 题/4 提交）+ 作者设计文件（题集/答案/锚点/双评/裁定）+ 完整示例输出（明确标注示例） |

**关键设计（对照五个问题与评分点）**：

- **题能判定**：`must_include` 每条挂逐字材料证据；题面含输入定位、体裁/受众/格式/字数/
  引用要求、可接受变体、不可接受错误、完成判定；`check_design.py` 强制（题量、provided
  `item_id` 保留、≥2 必需要点、变体/错误非空）。
- **答案站得住**：每题 ≥1 primary + 建议 acceptable_variant；答案覆盖全部必需要点；引用
  逐字命中；`variation_notes` 区分合法风格差异，`substantive_errors` 列出不可接受错误；
  数字守卫拒绝材料外数字（负例验证）。
- **锚点打得齐**：每维度每档 `observable` 必须是文本里能看到的现象（≥25 字符并含可观察
  线索）+ 示例；维度/刻度与配置一致；分歧政策（|A−B|≥2 必裁定）与修订政策（锚点缺陷
  进下一版、不改本次分数）必填；非可观察锚点被门禁拒绝。
- **标注一致性**：`rater_a/b` 两次独立盲评（键集完全一致、每条评分带提交逐字引文、失败
  类型与档位一致）；`compare_ratings` 计算精准/相邻一致、平均绝对差、二次加权 kappa；
  |A−B|≥2 必须裁定（final_level + rationale + 引文 + cause）；`anchor_ambiguity` 必须提
  锚点修订；未裁定主分歧直接阻塞，不写最终评分。
- **跑得可复现**：`build_report` 两次运行 `score.py` 取确定性摘要并比对；`reproducibility.json`
  记录输入/输出文件 sha256、命令、环境、权限、预算、两次摘要与限制；`final_ratings` 规则
  确定（裁定优先；1 档差异按平均半入）。
- **报告说得清**：`evaluation_report.md` 含六方向矩阵、逐题题面/必需要点/变体/错误、参考
  答案摘要、锚点表、一致性表与裁定/锚点修订、逐题×提交得分 + 证据引文 + 失败类型 + 改进
  建议、总体得分、失败类型总表与建议、复现记录与限制；校验器强制报告包含每个题均分、
  每个题×提交得分、提交总体得分、总体精确一致率、主导失败类型。
- **诚实边界**：`status.json` / 报告限制写明“双评=同 Agent 两次独立盲评”“校准提交非正式
  结果”“锚点修订只进下一版”；不编造平台分数。

**怎么用（最小示例）**：

```bash
python3 scripts/ingest.py --input /input --work /app/work
# Agent 写 work/items.json、reference_answers.json、anchors.json、submissions.json
python3 scripts/check_design.py --work /app/work
# Agent 做两次独立盲评：rater_a.json 然后 rater_b.json
python3 scripts/compare_ratings.py --work /app/work     # 列出需裁定的主要分歧
# Agent 写 work/adjudication.json；重跑：
python3 scripts/compare_ratings.py --work /app/work
python3 scripts/score.py --work /app/work
python3 scripts/build_report.py --work /app/work --outputs /app/output
```

适用条件：有科研材料（或已给题目/提交）与评测要求；纯标准库、离线。限制：PDF 为简单
FlateDecode 文本回退（扫描件需平台工具）；材料缺失时不编造；同 Agent 双评不等于人工
一致性；校准提交不能代表真实模型排名。

## 好效果

**本地可复现证据（合成案例，非平台分数）**：

```bash
python3 outputs/scripts/selfcheck.py --work work
# RESULT: PASS (76/76 checks)
```

合成案例（自造，**非隐藏/正式案例**）：1 篇合成论文、2 道已给任务（W1 编辑注释 / W2 方法
与局限摘要）、4 份已给提交（2 强 2 弱）、5 维度 × 4 档锚点、4 份参考答案（2 primary +
2 acceptable_variant）、20 对双评评分（2 处主要分歧 + 3 处轻微分歧）、2 条裁定（1 条
`anchor_ambiguity` 带锚点修订，1 条 `prompt_ambiguity`）。

- 逐题得分：W1 均分 **70.0%**（S1 93.3% / S2 46.7%）；W2 均分 **73.3%**（S3 93.3% /
  S4 53.3%）；提交总体：S1 93.3%、S2 46.7%、S3 93.3%、S4 53.3%。
- 一致性：20 对评分精确一致 **75.0%**、相邻一致 90.0%、平均绝对差 0.25、二次加权 kappa
  **0.6497**；2 主要 + 3 轻微分歧，全部主要分歧已裁定；锚点修订 1 条（`source_fidelity`
  第 1 档：把“缺失定位符”与“缺失条件”分开），进入 `anchors-v2-proposed`。
- 失败类型：execution_error 19、prompt_ambiguity 3、anchor_ambiguity 1、reference_gap 1；
  逐题主导类型与改进建议进入报告（题面/参考答案/锚点/执行各自对应改法）。
- 76 项断言覆盖：材料与已给任务/提交识别、设计门禁（题集/答案/锚点/提交）、双评校验与
  一致率、主/次分歧、裁定与锚点修订、确定性两次打分摘要一致、15 个输出文件、报告数字
  （均分/逐题得分/一致率/失败类型）、证据映射 20 条逐字引文、契约字段、复现哈希。
- 12 组负例全部被门禁拦截：非逐字 must_include 证据、参考答案编造数字、不可观察锚点、
  参考答案漏必需要点、篡改官方提交、丢失已给任务 id、未裁定主要分歧、裁定引文不在提交
  中、`anchor_ambiguity` 无锚点修订、手改分数、报告隐去真实均分、无官方提交时校准提交不足。

**相对基础 Agent 的改进（由平台在固定 3 案例 × 3 次重复上判定，本提交不声称分数）**：
基础 Agent 容易写通用题面/唯一范文/形容词锚点、评完只给总分、不裁定超一档分歧、不给
失败归因与复现记录；本 Skill 用逐字证据与数字守卫固定事实、用可观察锚点与多份参考答案
约束判定、用两次独立盲评 + 超一档必裁定 + 锚点修订定位缺陷、用确定性重算与报告数字
比对保证可复现与可得清。平台按“实际效果 / 使用增益 / 创新增益 / 可靠体验 / 生态贡献”
与 GitHub 公开链接评分；本提交**尚未在平台运行，无任何 benchmark 分数**，不编造对照结果。
