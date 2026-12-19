# SUBMISSION — 学术浏览器捕获：交出字段与位置，也保留可复核轨迹

## 好任务

**真实问题**：科研人员的阅读与检索大量发生在浏览器里——出版商详情页、预印本页面、PDF 阅读器、
文献库导出页。要把“当前这篇论文”的信息抓下来、把参考文献收进文献库、把 Figure 2 或 Methods
定位到原文可回跳的位置，看起来只是点几下，实际难点在于：页面里有参考文献列表、Related articles
侧栏、导航/指标区，抓错一块就得到“看起来完整但属于另一篇文献”的条目；PDF 只在可视区渲染时
定位容易漂到相邻段落；跨域 iframe 里的内容根本读不到却容易被当成正文；站点改版/登录过期/付费墙
时程序可能悄悄沿用上一次缓存。

**为什么值得做**：真实科研流程需要三件事——字段能与原文逐项对上（可核验）、位置能回到原文
（可复现）、失败能解释与接管（可信）。现有 Agent 常把“打开页面”做成“总结页面”，不给来源与
定位；或者把参考文献条目/相关推荐当成当前论文。本 Skill 把“当前论文 vs 参考文献/侧栏分区 →
字段级证据与冲突 → 引用收集去重 → 块/页级定位 → 证据硬门禁 → 失败现场与最小权限”固化为
可重复的流程，平台在固定 3 个案例上比较加载/不加载 Skill 的实际结果。

**边界**：不做论文写作/翻译/综述；不替用户登录、不绕过付费墙/验证码/访问控制；不自动修改出版商
页面或提交表单；不做 Crossref/PubMed 联网解析。

## 好作品

**入口**：`SKILL.md`（合法 `name`/`description` frontmatter；适用/不适用、10 条硬规则、运行契约、
Step 0–8 可复制命令、输出字段、异常表、限制）。

**文件清单**（文本文件，无二进制；约 190 KB）：

| 目录 | 内容 |
|---|---|
| `SKILL.md` | 主流程与全部规则 |
| `scripts/probe_env.py` | 环境探测（Python/Playwright/node/pdftotext/pypdf…）；无 Playwright 时给出浏览器工具的降级路径 |
| `scripts/discover_input.py` | `case_id`、`output_contract` 字段、页面/PDF 清单、显式 `targets`/`queries`（不把契约描述当目标） |
| `scripts/extract_docs.py` | PDF（pdftotext→pypdf→fitz→pdfplumber→内置回退）/DOCX/TXT/JSON/CSV → 页/块锚定 `[bNNNN]` |
| `scripts/page_parser.py` | 标准库 HTML 解析：主区选择、zone 标记（main/references/sidebar/nav/footer）、块/标题/图表/表单/iframe/actions/访问信号；DOM 路径与块哈希 |
| `scripts/extract_citation.py` | 当前论文引文（meta > JSON-LD > 主区，冲突保留、参考文献/侧栏候选排除并在 `excluded_candidates` 留痕）；参考文献逐条解析 + DOI/标题+年份去重；RIS/BibTeX；PDF 单文件回退 |
| `scripts/locate_target.py` | 章节/图/表/公式/文本/页定位；打分、候选、HTML↔PDF 同文本合并、`not_found` 不带锚点；锚点+逐字引文+指纹 |
| `scripts/verify_evidence.py` | 硬门禁：锚点可解析、引文逐字在锚块/meta/JSON-LD、字段不来自参考文献区、标题非参考文献条目、已解析字段在 raw 中、去重键唯一、`not_found` 无锚点 |
| `scripts/browser_capture.py` | 可选实时捕获：Python Playwright（Chromium，等待+滚动+frames+截图）；`--snapshot` 记录 `source_snapshot` 路由；无 Playwright 明确退出并给降级说明 |
| `scripts/assemble_outputs.py` | 组装 12 个交付物 + 可选 `extension/`；`result.json` 含 `case_id`、状态映射、`output_contract` 每个字段的落点；合并手工 `operation_log`、生成报告 |
| `scripts/record_op.py` | Agent 手工浏览器步骤追加到操作轨迹（含 refs/截图路径） |
| `scripts/make_mv3.py` | 可选 MV3 扩展：复制模板、校验 manifest（仅 activeTab+scripting+storage、无通配 host）、`node --check` JS、文件哈希 |
| `scripts/selfcheck.py` | 合成案例端到端 39 项自检（含 4 组负例与最小 PDF 回退） |
| `scripts/srclib.py` | 哈希/JSON/文本归一化/逐字包含 |
| `reference/*.md` | 字段字典与排除规则、定位器与证据复核、权限与失败矩阵、站点适配与边界 |
| `templates/*` | `citation.template.json`、`result.template.json`、`mv3/{manifest.json,content.js,background.js,popup.html,popup.js}` |
| `examples/` | 合成出版商页 + case + 真实运行示例输出（**仅示例，非隐藏案例答案**） |

**关键设计（对应评分点）**：

- **当前论文不混入参考文献/侧栏**：主区 `<article>/<main>` 选择 + zone 标记；`collect_blocks` 跳过
  `#references`、`.ref-list`、`related`、`sidebar` 等子树；`extract_citation` 只从 meta/JSON-LD/主区取
  字段，候选与参考文献条目逐字相同的会被排除并记录；校验器再有第二道拒绝。
- **字段级可核验**：每个字段 `{value, source, confidence, evidence{locator, quote, dom_path}}`；
  meta/JSON-LD/主区块/`<title>` 四种定位器；来源冲突保留 `conflicts` 与优先级说明。
- **定位可回跳**：`P1:b0012@0-116` / `S2:p3:b0011@0-410` + 逐字 quote + section + DOM 路径 +
  上下文指纹（prefix/sha1）。同文本的 HTML 与 PDF 副本自动合并避免伪 ambiguous；缺失目标诚实
  `not_found` 并列出可用标题。
- **引用收集**：`raw` 原文 + 尽力解析字段（`parse_confidence`）+ 来源定位；DOI 优先、标题+年份
  兜底去重；重复不删除，写入 `duplicates_merged` 与 `duplicate_sources`；导出 `library_ris.txt`/`library_bib.txt`。
- **过程与权限**：`operation_log.json` 记录捕获路由（快照/实时分开）、页面 `sha256`/URL、步骤、
  状态变化；`permissions.json` 明确最小权限、申请时机、可选 host 权限、跨域 iframe 限制与访问信号；
  `make_mv3.py` 生成最小权限 MV3 扩展，写入冲突保留双方。
- **失败恢复而非伪造**：登录/付费墙/验证码/限流/超时/JS 壳/跨域 iframe/扫描 PDF/坏文件均有
  `failures` + `recovery`（动作 + 人工接管）；空输入/缺页面时 `status=failed` 且不编造字段。
- **可复用**：无站点硬编码、无案例硬编码；输入 schema 不固定时由 `discover_input` 适配，契约字段
  自动映射；仅 Python 标准库，可选外部工具探测；换出版商/预印本/PDF/多页批量即可复用。

**最小调用示例**（合成，非正式案例）：

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/browser_capture.py" --snapshot "$I/publisher.html" --label paper --work "$W"
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/page_parser.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/extract_citation.py" --input "$I" --work "$W"
python3 "$SKILL/scripts/locate_target.py" --work "$W" --from-brief
python3 "$SKILL/scripts/verify_evidence.py" --work "$W"
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

示例输入 `examples/synthetic_case/`、示例输出 `examples/example_output/`（`case_id=SELF-BROWSER-01`，
**仅示例**）；复现自检：`python3 scripts/selfcheck.py --work /tmp/browser-selfcheck`。

## 好效果

**本地真实执行（合成案例，非隐藏/正式案例）**：

- `python3 scripts/selfcheck.py --work /tmp/browser-selfcheck` → **`RESULT: PASS (39/39 checks)`**。
- 合成案例（`publisher.html`）：meta + JSON-LD 给出正确标题/2 位作者/期刊/2024/12(3)/210-224/
  DOI `10.5555/jsyn.2024.001`；正文主区 25 块，**参考文献 5 条被排除出主区**、侧栏干扰标题
  “A Randomized Trial of Blue Light Filters for Insomnia” 未被当作当前论文；参考文献 5 条 → 去重 4 条
  （1 条 DOI 重复合并并留痕）；Figure 2/Table 1/Methods/响应率句子全部命中并给出锚点与逐字引文；
  不存在的 Figure 9 → `not_found` 且无锚点；跨域 iframe 被识别并列入 `blocked_or_restricted`；
  MV3 模板 manifest/JS 校验通过且无通配 host 权限；输出全为文本扩展名。
- 负例（都被门禁拦截）：伪造引文（`verification FAIL`）、把参考文献条目标题当当前论文（拒绝）、
  空输入（`status=failed`、不编造引文）、缺失快照文件（退出码 2、不写假捕获记录）。
- PDF 回退：最小合成 PDF 经内置路由提取出文本/DOI，`Figure 2` 以 `S2:p2:b0003@0-43` 定位，
  证据门禁通过。
- 运行环境：macOS，Python 3.14.6（stdlib only；本机无 Playwright/pypdf/pdftotext，故实时分支按
  “不可用则明确降级”验证；平台运行时可用 browser-automation/PDF 工具）。

**诚实边界**：隐藏的 3 个固定案例、它们的真实页面/PDF 与 rubric 不可见，未在平台运行，**无平台分数**；
未做加载/不加载 Skill 的对照分数（由平台产生）。本机无浏览器依赖，实时捕获的 Playwright 分支未在
本机端到端执行（脚本会探测并在缺失时退出，不假装成功）。静态 HTML 解析看不到 JS 动态渲染/Shadow DOM；
需实时捕获后存入 `work/pages/` 重跑。参考文献解析为尽力而为，出处以 `raw` 为准。
