# 定位器、锚点与证据复核

## 1. 块锚定

解析器把页面主区切成块（`b0001`…），每块记录：`text`、`tag`、`section`（最近的标题）、
`dom_path`（`html > body > main > article > section#methods > p:nth-of-type(3)`）、`text_sha1`。
PDF/DOCX 由 `extract_docs.py` 切成页 + 块（`[bNNNN]`），保留页号。

## 2. 锚点格式

| 类型 | 格式 | 示例 |
|---|---|---|
| HTML 块 | `P<页序>:b<块号>@<start>-<end>` | `P1:b0012@0-116` |
| PDF 块 | `S<源序>:p<页号>:b<块号>@<start>-<end>` | `S2:p3:b0011@0-410` |
| 参考文献条目 | `P<页序>:ref#<序号>` | `P1:ref#3` |
| meta | `P<页序>:meta[<key>]` | `P1:meta[citation_title]` |
| JSON-LD | `P<页序>:jsonld#<序号><JSON路径>` | `P1:jsonld#0$.headline` |
| `<title>` | `P<页序>:title` | `P1:title` |

`@start-end` 是块内字符区间（按归一化后的块文本计）；`quote` 是该区间（或匹配片段）的逐字文本。
校验器按“归一化空白/大小写/破折号”比较，但禁止改词。

## 3. 目标类型与打分

| `kind` | 触发示例 | 命中规则 | 分数 |
|---|---|---|---|
| `figure` | `Figure 2`, `Fig. 2`, `Scheme 1` | caption/段落以 `Figure 2.` 等开头且编号一致；编号不一致直接 0 | 96 + 主区 4 |
| `table` | `Table 1` | caption/段落以 `Table 1.` 开头且编号一致 | 96 + 主区 4 |
| `section` | `Methods`, `2. Methods`, `Discussion` | 标题块精确/包含；PDF 块以 `2. Methods` 开头 | 95（标题）/85（PDF） |
| `formula` | `Equation 3`, `Eq. 3` | 块中出现 `(3)` 或 `Eq. 3` | 80 |
| `text` | 任意 ≥12 字的文本指纹 | 归一化后逐字包含；较短短语/词覆盖作为低分 | 88/62/40 |
| `page` | `page 4` | 该页第一个块 | 70 |

- 主区块 +4，参考文献/侧栏 −8；`kind` 未指定时自动识别。
- 相同文本的不同来源（同一论文的 HTML 与 PDF）会合并，优先 HTML，避免虚假 `ambiguous`。
- `status=ambiguous`：第二个不同文本候选与最佳分差 ≤5；保留前 6 个候选供确认。
- `status=not_found`：最佳分 < 30；**不返回 `best`/`anchor`**，附 `available_headings` 建议。

## 4. 重新打开/缩放后的可复现

每个候选带：

```json
"context_fingerprint": {"prefix": "Figure 2. Sleep onset latency ...", "sha1": "9bd7447de14583c2",
                        "tokens": 16, "chars": 116},
"reopen_check": {"anchor": "...", "quote": "...", "fingerprint": {...}}
```

重新打开同一页面/PDF 后：

1. 用 `dom_path` 找元素（HTML）或用页/块查找；
2. 比对 `quote` 是否仍出现、`context_fingerprint.sha1` 是否一致；
3. 不一致 → 页面版本变了（`sha256` 不同）或元素被改版；报告漂移，**不要把旧锚点当仍有效**。

滚动/分页渲染下的 PDF 定位依赖页号 + 块号 + 页内文本，所以缩放、换设备后不会漂移到相邻段落；
若 PDF 重新生成导致分页变化，应重新提取并比较 `sha256`。

## 5. 硬门禁（`verify_evidence.py`）

会拒绝：

- 引文字段的 `evidence.quote` 不在其 `locator` 指向的块/meta/JSON-LD 中；
- 当前论文的字段证据指向参考文献区；
- 标题与任一参考文献条目逐字相同（被当成当前论文）；
- 段落级定位的 `quote` 不在锚定块内、`not_found` 却带 `best`/锚点；
- DOI 语法非法；参考文献条目的 `raw` 不在页面参考文献列表中，或已解析字段不在 `raw` 中；
- `dedupe_id` 不唯一。

不会拒绝：字段缺失（写入告警）、外部工具/OCR 生成的文本位置（只要求 quote 存在于提取块）。

## 6. 建议的阅读顺序

1. `output/page_index.json`（哪页是文章、有没有阻塞信号）
2. `work/citation.json` + `work/references.json`
3. `work/locators.json`
4. `output/evidence.json` 的 `verification`
5. `output/capture_report.md` 的失败/权限/限制
