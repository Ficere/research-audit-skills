# 发布前检查清单（对照评分维度）

## 实际效果（40）

- [ ] 交付的是**完整可编辑稿件**，不是建议/提纲/片段；按给定读者、体裁、篇幅写成。
- [ ] 以 `deliverable.md` 为准通读：标题—开头—主体—限定—（必要）备注，可直接使用。
- [ ] 每个 KEEP 论断在稿中能对应到源句（看 `evidence_map.json`），**意思一致**而非仅数字一致。
- [ ] 所有 KEEP 数字带单位、比较对象、时间点；`preserved_facts.json` 的 `missing=0`。
- [ ] 引用编号/作者年份、Figure/Table 编号原样保留。
- [ ] 限定条件（体外/动物/患者/单中心/观察性/时长/人群）都在稿中，且贴着相应结论。
- [ ] 源文的 hedging/相关语气保留；稿中没有源文不支持的因果/绝对断言。
- [ ] 缩写首次展开；同一概念全文一个说法；目标读者读不懂的行话已解释或不用。
- [ ] `change_log.md` 有逐句 keep/compress/drop + 理由 + 稿段→源段 + 待确认项。
- [ ] 人工确认项：读者/体裁/篇幅假设、源文冲突、缺单位、可疑表述都已列出。

## 使用增益（25）

- [ ] 同源文/同读者/同篇幅下，稿件比"直接改写"少了数字漂移、强度升级、术语不一致（对照 `fidelity_report`）。
- [ ] 人工编辑成本下降：`evidence_map` 与 `change_log` 让复核者按定位符抽查，不需重读全文比对。
- [ ] 结果可复跑：重跑脚本得到相同 `preserved_facts`/`change_log`/`evidence_map`，可做公平对照。

## 创新增益（15）

- [ ] `retention_plan`（受众→取舍）→ `verify_fidelity`（边界与来源）→ `evidence_map/change_log`（逐段复核）
      构成可运行的链条，不只是提示词。
- [ ] 新增能力可复用：换一份源文/读者/体裁，不改脚本即可运行（见 `examples/` 与 `selfcheck.py`）。

## 可靠体验（10）

- [ ] 触发清楚：`SKILL.md` frontmatter 的 `description` 覆盖中英文触发词与反例。
- [ ] 步骤可复制：Step 0–8 的命令、路径、参数与输入输出说明完整。
- [ ] 异常处理：缺字段/源文缺失/PDF 抽不出/总字数冲突/读者未写明 → 有明确处置与 `partial` 状态。
- [ ] 空结果/失败不静默：`result.json.status` + `unresolved` + `limitations.md`。
- [ ] 重复运行稳定：确定性、不依赖网络、不依赖个人文件。

## 生态贡献（10）

- [ ] `SKILL.md`、`reference/`、`templates/`、`examples/`、脚本齐备，别人可直接复用。
- [ ] 模板可编辑：体裁模板去掉不适用小节后仍是可提交稿件结构。
- [ ] 有合成自检（`selfcheck.py`）与示例输出；示例明确标注"非正式案例"。
- [ ] `GITHUB_URL.txt` 指向公开仓库目录；未登录可打开；`SUBMISSION.md` 三节完整。

## 交付前命令复核

```bash
python3 "$SKILL/scripts/selfcheck.py" --work "$W"        # 31/31 checks, RESULT: PASS
ls -l /app/output                                        # 对照 output_contract
python3 -m json.tool /app/output/result.json > /dev/null # result.json 合法
find /app/output -type f ! -name '*.json' ! -name '*.md' ! -name '*.txt' ! -name '*.csv'  # 应为空
```
