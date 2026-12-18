# 质量清单（对照题面评分维度）

## 实际效果（40）

- [ ] **任务完成度（15）**：工作单每个 target 都有实质编辑批注并已 accept；不是只交
      通用写作建议。批注解释条件/限制/可追溯澄清，长度 2–5 句。
- [ ] **结果正确性（15）**：批注中的数字、条件、术语与目标块/相关块原文一致；
      引文精确可验证；没有材料外事实；没有把未报告写成满足；没有静默改单位/术语。
- [ ] **结果完整性（5）**：修订稿含所有原稿块（标题/段落/表格/公式/引用）与已接受批注；
      证据映射、改动日志、原稿、版本差异、预览、`result.json` 齐全。
- [ ] **可核验性（5）**：每条批注 → 目标块 ID + 精确引文（sha256）+ 来源文件；
      `result.json` 有 `case_id` 与全部 `output_contract` 键；`version_diff` 可独立复算。

## 使用增益（25）

- [ ] **质量增益（15）**：跨章节术语/引用/数字审计（`audit.py`）后写批注，批注引用
      相关块（方法段、限制段、同一术语），不是孤立点评。
- [ ] **效率增益（5）**：一条命令完成导入/审计/版本/交付；无需通读全文手工找编号；
      失败即报错不改状态，减少返工。
- [ ] **增益可验证性（5）**：`preserved_facts.json`（blocks_mutated=0）、
      `change_log.json`（versions/decisions/receipts）、合成案例 selfcheck 64 项可复跑。

## 创新增益（15）

- [ ] **新增能力（5）**：块级 ID 模型 + 精确引文门禁 + 单目标单 open 批注 + 版本快照
      回滚/重放；不是普通文本替换。
- [ ] **方法改进（5）**：editorial annotation 与原文严格分离；每条批注带结构化证据与
      定位；冲突只标记不静默修正；回滚保持审计链。
- [ ] **创新证据（5）**：`selfcheck.py` 端到端合成验证 + `fault-demo` 非法操作回执 +
      确定性输出；可与人工改稿/通用写作模板对照说明边界。

## 可靠体验（10）

- [ ] **调用与易用性（3）**：frontmatter 有 name/description 与中英文触发词；Step 0–7
      命令可直接复制；每步有预期输出；失败有处置表。
- [ ] **运行稳定性（4）**：仅标准库；PDF/DOCX/Markdown 多格式；重复 finalize 字节一致；
      大文档按块处理；900s 内可完成（先落盘 partial 再迭代）。
- [ ] **异常处理（3）**：材料缺失、目标未解析、引文不匹配、重复目标、非法状态、
      版本不存在、扫描 PDF、无 PDF 转换器均有明确错误码/限制说明与手工接管路径。

## 生态贡献（10）

- [ ] **文档完整性（3）**：SKILL.md + 4 份 reference + 合成输入 + 示例输出 + 自检脚本；
      依赖/版本/路径/限制/维护信息齐全。
- [ ] **资源可复用性（4）**：脚本无案例硬编码；换稿件只改输入；`templates/` 无；
      合成 case 与 selfcheck 可直接复跑；公开 GitHub 目录可浏览。
- [ ] **分享推广价值（3）**：可迁移到学位论文、基金申请书、长篇报告、审稿返修；
      GitHub 公开链接 5 分（`GITHUB_URL.txt` 指向公开仓库目录）。

## 提交前命令

```bash
PYTHONDONTWRITEBYTECODE=1 python3 /skills/weekly-skill/scripts/selfcheck.py --work /app/work
python3 /skills/weekly-skill/scripts/revision.py verify --work /app/work
python3 /skills/weekly-skill/scripts/finalize.py --work /app/work --input /input --out /app/output --strict
```

- 交付目录只放文本文件；不要把 `.png/.pdf/.docx/.pyc` 放进 Skill 包。
- `roundEndAt` 为空表示长期开放；不要伪造平台分数或隐藏案例。
