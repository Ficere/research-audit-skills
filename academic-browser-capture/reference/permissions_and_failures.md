# 权限、阻塞与失败恢复

## 1. 最小权限集（MV3 模板与运行契约）

| 权限 | 为什么需要 | 何时申请 |
|---|---|---|
| `activeTab` | 用户点击时读取当前标签页 | 用户触发捕获时（不在安装时） |
| `scripting` | 向当前标签页注入抽取脚本 | 用户触发时 |
| `storage` | 保存已收集引文/参考文献与冲突记录 | 首次写入文献库时 |
| 可选 `host_permissions` | 只有确实要抓取 PDF 或跨域 iframe 时，按域名最小授予 | 用户确认后（`optional_host_permissions`） |

**不申请**：`<all_urls>`、`*://*/*`、`cookies`、`webRequest`、`history`、`tabs`（activeTab 足够）、
`downloads`（除非用户要求导出 PDF）。`permissions.json` 记录“申请了什么/为什么/何时”，以及
case 里声明的权限（若超出最小集，说明哪些非必需）。

## 2. 访问阻塞的识别（`signals`）

| 信号 | 正则线索 | 典型来源 |
|---|---|---|
| `login_wall` | sign in/log in…to continue/to view/required/access | 登录跳转页、机构认证 |
| `paywall` | purchase pdf / rent this article / subscribe to read / access through your institution | 出版商付费页 |
| `captcha` | captcha / verify you are human / cloudflare / are you a robot | Cloudflare/验证页 |
| `forbidden` | 403 forbidden / access denied / not authorized | 站点拒绝/权限不足 |
| `rate_limited` | 429 / too many requests / rate limit exceeded | 限流 |
| `timeout` | 504 / request timed out | 超时 |
| `js_required` | enable javascript / javascript is required | JS 壳页面 |

这些信号命中时：**不解析出“看起来完整”的字段**；在 `result.json.failures` 记录页面与匹配片段，
`recovery` 写明动作与人工接管方式，`status` 降为 `partial/failed`。

## 3. 失败矩阵

| 失败 | 检测点 | 立即处置 | 人工接管 |
|---|---|---|---|
| 登录过期 | `signals.login_wall`、最终 URL 为登录页 | 停止；不使用任何上次缓存字段；记录 URL/时间 | 用户登录后重跑 Step 1/3 |
| 付费墙 | `signals.paywall` | 只用摘要区（若页面给出）并标 `partial`；正文目标 `not_found` | 机构订阅或 PDF 授权 |
| 跨域 iframe | `iframes[].same_origin_likely=false` | 不并入主字段；记录 src/标题/不可读 | 申请该源 host 权限或用户提供内容 |
| 验证码 | `signals.captcha` | 暂停；记录现场；不重试绕过 | 用户完成验证后重新捕获 |
| 403/429/504 | `signals.*`、HTTP 状态 | 退避后最多重试 1 次 | 稍后重跑或换镜像/快照 |
| JS 必需/动态渲染 | `signals.js_required`、主区块极少 | 用运行时浏览器渲染后保存 DOM；否则 `partial` | 用户保存渲染后的 HTML |
| 选择器失效/改版 | 目标字段为空但页面可读、DOM 路径不存在 | 不沿用旧缓存；在 `materials.txt`/实时 DOM 重查 | 人工核对字段位置 |
| PDF 无文本层/扫描件 | `route=failed` + errors | 运行时 OCR/渲染工具；无工具则 `unreadable` | 提供文本层 PDF/OCR 结果 |
| 加密 PDF | 提取异常/空文本 | 记录；不伪造内容 | 用户解密后重跑 |
| 文件损坏/无权限 | 读取异常/空文件 | 记录并跳过该文件，继续其他文件 | 用户修复后重跑 |
| 文献库写冲突 | DOI/标题+年份重复、扩展 key 已存在 | 保留双方，`duplicates_merged` / `conflict_with` | 用户决定保留版本 |
| 重复条目 | 参考文献 DOI 相同 | 合并 provenance，保留一条为主 | — |
| 超时/无网络（实时） | 捕获报错 | 记录 `capture_blocked`；不声称已访问 | 用户保存快照后重跑 |

## 4. 操作轨迹（`operation_log.json`）

- `routes`：`source_snapshot`（`/input` 快照）或 `live_browser`（实时捕获）；二者分开。
- `page_versions[]`：`page_id`、`label`、`sha256`、`path`、`canonical`。
- `steps[]`：`step`、`action`、`status`、`detail`、`timestamp`；捕获记录 URL/HTTP 状态/浏览器版本/
  frame 列表；定位记录目标/锚点/分数；门禁记录通过/违规数；手工操作由 `record_op.py` 追加。
- `state_changes[]`：例如 `no_citation → citation_extracted`，附证据文件名。
- 不写假时间/假浏览器版本：捕获不可用时只写 `capture_blocked` 与原因。

## 5. 文献库增量同步（扩展/脚本）

- 去重键：DOI（小写）优先，否则 标题归一 + 年份。
- 已存在同一 key：
  - 元数据相同 → 视为重复下载；合并 provenance，不重复写入；
  - 元数据不同（标题/作者/期刊冲突）→ 保留旧记录 + 新记录，写 `conflict_with` / `title_conflict`，
    不静默覆盖；由用户决定。
- 导入导出用 `library_ris.txt` / `library_bib.txt`（文本，可 diff、可回滚）；原始 `raw` 始终保留。
