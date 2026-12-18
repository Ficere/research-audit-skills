# 发布前检查清单（对照评分维度）

## 实际效果（40）

- [ ] **任务完成度**：按库集合完成解析、字段映射、去重、合并，交付 `merged_records.json` +
  `result.json`（含契约每字段）；不是只给建议或原始列表。
- [ ] **正确性**：合并后的作品身份可靠（标识符优先；边界对未自动合并）；关键字段按各库真实语义填充
  （`field_sources` 可解释）；`conflicts.json` 记录了不同值。
- [ ] **完整性**：覆盖要求的库与关键字段；识别出单库独有作品（`single_db_clusters`）、缺失字段
  （`missing_fields`）、失败/缺失库（`failed_sources`/`missing_dbs`）。
- [ ] **可核验性**：每条合并记录可沿 "库 → 查询 → 原始响应（file+pointer）→ 字段映射 → 去重 →
  合并理由" 逐条回溯；`provenance.json` 不缺指针。
- [ ] 原始记录数 = 唯一数 + 重复数；每个原始记录都被某簇吸收或作为失败被记录。

## 使用增益（25）

- [ ] 相比基础 Agent，跨源召回与合并质量可检验：`dedup_report`（重复率、簇大小、合并方式）、
  `coverage_report`（覆盖率、重叠矩阵）可直接对照。
- [ ] 减少人工重复检索/比对：一键重跑 `normalize → dedupe_merge → assemble`，相同输入字节一致；
  新响应/增量状态直接追加即可更新（`new/updated/existing_only`）。
- [ ] 公平对照可复跑：库集合、输入响应、阈值、规则全部显式记录在 `dedup_report.rules/thresholds`。

## 创新增益（15）

- [ ] 超出"多查几个库"：标识符+模糊双层可解释聚类、边界对人工仲裁、字段级来源与冲突消解、
  覆盖/重叠/单库独有/失败降级、reference graph 覆盖。
- [ ] 方法改进可验证：阈值单测（identifier 强制合并、年份冲突记录、边界对不合并）在 `selfcheck.py`。

## 可靠体验（10）

- [ ] 调用与易用：frontmatter `description` 有中英文触发词与反例；Step 0–7 命令与输入输出完整。
- [ ] 运行稳定：多库组合、JSONL 分页/CSV/Atom、空响应/429/解析失败都有明确状态；无网络也可跑
  （用提供的响应）；实时模式需授权且记录每个请求。
- [ ] 异常处理：`partial` 状态 + `unresolved` + `limitations.md`；不静默掉数据、不编造。
- [ ] `db_config.json` 不含凭据；`limitations` 写明未核验/未覆盖范围。

## 生态贡献（10）

- [ ] `SKILL.md` + `reference/`（字段映射/去重规则/覆盖与降级/契约/清单）+ `templates/` + `examples/` 齐备。
- [ ] 可复用：换库/换响应结构只改映射与阈值；`plan_queries.py` 的语法模板可扩展到其他库。
- [ ] 合成自检（43 项）与示例输出（非正式案例）可被他人直接运行。

## 交付前命令复核

```bash
python3 "$SKILL/scripts/selfcheck.py" --work "$W"     # RESULT: PASS (43/43 checks)
ls -l /app/output                                      # 对照 output_contract
python3 -m json.tool /app/output/result.json > /dev/null
find /app/output -type f ! -name '*.json' ! -name '*.md' ! -name '*.csv' ! -name '*.txt'  # 应为空
grep -riE 'api[_-]?key|bearer|password|cookie' /app/output  # 应为空（凭据不入输出）
```
