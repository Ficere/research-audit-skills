---
name: academic-browser-capture
description: 在出版商详情页、预印本页面或浏览器中的 PDF 上完成受控的科研信息捕获：区分“当前论文”与参考文献列表/相关推荐/侧栏，抽取规范引文（标题、作者、期刊、年卷期页、DOI、摘要）并逐字段给出逐字证据与冲突来源；收集参考文献条目、按 DOI/标题+年份去重并写出 RIS/BibTeX；按章节、图表编号、公式或文本指纹定位到可复核锚点（块/字符区间/DOM 路径/上下文指纹）；记录页面路由、页面版本、操作轨迹、最小权限、跨域 iframe/登录墙/改版/超时等失败与恢复；输出带 case_id 与全部 output_contract 字段的 result.json。适用于「把这个出版商页面/PDF里的论文信息抓下来」「把参考文献收进文献库」「把 Figure 2 / Methods / 某句话定位到原文可回跳的位置」「浏览器科研流程的受控操作与失败记录」等请求。
---

# 学术浏览器捕获：交出字段与位置，也保留可复核轨迹

把“在别人的页面上读论文、收引用、做定位”变成**受控、可复核、诚实失败**的流程：
当前论文只从 publisher meta / schema.org JSON-LD / 正文主区取字段，**参考文献列表、
Related articles 侧栏、导航/页脚/指标区不是当前论文**；每个字段与定位都带来源与逐字证据；
页面读不到（登录、付费墙、跨域 iframe、扫描件、选择器失效）时停下来说明原因，不用缓存或旧版本冒充。

## 何时使用

- 「把这个出版商页面/预印本页面/PDF 的标题、作者、期刊、年卷期页、DOI、摘要抓下来」
- 「把参考文献列表收进文献库 / 去重 / 导出 RIS 或 BibTeX」
- 「定位 Figure 2 / Table 1 / Methods / 某句话 / 公式，并给出能回到原文的锚点」
- 「在浏览器里做多步科研操作（检索页 → 详情页 → 文献库），保留操作轨迹与失败现场」
- 「检查站点权限、跨域 iframe、登录过期、页面改版时还能不能拿到可靠结果」

**不适用**：论文写作/翻译/综述；不做与页面/文档无关的领域知识补充；不替用户登录、不绕过付费墙/
验证码/访问控制；不改动出版商页面内容；不联网抓取（脚本不发网络请求；实时页面由运行时浏览器工具打开）。
收到上述请求时说明不在范围，不硬做。

## 不可违反的规则

1. **当前论文 ≠ 参考文献条目**：标题/作者等字段只从 `meta[citation_*]`、schema.org JSON-LD、
   `<main>/<article>` 主区（h1/byline）取；从 `#references`、`.ref-list`、`.related*`、`aside`、
   `nav`、`footer`、metrics 区来的候选一律排除，并在 `title_checks.excluded_candidates` 留痕。
2. **每个字段带证据**：值必须附 `source`（如 `meta[citation_title]`、`jsonld[0].headline`、
   `h1@b0001`、PDF 块）与 `evidence.locator` + 逐字 `quote`；来源冲突时保留 `conflicts` 并说明优先级
   （publisher meta > JSON-LD > 正文主区）。没有来源的字段不写、不补默认值。
3. **不编造缺失**：页面没有的作者/年份/DOI/页码就留空，并写入 `uncertainties` / `run_notes`；
   不把侧栏相关文章、参考文献列表、搜索结果或缓存当成当前论文的字段。
4. **定位必须有锚点**：章节/图表/公式/文本目标要给出 `anchor`（如 `P1:b0012@0-116` 或
   `S2:p3:b0011@0-410`）、逐字 `quote`、`section`、`dom_path`（HTML）、上下文指纹；找不到就
   `status=not_found` 且**不带 best/anchor**，不得编造位置。
5. **引用收集保留原文**：参考文献条目保留 `raw` 原文与定位器；解析出的字段标 `parse_confidence`，
   不把猜测当事实；按 DOI（优先）或 标题+年份去重，合并记录写入 `duplicates_merged`，不静默丢弃。
6. **页面版本可追溯**：每个页面记录 `sha256`、捕获路由（`source_snapshot` 与 `live_browser` 分开）、
   URL/canonical、浏览器版本（实时捕获时）；操作轨迹写 `operation_log.json`。
7. **权限最小化**：浏览器扩展只用 `activeTab` + `scripting` + `storage`，在用户触发时申请；
   不申请 `<all_urls>`/`cookies`/`webRequest`/`history`；跨域 iframe 需该源 host 权限或标为不可读。
8. **读不到就失败**：登录墙、付费墙、403/429/504、验证码、JS 必需、跨域 iframe、PDF 无文本层、
   扫描件无 OCR、解析异常，都要写入 `failures` 与 `recovery`，给出降级/人工接管路径，状态降级为
   `partial`/`failed`，不声称“已核对”。
9. **不预置答案**：3 个固定案例各自从真实输入运行；示例只作接口演示（`SELF-BROWSER-01`），
   不是任何正式案例的答案。
10. **只交 `/app/output`**：`result.json` 必含 `case_id` 与 `output_contract` 每个字段；文本资源
    ≤50 文件、单文件 ≤500KB、总计 ≤2MB；脚本只用 Python 3 标准库（可选探测外部工具）。

## 运行契约

| 项 | 约定 |
|---|---|
| Skill 目录 | `/skills/weekly-skill`（`SKILL.md`、`scripts/`、`reference/`、`templates/`、`examples/`） |
| 输入 | `/input/case.json`、`/input/task.md`；页面快照（HTML/HTM）、PDF、DOCX、TXT、JSON、CSV 等；case.json 可能含 `output_contract`、`targets`/`locate`/`queries`、`url`、`permissions`、`workflow` |
| 工作目录 | `/app/work`（中间产物：`brief.json`、`environment.json`、`sources.json`、`materials.txt`、`pages.json`、`citation.json`、`references.json`、`locators.json`、`validation.json`、`capture_*.json`、`extension/`） |
| 输出目录 | `/app/output` |
| 预算 | 64 次模型请求、900 秒、每次 16384 token；先出可交付结果再迭代 |
| 资源限制 | 文本资源 ≤50 文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；脚本仅 Python 3 标准库；PDF 优先 `pdftotext`/`pypdf`/`fitz`/`pdfplumber`，缺失时内置回退；DOCX 用 zip+XML |
| 实时浏览器 | 运行时提供 browser-automation 工具时用它打开页面；脚本 `browser_capture.py` 在装有 Python Playwright 时可直接捕获 Chromium 页面；两条路径都要把 HTML 存到 `$W/pages/` 并记录路由 |
| 输出 | `result.json`、`citation.json`、`citations.json`、`references.json`、`locators.json`、`evidence.json`、`operation_log.json`、`permissions.json`、`capture_report.md`、`run_notes.json`、`library_ris.txt`、`library_bib.txt`（可选 `extension/`） |
| 状态 | `ok`（已捕获并产出引文/定位/引用，证据门禁通过）｜`partial`（页面/材料缺失或部分目标未命中、门禁有警告）｜`failed`（无可读页面/文档，未编造引文）。若 `output_contract.status` 声明枚举（如 `answered|partial|insufficient_evidence|input_error`），自动映射到该枚举 |

## 工作流（按顺序执行，命令可直接复制）

```bash
SKILL=/skills/weekly-skill; W=/app/work; O=/app/output; I=/input
mkdir -p "$W" "$O"
```

### Step 0 — 环境与输入侦察（1–2 步）

```bash
python3 "$SKILL/scripts/probe_env.py" --work "$W"
python3 "$SKILL/scripts/discover_input.py" --input "$I" --work "$W"
```

- 记下 `PYTHON`、`BROWSER.usable`、`TOOLS`（`pdftotext`/`node`…）、`CASE_ID`、`CONTRACT_KEYS`、
  `TARGETS`、`requires_extension`。
- **完整读 `$I/task.md`**（每题的任务重点、目标定位、是否要求扩展/多步操作往往写在这里）。
- 如果 `task.md` 里的目标不在 `TARGETS` 里，稍后用 `locate_target.py --target ...` 显式补上。

### Step 1 — 捕获页面（快照 / 实时二选一，路由必须留痕）

**A. case 提供 HTML 快照**（常见；`FILES` 里有 `page_snapshot`）：直接作为当前页面，无需联网。

```bash
python3 "$SKILL/scripts/browser_capture.py" --snapshot "$I/<snapshot>.html" --label paper --work "$W"
```

**B. 需要打开实时页面/多步操作**：

1. 若运行时提供 browser-automation / 浏览器工具：打开 URL，等页面稳定（必要时滚动触发懒加载），
   把当前 DOM 的 `outerHTML` 存成 `$W/pages/<label>.html`；对跨域 iframe 记下它的 src 与是否可读。
   每做一步用 `record_op.py` 记轨迹（含 URL、状态、截图/文本路径、失败现场）。
2. 若环境装有 Python Playwright（`probe_env.py` 的 `browser.usable=true`）：

```bash
python3 "$SKILL/scripts/browser_capture.py" --url "https://publisher.example/article/123" \
  --label paper --work "$W" --scroll 3
```

3. 两者都不可用：**不要声称访问过页面**。在 `operation_log.json` 记 `capture_blocked`，状态置
   `partial/failed`，写明需要人工保存 DOM 或授权后重跑。

`browser_capture.py` 输出 `$W/capture_<label>.json`（`route`、HTTP 状态、`sha256`、frames、signals）。
**源快照（source_snapshot）与实时出版商（live_browser）分开记录，不能互相冒充。**

### Step 2 — 抽取文档文本（PDF/DOCX/TXT/JSON/CSV）

```bash
python3 "$SKILL/scripts/extract_docs.py" --input "$I" --work "$W"
```

- 产出 `$W/sources.json`（每文件 `sha256`、路由、页/块 `[bNNNN]`）与 `$W/materials.txt` 可读全文。
- 记下 `ERRORS`（扫描件/加密 PDF/不支持的格式）——它们进入 `failures`，不静默跳过。
- HTML 页面由 Step 3 的 `page_parser.py` 处理；`extract_docs.py` 只是把 HTML 转成文本备查。

### Step 3 — 页面结构解析（zone + 块 + 元数据 + 内容清单）

```bash
python3 "$SKILL/scripts/page_parser.py" --input "$I" --work "$W"
```

**先读 `$W/page_index.json`**，再按需读 `$W/pages.json`：

- `main_tag`/`main_chars`/`blocks`：主内容区与块数；`main` 选错（正文在无标记容器）时看
  `blocks`/`main_dom_path` 判断，必要时用实时浏览器或人工核对。
- `references`：参考文献条目（正文里已排除）；`reference_containers`：识别依据。
- `figures`/`tables`：图表标签与 caption；`forms`：表单字段/按钮（多步操作）；
  `iframes`：同源/跨域；`signals`：登录墙/付费墙/验证码/403/429/504/JS 必需。
- 每个块有 `block_id`、`section`、`dom_path`、`text_sha1`；这些是定位与证据的锚。

### Step 4 — 当前论文引文 + 参考文献收集

```bash
python3 "$SKILL/scripts/extract_citation.py" --input "$I" --work "$W"
```

读 `$W/citation.json`、`$W/references.json`、`$W/library_ris.txt`，核对：

- `title.value` 是否为当前论文（不是侧栏/参考文献里的标题）；`title_checks.excluded_candidates`
  是否记录了被排除的候选；`authors` 是否完整（多个 `citation_author` 聚合）；
- `doi.value` + `checks`（语法/校验位）；`journal/year/volume/issue/pages` 的来源与冲突；
- 参考文献 `n_raw → n_deduped`、`duplicates_merged`、每条 `raw` 与 `parse_confidence`。
- 若 `citation.json` 缺失/为空但页面明显是论文：检查 `$W/page_index.json` 的 `signals`、`main_tag`、
  以及 `materials.txt`，必要时用运行时浏览器/PDF 工具重新捕获后重跑 Step 3–4。**不要手填字段。**

### Step 5 — 定位目标（章节/图/表/公式/文本）

case.json 的 `targets`/`locate`/`queries` 已自动进入 `brief.json`：

```bash
python3 "$SKILL/scripts/locate_target.py" --work "$W" --from-brief
# task.md 里额外要求的目标（可多次）：
python3 "$SKILL/scripts/locate_target.py" --work "$W" --target "Discussion" --kind section
python3 "$SKILL/scripts/locate_target.py" --work "$W" --target "Table 2" --kind table
python3 "$SKILL/scripts/locate_target.py" --work "$W" --target "we observed a 2.3-fold increase" --kind text
python3 "$SKILL/scripts/locate_target.py" --work "$W" --target "Equation 3" --kind formula
python3 "$SKILL/scripts/locate_target.py" --work "$W" --target "page 4" --kind page
```

- `matched`：`best.anchor` + `quote` + `section` + `dom_path` + `context_fingerprint`；
  `ambiguous`：多个近等候选，保留候选并说明需确认；`not_found`：无 `best`，附 `available_headings`。
- 锚点格式：HTML `P1:b0012@0-116`；PDF `S2:p3:b0011@0-410`；参考文献 `P1:ref#3`；
  meta/JSON-LD `P1:meta[citation_title]`、`P1:jsonld#0$.headline`。
- 需要“跳转/高亮”时，把 `dom_path` + `anchor` 交给浏览器工具（`scrollIntoView` / 查找文本），
  并记录操作；缩放/重开后用同一锚点 + 指纹复核。

### Step 6 — 硬门禁（证据与定位）

```bash
python3 "$SKILL/scripts/verify_evidence.py" --work "$W"
```

- `PASS` 才能往下；`FAIL` 必须回到 Step 3–5 修正（引文不在锚块内、字段证据指向参考文献区、
  术语/DOI 非法、引用条目不逐字、`not_found` 却带锚点等都会被拦截）。
- 校验只保证“证据/定位可复核”，**不替代读原文判断科学正确性**。

### Step 7 — 可选：生成 Manifest V3 扩展

当 case 明确要求浏览器插件/扩展（`requires_extension=true` 或 task.md 要求 MV3）：

```bash
python3 "$SKILL/scripts/make_mv3.py" --work "$W"
```

- 产出 `$W/extension/`（`manifest.json`、`content.js`、`background.js`、`popup.html`、`popup.js`）
  与 `$W/extension.json`（权限审计/JS 语法检查/文件哈希）。
- 用运行时 Chromium 以 `--load-extension=$W/extension` 加载（或 `chrome://extensions` → Load unpacked），
  打开页面 → 点击 Capture → 导出/交给脚本；把操作与结果用 `record_op.py` 记录。
- 扩展只申请 `activeTab` + `scripting` + `storage`；不写 `<all_urls>`；冲突写入时保留双方并记冲突。

### Step 8 — 组装交付

```bash
python3 "$SKILL/scripts/assemble_outputs.py" --input "$I" --work "$W" --output "$O"
```

- 生成 `$O/result.json`（含 `case_id`、`status`、全部 `output_contract` 字段与 `contract_field_map`）、
  所有报告/JSON/RIS/BibTeX；`results` 中 `case_id` 来自 `case.json`（缺失时由 `task.md` 哈希派生并注明）。
- 浏览器/多步操作若由 Agent 手工完成，用 `record_op.py` 补 `operation_log.json`；`assemble` 会合并。
- 查看 `$O/capture_report.md` 与 `$O/run_notes.json`，确认 `failures`/`limitations` 写清、`status` 未拔高。

## 输出契约（关键字段）

`result.json`：

| 字段 | 含义 |
|---|---|
| `case_id`、`status`、`summary` | 输入标识、诚实状态、计数摘要 |
| `primary_citation`/`citation` | 当前论文记录：每个字段 `{value, source, confidence, evidence{locator, quote, dom_path}}` + `conflicts` |
| `references` | `{n_raw, n_deduped, n_duplicates_merged, entries[], duplicates_merged[]}` |
| `locators` | `{queries[{target, kind, status, best, candidates, note}], counts}` |
| `operations` | 操作轨迹：捕获路由、页面版本（sha256）、解析/抽取/定位/校验步骤 |
| `permissions` | 最小权限、申请时机、可选 host 权限、跨域 iframe、访问信号 |
| `failures` / `recovery` / `uncertainties` / `limitations` | 失败现场、降级与人工接管、未确认项 |
| `evidence` | 逐字证据与定位器（同时写 `evidence.json`） |
| `files`/`deliverables` | 产物清单与说明 |
| `output_contract`/`contract_field_map` | 原契约与每个契约字段的落点 |

**状态判定**：有引文且门禁通过、无页面解析失败 → `ok`；部分目标未命中/有访问阻塞/仅 PDF 回退低置信/
有字段缺失 → `partial`；无任何可读页面或文档且未编造 → `failed`（按契约枚举映射）。

## 异常与降级（必须写进 failures/recovery）

| 情况 | 识别 | 处置 |
|---|---|---|
| 登录过期/登录墙 | `signals.login_wall`、跳转登录页 | 停止，写清 URL/状态；请求用户登录后重跑；**不使用旧缓存字段** |
| 付费墙/权限不足 | `signals.paywall` / `forbidden` | 停止并报告；仅摘要可用时只写摘要字段并标 `partial` |
| 跨域 iframe | `iframes[].same_origin_likely=false` | 不把 frame 内容并入当前论文；记录 src 与不可读；需要时申请该源 host 权限 |
| 验证码/限流/超时 | `captcha`/`rate_limited`/`timeout` | 记录现场；退避重试一次；仍失败则人工接管 |
| 页面改版/选择器失效 | 目标字段为空但页面可读 | 不沿用旧缓存；用 `materials.txt`/实时 DOM 重查；报 `partial` + 缺失字段 |
| 扫描 PDF 无文本层 | `sources[].route=failed` + errors | 优先运行时 OCR/PDF 工具；无工具则标 `unreadable`，不生成字段 |
| 文件损坏/权限不足 | 读取异常/空文件 | 记 `failures`，继续处理其他文件，不覆盖原件 |
| 文献库写冲突/重复 | 参考文献 DOI 重复/同名不同版本 | 按 DOI → 标题+年份去重；冲突保留 `duplicates_merged` 与 `raw` 双方，不删原件 |
| 文献库导入冲突 | 扩展 `background.js` 发现 key 已存在 | 保留已有 + 新记录并写 `conflict_with`，不静默覆盖 |

## 限制（诚实边界）

- 静态 HTML 看不到 JS 动态渲染与 Shadow DOM；这类页面必须实时捕获（运行时浏览器工具或 Playwright）
  后把 DOM 存进 `$W/pages/` 再解析。
- 启发式主区选择在无 `<article>/<main>` 标记的页面上可能选错；以 `page_index.json` 的
  `main_tag/main_chars` 与 `citation.title_checks` 判断，结合人工/浏览器核对。
- 参考文献结构化解析是尽力而为（`parse_confidence` 标注），出处永远保留 `raw` + 定位器。
- 不联网做 Crossref/PubMed/DOI 解析；DOI 仅语法与数字后缀 mod-11 校验（`checks`）。
- 不提交加载/不加载 Skill 的对照分数；对照由平台在隐藏案例上产生。

## 参考与示例

- `reference/field_dictionary.md`、`reference/locator_and_evidence.md`、
  `reference/permissions_and_failures.md`、`reference/site_adapters.md`
- `templates/citation.template.json`、`templates/result.template.json`、`templates/mv3/*`
- 合成示例：`examples/synthetic_case/`（`publisher.html` + `case.json` + `task.md`）、
  `examples/example_output/`（由 `selfcheck.py` 真实运行生成，**仅是示例**）
- 自检：`python3 scripts/selfcheck.py --work /tmp/browser-selfcheck`（39 项，含 4 组负例与 PDF 回退）
