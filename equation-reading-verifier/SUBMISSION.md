# SUBMISSION — 论文公式解析、推导与数值核验（Skill for Parsing, Explaining, and Checking Equations in Papers）

## 好任务

**真实问题**：读论文时公式是最容易“看错”的部分。出版商 XML 里有 MathML 时，分式、上下标、
括号层级和希腊字母都带着结构；一旦压成一行文本或让人凭记忆重写，`\frac{a b}{c}+d` 与
`\frac{a b}{c+d}` 这种差别就会悄悄改变含义。符号又常常散落在正文的 “where …” 句子、表格
或附录里：同一个字母可能是变量、下标标签或单位；单位缺失时按常识补一个，轻则变量表不可信，
重则把数量级算错。推导步骤里的近似与边界条件（稳态、初始速度、低配体近似）也常被省略，
导致读者无法判断这一步为什么成立、何时失效。

**为什么值得做**：科研阅读需要的是**可复核**的四件事——认得准（结构与符号完整还原）、
讲得清（每个符号有可指回原文的定义与单位）、推得顺（推导可拆成带依据的步骤并标明假设）、
算得回（数值代入能复算，符号/单位/量级错误能被同一流程发现）。现有通用做法要么只贴一段
LaTeX，要么把变量表写成常识罗列，既没有来源锚点，也不会把“原文没写”与“已核实”分开。
本题还刻意包含一类**没有公式表示、没有可复算原始数据**的材料：合格的做法不是反推公式或填 0，
而是只核对明确报告的结果与条件并如实报告 `partial`/`insufficient_evidence`。

**边界**：不把与本篇无关的教科书推导冒充原文结论；不翻译整篇论文；不从模糊图像猜符号；
不联网、不执行外部代码。平台在 3 个固定案例上比较基础 Agent 与加载本 Skill 的 Agent 的实际
结果（3 次重复）；本地不可复现该评分。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` YAML frontmatter；触发条件、运行契约、
Step 0–7 可直接复制的工作流、不可违反的规则、异常处理、自检与限制）。

**流程**：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input; mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_materials.py" --input "$I" --work "$W"   # 文本块 + MathML 公式节点
python3 "$SKILL/scripts/mathml_to_latex.py" --work "$W"                 # MathML → LaTeX（自动初稿）
python3 "$SKILL/scripts/symbol_extract.py" --work "$W"                  # 符号原子 + 原文定义上下文
# Agent 读 materials.txt / equations_auto.md / symbol_candidates.json，写：
#   work/equations.json  work/symbols.json  work/derivations.json
#   work/numeric_checks.json  work/claims.json
python3 "$SKILL/scripts/verify_numbers.py" --work "$W"                  # 数值/单位/数量级重算
python3 "$SKILL/scripts/validate_outputs.py" --work "$W"                # 硬门禁
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

**关键设计（对照评分点）**：

- **认得准 · 结构保留**：`mathml_to_latex.py` 规则化转换 `mfrac/msup/msub/msubsup/msqrt/mroot/
  mfenced/mtable/munder/mover/munderover` 等结构，下标中的 `max`/`min` 转为 `\mathrm{max}`
  而非算子，命令后补空格避免 `\cdotS` 粘连。`--check`/`validate_outputs.py` 做三层检查：
  叶节点齐全且顺序一致、`\frac/\sqrt/\begin` 计数相等且上下标不少于源、两条 LaTeX 右侧用相同
  占位变量数值求值是否一致（能抓出优先级错误）。
- **讲得清 · 来源分型**：符号原子由 MathML 结构提取（`V_max`、`K_m`、`E_a`），每个原子必须有
  一行 `symbols.json`：`name`、`unit`（无则 `not_reported`）、`definition.kind` 四型
  （`original_definition`/`context_inference`/`common_knowledge`/`not_defined_in_source`）＋
  可解析 `source_ref` ＋ 逐字 `quote`（或 `basis`）。`symbol_extract.py` 自动用 `V_max↔Vmax↔
  V max↔V_{max}` 变体在原文里找定义片段，减少漏找；引文逐字校验（规范化后仍须匹配，`...`
  分段每段都要匹配）。
- **推得顺 · 可检查推导**：每步有 `statement` + `justification`，`uses` 只能引用本推导假设或
  源公式；`assumptions`（可带原文证据）、`boundary_conditions` 必填；原文没给的推导只能标
  `plausible_unverified`，不得冒充原文结论。没有推导时须写 `derivations_note` 说明原因。
- **算得回 · 确定性核验**：`verify_numbers.py` 把 `expression` 或 LaTeX 转成受限 AST（白名单
  节点/函数，无 `eval` 注入），代入变量复算；`units.py` 用量纲+词头引擎比较 `derived_unit`
  与 `claimed_unit`（m,g,s,mol,K,A,cd 基；L/min/h/N/J/Pa/W/Hz/V/F/Ω/S/bar/eV/Da/rpm/M 等），
  并把 claimed 换算到 derived 单位再比较；差 10 的整数次幂时报告 order-of-magnitude mismatch。
  不匹配作为 `discrepancies` 如实输出（`expected_verdict`、`verified` 与重算不一致会被门禁拒绝）。
- **缺什么说什么**：`FORMULAS_FOUND: 0` 时校验器拒绝任何公式条目、要求 `missing_evidence`
  非空且 `status` 不得为 `ok`；`claims.json` 记录明确报告的指标/条件（`reported`/`derived`/
  `unverifiable`/`not_reported`），未知值写 `null` 不写 0（写 0 会报错）。
- **体验与异常**：标准库实现；PDF 多级提取（pdftotext/PyMuPDF/pdfplumber/pypdf/内置回退），
  DOCX 用 zip+XML；抽取状态、PDF/XML 失败、无公式、无定义、不可计算、超长文档的处置都写在
  `SKILL.md` Step 7 与 `reference/method_notes.md`；`assemble_outputs.py` 拒绝输出二进制文件。
- **生态与复用**：`reference/`（输入契约、schema、方法约定）、`templates/`（5 个可复制 JSON 模板）、
  `examples/`（合成输入 + 完整示例输出，明确标注非正式案例）、`selfcheck.py`（44 项断言，
  含 7 类负例与无公式材料分支）。换论文/换学科不需要改脚本，只改输入与 Agent 写的分析文件。

**文件清单**（37 个文本文件，约 300 KB，无二进制/符号链接）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/skillkit.py` | JSON/文本、PDF/DOCX/XML 抽取、输入发现、契约映射 |
| `scripts/probe_env.py` | 环境探测（工具、模块、resources.yaml） |
| `scripts/discover_input.py` | `case_id`、`output_contract`、材料清单 |
| `scripts/extract_materials.py` | 全部材料 → `[file#bNNNN]` 块 + MathML 公式节点目录 |
| `scripts/mathml_to_latex.py` | MathML→LaTeX + 叶节点/结构计数/语义三项检查 |
| `scripts/symbol_extract.py` | 符号原子 + 定义上下文变体检索 |
| `scripts/units.py` | 单位量纲与词头引擎 |
| `scripts/verify_numbers.py` | 受限 AST 求值 + 数值/单位/数量级核验 |
| `scripts/validate_outputs.py` | 覆盖/结构/符号/推导/数值/claims/状态硬门禁 |
| `scripts/assemble_outputs.py` | 生成全部交付、`result.json`、二进制检查 |
| `scripts/selfcheck.py` | 合成案例端到端自检（正例 + 负例 + 无公式分支） |
| `reference/*.md` | 输入契约、schema 与校验规则、方法约定与误判防护 |
| `templates/*.json` | equations/symbols/derivations/numeric_checks/claims 模板 |
| `examples/` | 合成输入与示例输出（标注示例，非正式答案） |

**最小调用示例（合成，非正式案例）**：`examples/synthetic_case/` 是一篇虚构 XML 论文
（Michaelis–Menten 速率方程 + Arrhenius 速率常数，9 个符号）；`examples/example_output/` 是
`examples/synthetic_case/` 上运行脚本得到的示例输出（`case_id=SELF-EQ-01`），复现：

```bash
python3 scripts/selfcheck.py --work /tmp/eq-selfcheck --examples-dir /tmp/eq-examples
```

## 好效果

**本地可验证的证据（真实执行，合成案例）**：

```bash
PYTHONDONTWRITEBYTECODE=1 python3 outputs/scripts/selfcheck.py --work work
# RESULT: PASS (44/44 checks)
```

- 正例：虚构 XML 中 2 个 MathML 公式被抽取并转换（`v=\frac{V_{\mathrm{max}}\cdot S}{K_{m}+S}`、
  `k=A\exp(-\frac{E_{a}}{RT})`）；9 个符号（`v, V_max, K_m, S, k, A, E_a, R, T`）全部有原文
  定义引文与单位；推导 D1（稳态近似 → Michaelis–Menten）4 步带假设/边界；N1 代入
  Vmax=10、S=3、Km=2 → **6.0 µmol/L/min**（单位量纲一致）；N2 代入 A=1e13、Ea=50 kJ/mol、
  R=8.314、T=298.15 → **≈1.737×10⁴ s⁻¹**；`claims.json` 核对原文报告的
  「10 µmol/L/min, Km=2 mM, 298.15 K」；组装 `status=ok`，`result.json` 含 `case_id` 与全部
  `output_contract` 字段映射，输出目录全部为文本。
- 负例（均被门禁拒绝，证明不是“自己说自己对”）：LaTeX 优先级语义错误（\frac 分子分母括号
  被改）、缺负号（叶节点缺失）、删掉 `K_m` 符号行、错误引文、无法解析的 `source_ref`、
  错误数值声明 9.0（重算 6.0）、单位写成 `mM`（量纲不符）、少覆盖一个公式、无公式材料里
  伪造公式、无公式材料写 `status: ok`、把未知填 0。
- 无公式材料分支：`FORMULAS_FOUND: 0` → 只写 claims（1 条 reported + 1 条 not_reported）、
  `missing_evidence` 两条、`status=partial`；校验通过且组装保留 claim 值。

**与基础 Agent 的对比**：平台会在 3 个固定案例 × 3 次重复上生成基础 Agent 与加载本 Skill 的
对照结果，本提交**不预置分数**，也没有平台运行记录。可验证的增益来自可复跑的门禁与确定性
核验：同一输入下结构/覆盖/引文/数值检查不依赖模型自述；基础 Agent 常见的“只贴一段 LaTeX、
变量表没来源、没写没算”在本流程中会直接导致校验失败，必须补齐后才能产出 `status=ok`。

**可复用的效率提升**：新增一篇同格式论文只需重跑 Step 0–6，跳过 MathML 转换、符号定位、
单位换算等手工劳动；公式覆盖、符号分型、数值核验由一条命令给出 PASS/FAIL 与具体修法。
