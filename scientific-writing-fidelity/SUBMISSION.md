# SUBMISSION — 科研写作｜保真改写：AI 特征如何改得更好

## 好任务

**真实问题**：编辑已经圈定必须处理的科研段落时，难点不在“改不改”，而在**能否把指定句段
改得真正更好且不丢原意**：作者需要一版可直接替换原文的成稿，而不是删几句套话或换几个近
义词。改写要重组句内信息、压缩无效重复、把抽象表态落到具体命题，使表达更清楚、顺畅、
符合科研写作语气；同时必须保住原有事实、数字、条件、引文落点、证据关系与论断力度。
现有 AI 的典型失败：越改越空/越改越长、删套话时删掉数据或条件、把“拟开展/假设/示例”写成
“已完成/已证明”、把相关写成因果、挪动引文去支持另一句、改错比较方向、把未编号段落也改掉。

**为什么值得做**：这类任务是科研写作辅助里最高频、也最容易造成“保真事故”的环节；评审的
标准是 R（事实与技术含义保真、证据与论断保真、表达改善与场景适配、交付与可核对性）与
V（相对基础 Agent 的增量）及 S（Skill 质量）。把「读编号段/高亮/编辑委托 → 列保护点 →
最小有效编辑 → 机器可检的保真校验 → 逐段替换稿 + 保真核对表」固化成可重复流程，才能稳定
做到“改得更好且可复核”。

**边界**：不判断“该不该改”；不改未编号段落；不补造数据/文献/对象/方法；不改变研究结论
或论证强度（那是实质修改）；不做查重/降重/翻译/纯语法纠错。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；触发条件、运行契约、Step 0–7
工作流、保真规则、AI 特征清单、异常处理、限制），读取后可独立照做。

**文件清单**（31 个文本文件，约 330 KB，**无二进制**）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/probe_env.py` | 环境探测 |
| `scripts/discover_input.py` | `case_id`、`output_contract` 字段→文件名映射、材料清单 |
| `scripts/extract_case.py` | 解析 Word（段落 `[pNNN]`、E## 目标、黄色高亮、批注、表格、编辑要求段）+ `case.json` 事实表；支持 base64 docx/长文本回退 |
| `scripts/validate_rewrites.py` | 保真硬校验：数字（含负号/新增）、单位/Greek、引文（作者-年份/中文“等人（年）”/编号）、hedge/强表述/因果集合、研究状态（计划/假设/示例/进行中/已完成）、否定、锁定文本、标签与范围；AI 特征指标（套话/重复 5-gram/名词化/连接词/长度）；自动生成 8 类保真核对表 |
| `scripts/assemble_outputs.py` | 生成 `replacement_text.md`、`fidelity_checklist.md/json`、`rewrites.json`、`rewrite_report.md`、`evidence.json`、`checklist.json`、`result.json`（统一外层字段 + 契约字段） |
| `scripts/auditlib.py` | 文本规范化、JSON 读写 |
| `scripts/selfcheck.py` | 合成 Word 端到端自检（正例 + 7 类负例 + 无 Word 路径） |
| `reference/ai_features.md` | AI 特征清单（中英）、改写策略、逐段工作法、禁止事项 |
| `reference/fidelity_rules.md` | 保真规则/错误清单、C01 E01 约定、校验口径 |
| `reference/word_reading.md` | Word 读取方式（编号/高亮/批注/锁定文本/上下文/缺目标回退） |
| `reference/rewrites_schema.md` | `rewrites.json` 与输出契约、统一外层字段 |
| `reference/checklist_template.md` | 保真核对表 8 类结构 + Agent 补充字段 |
| `reference/report_template.md` | 报告结构 |
| `templates/rewrites.template.json` | rewrites 模板 |
| `examples/` | 合成案例文本表示与示例输出（`SELF-RW-01`，明确标注示例） |

**关键设计（针对评分点）**：

- **事实与技术含义保真（R1）**：数字/单位/负号/符号/术语硬校验——原句数字必须全部保留、
  不得新增数字；单位与 Greek 符号不得丢；锁定短语逐字保留。
- **证据与论断保真（R2）**：hedge/强表述/因果措辞集合逐项比对（不得增强或削弱）；
  研究状态（拟/将/假设/例如/以…为例/进行中）不得丢失、不得新增“已完成/结果表明”；
  引文（作者-年份、中文“等人（年）”、编号）不得删/新增/移动；否定不得删；范围限定提醒。
- **去 AI 味儿与场景适配（R3）**：套话/拔高表态/机械结构/重复/名词化清单（中英文）+
  可测指标（套话命中、重复 5-gram、名词化、长度比）前后对比；C01 E01 类“已清楚可保留”
  支持 `kept_original` + `keep_reason`；只输出编号段、保留标签、不含其他编号内容。
- **交付与可核对性（R4）**：`replacement_text.md` 逐段可直接粘贴；`fidelity_checklist.md/json`
  每段 × 8 类（数字/单位、研究状态、引文、论断强度、否定/范围、术语/锁定、编辑范围、AI 特征
  改善）+ 原稿/改稿依据 + Agent 的 `preserved_points`/`uncertainties`；`result.json` 保留
  `case_id`、`result`、`evidence`、`status`、`uncertainties` 统一外层字段。
- **可靠体验**：缺 Word/缺目标/无高亮/编号格式不同/多段目标/锁定文本/编辑要求不清/超长文档
  均有处置路径与诚实状态（`success/partial/failed`）；状态由脚本按实情填写。
- **可复用**：脚本仅标准库；Word 解析通用；不硬编码任何案例；换语言/体裁只重跑同一流程。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_case.py" --input "$I" --work "$W"
# 读 doc.txt / case_tables.txt → 逐段改写 → 写 work/rewrites.json
python3 "$SKILL/scripts/validate_rewrites.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

示例：`examples/synthetic_case/`（文本形式；docx 由 selfcheck 临时生成，不随包提交）与
`examples/example_output/`（`case_id=SELF-RW-01`，**仅为示例**）。复现：
`python3 scripts/selfcheck.py --work /tmp/rewrite-selfcheck`。

**适用条件**：含编号目标段的 Word 原稿（E01–E08；公开开发案例可含 E09）与编辑要求/
逐案说明；语言中/英均可；随附 case.json 可提供锁定文本/契约。

## 好效果

**本地真实执行证据（合成自备案例，不涉及任何隐藏/正式案例）**：

1. `python3 outputs/scripts/selfcheck.py --work work` → **`RESULT: PASS (32/32 checks)`**：
   - 抽取：合成 .docx 中 8 个目标段（E01–E08）与黄色高亮、编辑要求段、表格、未编号上下文
     全部被识别；`doc.txt` 保留 `[pNNN] (E##)` 与 `<<highlight>>`。
   - 正例：8 段改写（E01 保留原句 + 理由；其余 7 段删套话/重复/拔高/机械开头，同时保留数字、
     引文、hedge/强表述、研究状态、否定、单位）通过校验；合计字符数下降、套话命下降；
     每段生成 8 类核对表（共 64 行）；`result.json` 含统一外层字段与 8 段 `result.targets` +
     `checklist`；`replacement_text.md`、`fidelity_checklist.md`、`rewrite_report.md` 齐全。
   - 负例全部被拒并给出可定位原因：删数字（E03 去掉 0.8°C）；把假设/拟做改成“证实”（强表述
     新增、研究状态丢失）；挪引文（Smith 2019 → Brown 2022；引文对丢失/新增）；把“尚未验证”
     改成“已验证”（否定被删、新增已完成措辞）；原句未改却未声明保留；新增数字（0.95）；
     缺目标 E07。
   - 异常：无 Word/无目标时 `extract_case.py` 以 exit 3 报警，不编造段落。
2. **确定性**：校验为规则/集合比对，同一 rewrites 重复运行结果一致；指标（套话/重复 5-gram/
   名词化/长度）可复算。
3. **保真边界可解释**：每条 ERROR 都指出目标、被删/新增的 token（数字、引文对、hedge、状态
   词、否定、单位），核对表给出原稿/改稿证据；Agent 语义要点写入 `preserved_points` 并进入
   报告与 `result.json`。

**尚未验证 / 限制（如实说明）**：

- 未在平台固定案例 C01–C03 / 公开开发案例 P01 上运行（这些 Word 材料不在本地下载包内），
  **没有平台分数**；本报告不含任何 benchmark 或 A/B 分数。
- 未做本地“基础 Agent vs 加载 Skill”对照：该对照由平台在固定案例上做两次配对运行；
  本包提供可复跑流程、合成自检与可复算指标。
- 自动校验覆盖可机检的保真项；**语义层面的保真**（同一意思的等义改写、指代、论证作用）
  需 Agent 在 `preserved_points`/核对表中说明并由评审复核，不是全自动判定。
- 改写策略清单为通用规则，不保证对每个学科的“最佳表达”最优；原文本身有歧义/错误时保真
  优先并写入 `uncertainties`。
- Word 解析覆盖常见段落/高亮/批注/表格；复杂文本框、公式、修订痕迹可能不完整。
