# 站点适配层与支持范围

## 1. 已内建的页面族（不需要逐站硬编码）

| 页面族 | 识别 | 抓取方式 |
|---|---|---|
| HighWire / Crossref 风格出版商页 | `<meta name="citation_title">`、`citation_author`、`citation_doi` 等 | meta 优先；`page_parser.py` 解析全页；`citation_*` 字段带 meta 定位器 |
| Schema.org 结构化数据 | `<script type="application/ld+json">` 含 `ScholarlyArticle`/`Article` | JSON-LD 字段与 meta 冲突时保留双方，按优先级取值 |
| DC / PRISM / OpenGraph | `dc.title`、`prism.publicationName`、`og:title` | 作为低一级回退 |
| 通用语义 HTML（预印本/机构库/期刊自建页） | `<article>`/`<main>`/`role=main` + `h1`/byline/`Abstract` 标题 | 主区块 + byline 启发式；证据为块锚点 |
| 参考文献列表 | `#references`、`.ref-list`、`section` 标题 `References`/`Bibliography`/`参考文献` | 单独抽取 `li`/段；不进入主区；去重与解析 |
| 浏览器内 PDF | `/input` 下 PDF 或运行时浏览器保存的 PDF | `extract_docs.py` 多级路由（pdftotext→pypdf→fitz→pdfplumber→内置）；页/块锚定 |
| DOCX/TXT/JSON/CSV | 扩展名识别 | zip+XML / 文本 / JSON 展平 / CSV 行 |

## 2. 需要实时捕获的页面

- JS 动态渲染内容（只返回壳 HTML）、懒加载正文/图表、Shadow DOM、Canvas/WebGL 渲染的文章。
- 处理：运行时 browser-automation 工具或 `browser_capture.py`（Python Playwright）打开页面，
  等待网络空闲与滚动触发懒加载，把 `page.content()` 写到 `$W/pages/<label>.html`，再解析。
- 多标签/跨页面：每页存一个 HTML（`pages/`），`page_parser.py` 会为每页生成 `P1,P2,…`；
  `extract_citation.py` 只对文章型页面生成引文记录，`citations.json` 保存全部。
- 跨域 iframe：`browser_capture.py` 通过 Playwright 可读 frame 内容并另存
  `pages/<label>.frameN.html`，但扩展内容脚本不能从顶层读跨域 frame；`permissions.json` 记录
  `extension_can_read_parent=false`，主字段不并入，需要时申请该源权限。

## 3. 站点改版/选择器失效

- 不使用站点专属 CSS 选择器作为唯一依据；字段来源分层（meta → JSON-LD → 主区 → 文本），
  任一层变化仍可能恢复；所有层失败则 `not_found`/`partial`，不沿用缓存。
- 高亮/滚动用 `dom_path`（`tag#id` 或 `tag:nth-of-type(k)`）加文本指纹；改版后路径失效时用
  `quote` + `context_fingerprint` 重新查找，并比较页面 `sha256`。

## 4. 明确不支持

- 需要登录/付费/验证码才能访问的正文（停止并报告，不绕过）。
- 扫描件 PDF 无文本层且运行时无 OCR 工具（标 `unreadable`）。
- 纯图片/Canvas 正文、复杂公式渲染为图片（公式定位只到文本块 `(N)` 或 `Eq. N`）。
- 自动修改出版商页面/提交表单/投稿系统写入（本 Skill 只读；多步操作由运行时浏览器工具完成并记录）。
- 不在 `page_parser.py` 中执行 JavaScript；不联网请求 Crossref/PubMed/DOI 解析。

## 5. 扩展模板（MV3）

`make_mv3.py` 从 `templates/mv3/` 复制：

| 文件 | 作用 |
|---|---|
| `manifest.json` | MV3；权限仅 `activeTab`、`scripting`、`storage`；popup 入口 |
| `content.js` | 用户触发后注入：meta/JSON-LD/主区抽取 + 参考文献单独收集 + 跨域 iframe 标记 |
| `popup.html` / `popup.js` | 「Capture current paper」/「Save to library」；失败时显示原因 |
| `background.js` | service worker：`chrome.storage.local` 写入；重复 key 保留冲突标记，不覆盖 |

加载：`chrome://extensions` → 开发者模式 → Load unpacked → 选 `$W/extension`；或以
`chromium --load-extension=$W/extension` 启动。扩展是可选路径：hidden case 不要求扩展时，
直接快照/实时捕获 → 脚本即可。
