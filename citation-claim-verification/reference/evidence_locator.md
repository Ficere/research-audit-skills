# 证据定位与引文核对

## 定位串格式

`S<source_id>:p<page>:b<block_id>`，如 `S2:p3:b0014`。也可省略页码写 `S2:b0014`。
- `source_id`：`sources.json` 中的 `S1…Sn`。
- `page`：抽取后的页码（1 起；无分页的文件为 1）。
- `block_id`：抽取器生成的 `b0001…`，全局唯一。

`claim_location` 与每条 `evidence` 都必须有定位串（或 `source_id` + `page` + `block_id`，
两者等价）。`external_source` 证据用 `{"external_source": {"kind", "url", "accessed", "snapshot"}}`，
不计入本地证据；只靠外部证据的条目必须 `status=needs_review`。

## 逐字引文规则

- `quote` 必须在对应块中**逐字出现**。校验时忽略空白、大小写与常见引号/破折号变体，
  但**不改词、不拼接、不翻译**。
- 建议长度 12–160 字符；摘录最能定案的句子或子句。
- 数字类引文保留原格式（`p = 0.04`、`18%`、`n = 108`）。
- 跨段的主张拆成多条 finding，或选一句最能代表的；不要用 `...` 连接两段。

## 用 `locate.py` 找位置

```bash
python3 "$SKILL/scripts/locate.py" --sources "$W/sources.json" \
  --search "Our results show that sleep deprivation causes"      # 逐字短语
python3 "$SKILL/scripts/locate.py" --sources "$W/sources.json" \
  --grep "p\s*=\s*0\.0[0-9]" --limit 30                          # 正则线索（数字/年份/DOI）
python3 "$SKILL/scripts/locate.py" --sources "$W/sources.json" \
  --block S2:p1:b0005                                            # 展开某块全文
python3 "$SKILL/scripts/locate.py" --sources "$W/sources.json" \
  --locator S2:p1:b0005 --quote "Our results show"               # 提交前核对引文
```

`--search` 找不到时：缩短到 3–6 个词、检查连字符/引号、改用 `--grep`，或确认是否在别的
来源文件里。仍找不到就说明这句话不在输入材料中——不要把它写进 quote。

## 材料中的 HTML / PDF / JSON

- PDF 按页切块；扫描 PDF 抽不到文字时脚本会记录错误，Agent 应按 `SKILL.md` 的降级路径
  处理（用运行时 OCR/PDF 工具另存文本后重新抽取），并在 `limits` 中说明。
- JSON/CSV 会展开为 `path: value` 行，引文按展开后的文本摘录；定位串仍指向块。
- 图片/未知二进制只登记哈希，不能当文本证据；需要图像内容时用运行时图像/OCR 工具，
  并在 `why` 中说明依据（例如图注或表格截图）。

## 外部来源（离线注意）

本 Skill 默认不联网。只有在运行时明确提供网络/浏览器工具时才填写 `external_source`，
且要记录 `url`、`kind`、`accessed`、`snapshot`（标题/版本/日期）。离线时：

- 撤稿/更正/版本差异 → `needs_review`，在 `suggestion` 写清要查哪个库、看哪些标识。
- 不要写出「经核查该文已撤稿」这类未实际核查的结论。
- 不要编造 DOI/URL；只能抄输入材料里出现的。
