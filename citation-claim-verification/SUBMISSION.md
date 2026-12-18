# SUBMISSION — 引用与事实核验：论文质量审查，发现问题也给出证据

## 好任务

**真实问题**：论文里最常见的质量缺陷不是「错别字」，而是**引用看着规范、却不支持句子里的结论**：
正文把横断面关联写成因果、把摘要数字和结果数字对不上、样本量在方法/结果/表之间变化、
只报 p 值不报效应量与区间、伦理和数据的声明缺位、预印本/正式版/更正混用。科研人员、
审稿人和期刊编辑要在有限时间内逐条核实，靠人读容易漏，靠通用 AI 又容易「凭印象断言」
或把「没找到」写成「不存在」。

**为什么值得做**：审查结论要真正进入科研流程（投稿前自查、审稿意见、内部质量审查），
必须满足三件事：每条结论指得到具体原文位置；判定与引文/数据语义一致（不是堆问题数量）；
换一个人按记录能复核出同一批结论。本 Skill 把「主张拆条 → 原文定位 → 引文/数值证据 →
支持度判定 → 严重度分级 → 可执行修改建议 → 校验门禁」固化成可重复流程。

**边界**：不做论文润色/翻译/综述/重新统计建模，也不替作者或期刊下最终学术裁定；
撤稿、版本差异等需要外部信息的项在离线环境明确标 `needs_review`，不编造。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、运行契约、
Step 0–6 可复制命令、六类检查点、判定/严重度规则、异常与降级）。

**文件清单**（28 个文本文件，约 231 KB，无二进制、无符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/probe_env.py` | 环境探测（PDF/OCR 路线、可用库） |
| `scripts/discover_input.py` | `case.json` 契约字段、状态枚举、材料清单、范围提示 |
| `scripts/extract_sources.py` | PDF/DOCX/TXT/MD/HTML/JSON/CSV → 页/块锚点文本；PDF 多级回退 + 内置 FlateDecode/Tj 提取；DOCX 用 zip+XML |
| `scripts/locate.py` | 逐字短语/正则定位、展开块、提交前核对引文 |
| `scripts/validate_audit.py` | 硬门禁：六类覆盖、状态/判定/严重度一致、定位可解析、引文逐字、证据/字段完整性、拒绝空泛建议 |
| `scripts/build_audit.py` | 生成 `audit_report.md`、`findings.json`、`claims.json`、`evidence.json`、`run_notes.md`、`result.json` |
| `scripts/srclib.py` | 文本规范化、引文子串校验、哈希、JSON 读写 |
| `scripts/selfcheck.py` | 合成案例端到端自检 + 16 个负例 + PDF/DOCX 回退测试 |
| `reference/facets.md` | 六类检查项定义、常见缺陷、必备字段 |
| `reference/verdict_severity.md` | 状态/判定/严重度对应表与误报清单 |
| `reference/evidence_locator.md` | 定位串、逐字引文规则、`.locate` 用法、外部来源处理 |
| `reference/audit_schema.md` | `audit.json` 字段与 `result.json` 映射 |
| `reference/guardrails.md` | 防误判、防编造、异常与降级 |
| `templates/audit.template.json` | 可直接改写的骨架 |
| `examples/` | 合成输入 + 示例输出（明确标注示例） |

**关键设计（对准评分点）**：

- **实际效果·完成度/完整性**：六类固定键 + `category_coverage` 全覆盖留痕；finding 统一承载
  「位置、原文、判定、严重度、修改建议」；报告按严重度/类别组织，并单列「已核查无问题」
  与「待复核」。
- **正确性**：判定必须与状态一致（`issue` 只能配部分支持/不支持/矛盾，`needs_review` 只能配
  无法判定）；引用存在与引用支持分开：`citation_support` 问题必须写 `cited_work` 与
  `support_gap`；统计问题必须给 `quantities` 数值对照（原报告 vs 另处/重算）。
- **可核验性**：所有 quote 在 `extract_sources.py` 分块文本上做**逐字子串校验**（忽略空白/
  大小写变体但拒绝改词、拒绝跨块拼接）；定位串 `S<源>:p<页>:b<块>` 必须能在
  `sources.json.block_index` 解析且来源/页码一致；`evidence.json` 汇总全部定位。
- **误报控制**：`issue` 必须至少有一条**本地**证据，只有外部链接的必须降为 `needs_review`；
  「覆盖=covered」却没有同类别 finding、或 `no_issue_found` 却有 finding 都会被拒绝；
  `suggestion` 拒绝「完善/改进/优化」空话；`review_scope.limits` 必须写清未核查范围。
- **创新增益**：把「支持度」落成可校验的状态机（支持/部分支持/不支持/矛盾/无法判定）+
  强制 `support_gap`/`quantities` 证据字段 + 外部证据不得升格为 issue 的规则；块级定位串
  与逐字引文校验使「换人复核」可机械执行；离线环境下把撤稿/版本核验诚实降级为待复核。
- **可靠体验**：Step 0–6 命令可复制；`probe_env` 报路由；PDF 多级回退（pdftotext / pypdf /
  pdfplumber / fitz / 内置）与 DOCX stdlib 提取；异常表覆盖扫描件、缺页、冲突、超长、
  图片、空输入、重复运行；状态只会被下调不会被上调。
- **生态贡献**：schema + 检查点 + 判定规则 + 模板 + 合成示例 + 一键自检 + 公开 GitHub 目录；
  无案例硬编码，可换学科/论文直接复用。

## 好效果

**本地证据（真实执行）**：macOS，Python 3.14.6，仅标准库。

```bash
cd batch/harbor_sweep/challenge-cbe96f01
PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work --publish-example
```

最终输出：`RESULT: PASS (44/44 checks)`。

合成案例（自造，非正式案例）：虚构 120 人睡眠-注意力横断面手稿，自检覆盖 9 条 finding
（7 issue + 1 no_issue + 1 needs_review）覆盖六类，以及 16 个负例：

- **正例**：`quote` 逐字通过；定位可解析；`result.json` 含 `case_id`、`status=answered`、
  全部 5 个 `output_contract` 字段；`claims` 9 条；报告中出现六类与全部 finding；
  `findings.json` 计数为 issue=7 / no_issue=1 / needs_review=1。
- **负例（均被校验拒绝）**：引文非逐字、悬空块、错来源、issue 用 `severity=none`、
  issue 用 `verdict=supported`、缺类别覆盖、covered 无 finding、citation_support 缺
  `support_gap`、统计 issue 缺 `quantities`、needs_review 写 supported、`limits` 为空、
  case_id 不一致、空泛建议、只有外部证据的 issue、重复 finding_id、issue 无证据。
- **抽取回退**：内置 PDF 解析能读出简单文本 PDF；stdlib DOCX 提取能读出段落；缺
  `audit.json` 时 `build_audit.py` 拒绝产出。
- **无二进制**：合成输出目录只有 `.md/.json`。

**与基础 Agent 的对照（设计）**：平台将在 3 个固定案例上各跑 3 次基础 Agent 与 Skill Agent。
本 Skill 的预期增益来自可机械检查的部分：定位串+逐字引文约束减少「看起来像真的」的引文；
状态机阻止把无法判断写成确定结论；`support_gap`/`quantities` 强制写出判断依据；
六类覆盖表避免只审「显眼问题」。**当前未提交、未在平台隐藏案例运行，无平台分数**；
所有示例与自检数字均来自合成材料，不代表正式案例。
