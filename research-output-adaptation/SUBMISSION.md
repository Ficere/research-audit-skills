# SUBMISSION — 科研成果转化写作：换读者/换文体，事实与来源一分不丢

## 好任务

**真实问题**：科研论文、技术报告要变成新闻稿、科普、政策简报、项目材料或通俗摘要。人工改写的
高频失误不是"文笔差"，而是**事实漂移**：关键数字被四舍五入或换单位、样本与时长被删、
"可能/相关"被写成"能治/会降"、限定条件（体外/动物/观察性/单中心）丢失、缩写与术语前后不一、
图表与引用编号丢失；而且改完以后原作者很难逐句核对"到底删了什么、为什么删"。

**为什么值得做**：这类任务输入明确（源材料 + 读者 + 体裁 + 篇幅），输出也明确（可用稿件 +
来源映射 + 改动记录），高频且可复用。平台用 3 个固定案例比较"基础 Agent"与"加载 Skill 的 Agent"，
评分维度正是实际效果（完成度/正确性/完整性/可核验性）、使用增益（更少漂移、更少返工）、
创新增益（受众→取舍→边界→多文体链条）、可靠体验与生态贡献。靠一段"写得好一点"的提示词
无法稳定满足这些维度；可运行、可复核的流程才可以。

**边界**：不新增外部事实/文献，不做新科学判断，不做版式/生图，不负责检索（其材料自带）。

## 好作品

**一句话**：把"哪些必须留"先确定性列出来，再在约束下起草，再用 16 项确定性核对逐条对源文
检查，最后生成逐句对照与来源映射——让"读得懂、留得住、说得准、接得住"变成有定位符的检查。

**调用方式**（运行时 Skill 在 `/skills/weekly-skill`，输入 `/input`，输出 `/app/output`）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output
python3 "$SKILL/scripts/probe_env.py" --input /input --output "$O" --work "$W"
python3 "$SKILL/scripts/read_case.py" --input /input --work "$W"      # 发现 contract/读者/体裁/约束
python3 "$SKILL/scripts/extract_source.py" --brief "$W/case_brief.json" --input /input --out "$W/source_model.json"
python3 "$SKILL/scripts/plan_retention.py" --source "$W/source_model.json" --brief "$W/case_brief.json" \
        --out "$W/retention_plan.json"                                # KEEP/COMPRESS/DROP + must_keep
# （Agent 读源文 + 读者/文体要求，写 draft.md）
python3 "$SKILL/scripts/verify_fidelity.py" --draft "$W/draft.md" --brief "$W/case_brief.json" \
        --source "$W/source_model.json" --retention "$W/retention_plan.json" --work "$W" \
        --out "$W/fidelity_report.json" --md "$W/fidelity_report.md"
python3 "$SKILL/scripts/assemble.py" --input /input --work "$W" --output "$O"
```

**关键流程/资源**：

- `source_model.json`：把源文切成带稳定定位符（`src:file:B03.S2`）的块/句；抽取数字+单位、
  引用、图表编号、限定语（hedging/correlational/causal/certainty/conditions）与缩写展开。
- `retention_plan.json`：逐句给出 `keep/compress/drop` 及理由，汇总 `must_keep`（句子、数字、
  引用、图表、条件、强度词）。结论/结果/局限/样本设计必留；背景/方法细节可压；样板可删。
  Agent 可通读后用 `retention_overrides.json` 修正，不必改脚本。
- `verify_fidelity.py`（核心门禁）：篇幅上下限、必需章节、KEEP 数字与单位、新造数字、引用、
  图表编号、限定条件、hedging/相关语气、源文不支持的因果/绝对断言、缩写首次展开、术语变体、
  行话是否就地解释（按读者判断）、KEEP 论断覆盖度、平均句长、方法上下文。每个 ERROR 带
  源/稿定位符；循环修到 `errors=0`。
- `assemble.py`：稿句↔源句对齐（`evidence_map.json`）、逐原子保留状态（`preserved_facts.json`）、
  逐句改动+理由+人工确认（`change_log.md/.json`）、读者简报、限制清单、术语表，以及 **每个
  `output_contract` 字段都有值** 的 `result.json`（值指向对应产物相对路径；未知字段生成独立摘要）。
- **可复用**：4 种体裁模板（公众科普/政策简报/通俗摘要/技术材料）+ 6 类读者画像 + 保真规则 +
  发布检查清单；所有规则从输入/覆盖文件读取，无案例硬编码；仅用 Python 3 标准库。

**适用条件**：任务给出源材料 + 目标读者/体裁/篇幅（或可从 case.json/task.md 推断）；
产物是文本稿件。PDF 源可用 `pdftotext`/PyMuPDF/pypdf 或运行时 PDF 工具。

**异常处理**：缺读者/体裁/篇幅 → 记假设并要求确认；缺 PDF 抽取能力 → 用运行时工具或标
`partial`；源文数字矛盾/缺单位/可能涉密 → 按最保守写法 + 列入待确认；核对仍有 ERROR →
`status=partial` 并列出未解决项，不伪造完成。

## 好效果

**本地自检（真实执行，合成自备样例，非平台隐藏案例）**：

```bash
cd batch/harbor_sweep/challenge-a7eb6816
PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work
# -> RESULT: PASS (31/31 checks)
```

- 合成源文：虚构的 12 周步行项目（240 名 50–75 岁成人、随机分组、单中心前瞻研究，含数字、
  CI/p 值、图表 2 张、引用、局限、致谢/参考文献样板）。目标：公众科普稿，≤430 词，须含 Summary。
- 端到端：判定 KEEP 12 句 / 必须保留 19 个数字、1 条引用、2 个图表编号、条件若干；写出一稿
  313 词，`fidelity_report` 16/16 项通过、0 错误 0 警告；`assemble` 输出 13 个交付物/字段摘要；
  `preserved_facts` 26/26 个原子保留；`evidence_map` 覆盖全部 KEEP 论断；**两次运行产物字节一致**。
- **12 个负例逐个命中**：删关键数字→`number_missing`；写"proves/cures"→`causal_overclaim`；
  造 40%→`number_unsupported`；删 `[2]`→`citation_missing`；删 `Table 1`→`figure_ref_missing`；
  删单中心→`condition_missing`；去掉 may/suggest/associated→`hedge_lost`；BMI 不展开→
  `abbrev_not_expanded`；用未解释的 hazard ratio→`jargon_unexplained`；超字数→`length_exceeded`；
  删掉一条关键讨论→`must_keep_claim_missing`；缺 Summary→`section_missing`。

**相对基础 Agent 的改善机制（平台做公平对照；本包不预置案例答案）**：
1. 质量：KEEP 清单 + 16 项词法核对把"数字/单位/条件/强度/术语/引用/篇幅"从"看模型心情"变成
   必过门禁；错误带定位符可复算。
2. 效率：改稿只改被点名的定位符；复核者按 `evidence_map`/`change_log` 抽查，不必逐句比对全文。
3. 可验证：确定性输出与合成自检（含负例）证明规则真的会拦住错误；README/清单/模板可被他人复用。

**尚未验证/限制**：
- 未在平台隐藏案例上运行（固定案例与白板由平台提供/生成），无平台分数；
- 核对是词法级：同义改写、语义蕴含、段落逻辑仍需人工复核（脚本会提示 weak_match / warnings）；
- 自动 KEEP 计划是启发式，方法/背景边界需用 overrides 校正；
- 只交文本（Markdown/JSON）；不渲染 PDF/PNG/Office。
