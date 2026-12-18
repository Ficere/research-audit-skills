# SUBMISSION — 学术翻译与双语写作（Writing 12: Academic Translation and Bilingual Writing）

## 好任务

**真实问题**：学术翻译里最危险的改动往往很小——把 `92.5%` 写成 `95.2%`、把 `0.50 mg/L` 写成
`0.5 mg/L` 再顺手改值、把 `not effective` 译成「无效」而丢掉归属、把 `may` 译成「将会」、把
`mg/L` 改成 `mg/mL`、把 `[1,2]` 丢掉、同一术语在摘要叫「去除率」在结论叫「清除效率」。这些
问题在通读时很难发现，却足以改变读者对实验条件和结论强度的判断；而作者需要一份**能直接接着
改**的译稿：句段可定位、术语前后一致、数字/单位/引用能逐段核对、有疑问的地方被明确标出来。

**为什么值得做**：学术翻译的质量不是「读起来顺」而是四件事可复核：**术语稳**（输入术语表与全篇
锁定译法一致）、**数字实**（数值、单位、量级、年份、样本量原样落地）、**对得齐**（原文与译文
句段一一对应，图表题注、公式、参考文献保留原位）、**边界清**（否定范围、因果强度、模糊限制语
不增不减，引用与归属完整）。本 Skill 把「术语锁定 → 逐段翻译 → 确定性表面保真核验（数字/单位/
引用/术语/hedge/否定/语言）→ 标记要么修要么带理由+人工确认 → 双语对照与来源映射 → 校验门禁」
固化为可重复流程；平台在 3 个固定案例上比较基础 Agent 与加载本 Skill 的 Agent（3 次重复）；
本地不可复现该评分。

**边界**：不改写论文结论、不补写原文没有的数据/文献；不默认重排参考文献格式；不做公式/表格
结构重建；不联网、不调用外部翻译 API。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、运行契约、不可违反的
规则、Step 0–7 可复制工作流、异常处理、自检与限制）。

**流程**：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input; mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/source_extract.py" --input "$I" --work "$W"   # 句段 source_segments.json + source.txt [sNNN]
python3 "$SKILL/scripts/glossary_extract.py" --input "$I" --work "$W" # 输入术语表(锁定) + 候选术语
# Agent 读 source.txt/术语表，写：
#   work/glossary.json  work/bilingual.json  work/claims.json
#   work/change_log.json  work/overview.json
python3 "$SKILL/scripts/check_translation.py" --work "$W"             # 逐段保真核验 → translation_checks.json
python3 "$SKILL/scripts/validate_outputs.py" --work "$W"              # 硬门禁
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

**关键设计（对照评分点）**：

- **术语稳**：`glossary_extract.py` 解析 `/input` 术语表（CSV/TSV/JSON：`source,target,note` 或
  JSON 列表/映射）为锁定条目，并从原文抽取候选术语（缩写、首字母大写短语、重复 2–4-gram、
  连字符词、化学式 `TiO2`/`CO2`、中文重复 n-gram）。`glossary.json` 有效术语 ≥3 且至少 1 条
  出现在源文；输入表条目自动生效，agent 自造不同译法 → `glossary conflicts with input glossary`
  错误。`check_translation.py` 逐段检查：源段含锁定术语则译段必须含锁定目标术语（中文子串/
  拉丁大小写不敏感）；作者自定译法只能走 `term_exceptions`（带 ≥8 字理由）+ 术语决策 + 人工确认。
- **数字实**：解析器统一科学计数（`3.2 × 10^4`）、千分位、`万/亿`、`thousand/million/billion`、
  全角数字；逐段做源/译数值一一匹配，`number_missing`/`number_added` 精确到数值；来源与译文
  都按同一规则解析（`92.5%`、`0.50 mg/L`、`45.2 mg/g`、年份、`[1,2]`、`Table 1` 均覆盖）。
- **单位实**：规范单位表（`%`、`°C`、`h/min/s/d/yr`、`mg/L`、`g/L`、`µg/L`、`mg/g`、`mL/µL/L`、
  `mM/µM/nM/M`、`J/kJ/K/Pa/kPa/MPa/W/kW`、`mL/min/rpm/Hz/eV`、`USD/CNY` 等及其英文/中文写法）
  逐段多重集比对；`mg/L` 与 `mg/mL`、`%` 与 `‰` 会被标记。
- **对得齐 · 引用保留**：`source_extract.py` 按空行分块、保护 `et al./e.g./Fig.` 等缩写后分句，
  标题/章节标题/正文/参考文献/公式/表格分别定类，`s001…` 稳定句段 id 供对照与回溯。数字引用
  `[1]`/`[1,2]`/`[1–3]` 展开为编号集合，作者—年份 `(Smith et al., 2019)` 与 `（Smith 等，2019）`
  归一化为 `(姓氏, 年份)` 集合，逐段比对；参考文献整段原样保留（不查语言/术语，仍查数字/引用）。
- **边界清**：中英文 hedge 与否定词表逐段比对（`may/suggest/approximately…` ↔
  `可能/提示/大约…`；`not/no/without…` ↔ `未/没有/尚无/并不…`），缺/多都会产生
  `hedge_*`/`negation_*` 标记；有 `language_mismatch`、`missing_translation`、`source_mismatch`
  三类不可确认的结构性标记（必须改译文/恢复原文）。
- **可核验与诚实**：标记分「未确认/已确认」——未确认阻塞校验；确属有意选择须在
  `change_log.acknowledged_flags` 给 `type`+`segment_id`（或 `flag_id`）+≥8 字理由，并在
  `human_confirmations` 列人工确认项；`unresolved`/`omissions` 非空时 `overview.status` 不能
  是 `ok`。`claims.json` 至少 1 条关键论断，`source_quote`/`translation_quote` 逐字校验，映射到
  `evidence_map.json`（含 `source_ref`）。
- **可编辑交付**：`translation.md` 按章节/段落聚合、段前 `<!-- sNNN -->` 注释可回溯；`bilingual.md`
  逐段原文/译文对照并列出标记；`preserved_facts.json` 给出逐段数字/单位对照与引用/术语/标记汇总；
  `change_log.json` 记录修改、术语决策、已确认标记、人工确认、未解决项与略译。
- **体验与异常**：标准库实现；PDF/DOCX/XML/JSON/TXT 抽取与状态记录；语向推断（`target_language`
  或 task/case 关键词）；缺术语表时从原文抽取并建表；公式/表格/参考文献的处置；超长文本的优先级
  （整篇覆盖 → 术语 → 数字/否定 → 风格）；输出目录拒绝二进制。

**文件清单**（33 个文本文件，约 284 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/skillkit.py` | JSON/文本、PDF/DOCX/XML 抽取、输入发现、契约映射 |
| `scripts/probe_env.py` / `discover_input.py` | 环境探测 / 输入发现 |
| `scripts/source_extract.py` | 源稿 → 句子级 `source_segments.json` + `source.txt`（保留标题/章节/参考文献/公式/表格类别） |
| `scripts/glossary_extract.py` | 输入术语表解析 + 候选术语抽取 |
| `scripts/check_translation.py` | 逐段数字/单位/引用/术语/hedge/否定/语言核验；标记确认匹配 |
| `scripts/validate_outputs.py` | 硬门禁：覆盖/语言/原文、未确认标记、术语表、claims 引文、change_log/overview、状态 |
| `scripts/assemble_outputs.py` | 生成 `translation.md`、`bilingual.md`、`preserved_facts.json`、`evidence_map.json`、`change_log.json`、`report.md`、`result.json`、契约映射 |
| `scripts/selfcheck.py` | 合成 21 段 EN→ZH 自检（53 项断言：正例 + 19 负例 + 2 确认/例外正例） |
| `reference/*.md` | 输入契约、schema 与校验、翻译规则/单位规范表/误判防护 |
| `templates/*.json` | glossary/bilingual/claims/change_log/overview 模板 |
| `examples/` | 合成输入与示例输出（标注示例，非正式答案） |

**最小调用示例（合成，非正式案例）**：`examples/synthetic_case/` 是一篇 21 段的虚构英文论文
（可见光下 TiO2 去除罗丹明 B；含 92.5%、45.2 mg/g、25 °C、30 min、500 USD、[1,2]/[3]/
(Smith et al., 2019)、hedge 与否定、3 条输入术语表）与中文译文；`examples/example_output/` 是
其上运行脚本的完整输出（`case_id=SELF-TR-01`）。复现：

```bash
python3 scripts/selfcheck.py --work /tmp/tr-selfcheck --examples-dir /tmp/tr-examples
```

## 好效果

**本地可验证的证据（真实执行，合成案例）**：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work
# RESULT: PASS (53/53 checks)
```

- 正例：21 个源段落全部译出（标题/6 个章节标题/11 个句段/3 条参考文献）；8 条锁定术语（含输入
  术语表 3 条）逐段一致；`check_translation.py` **0 个未确认标记**——92.5%/45.2 mg/g/0.50 mg/L/
  30 min/25 °C/500 USD、`[1,2]`/`[3]`/`（Smith 等，2019）`、`提示/或许`（suggest/may）、
  `并不`（not）、`尚无`（no study）、`未`（no significant loss / was not performed）全部保留；
  组装 `status=ok`，`result.json` 含 `case_id` 与全部 `output_contract` 字段（`deliverable`→
  `translation.md`、`preserved_facts`→`preserved_facts.json`、`evidence_map`→`evidence_map.json`、
  `change_log`→`change_log.json`），输出全为文本；`translation.md` 保留 92.5%、[1,2]、参考文献
  原文；`bilingual.md` 对齐 s001–s021；`preserved_facts.json` 逐段数字/单位对照；`evidence_map.json`
  4 条 claims 均带 `source_anchor`。
- 负例（均被校验拒绝）：数字 92.5→95.2；否定丢失（「未观察到」→「观察到」）；多译 hedge
  （预算句加「大约」）；术语变体未记录（去除率→清除效率）；引用 [1,2] 被删；译文写成英文
  （language_mismatch）；少译一段（missing_translation）；改 `source_text`（source_mismatch）；
  claim 的 source_quote / translation_quote 伪造；术语表与输入表冲突；术语表 0 条；change_log
  缺键；有 unresolved 却写 `status: ok`；已确认标记但无人工确认；确认理由过短；缺 claims；
  缺 overview；术语例外无理由。
- 正例（受控偏离被正确接纳）：术语例外带理由（作者自定「清除效率」）→ 校验通过并记入
  `term_exceptions`/`term_usage`；多译 hedge 带 ≥8 字理由 + 人工确认 → 通过并进入
  `acknowledged_flags` 与 `human_confirmations`（报告中标为已确认）。

**与基础 Agent 的对比**：平台在 3 个固定案例 × 3 次重复上生成基础 Agent 与加载本 Skill 的
对照结果；本提交**不预置分数**，也无平台运行记录。可验证的增益来自确定性核验：模型自述
「数字、术语、引用都保留了」不算数——逐段数值/单位/引用/术语/hedge/否定核验会给出具体标记，
未处理的标记会阻塞校验；`bilingual.md` 与 `translation.md` 的段落 id 使作者能在原始位置逐段修改。

**可复用的效率提升**：新增一篇稿件只需重跑 Step 0–6；输入术语表自动锁定并检查，作者自定译法
通过例外机制留痕；`bilingual.md` 的段落对齐与 `preserved_facts.json` 的逐段数字/单位对照把
「回原文找定义、手工比对符号、重复代入」变成一次确定性扫描；`translation.md` 的段落注释让译者
可以直接在编辑器中定位并修改。
