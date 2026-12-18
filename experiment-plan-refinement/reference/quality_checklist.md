# 质量自检清单（对照评分维度）

> 评分维度：实际效果 40（任务完成度 15 / 正确性 15 / 完整性 5 / 可核验性 5：六类要素全覆盖、
> 科学内容正确、可独立复核）；使用增益 25；创新增益 15；可靠体验 10；生态贡献 10；GitHub +5。
> 带 ★ 的项由 `validate_plan.py` 强制。

## 实际效果 40

- [ ] ★ 真的产出了**可排期可执行**的最终方案（`experimental_plan.md` 12 节 + `plan.json`），
      不是目标复述或通用流程
- [ ] ★ 六类要素：假设与变量、对照组、设备材料、时间成本、参数范围、风险和异常
- [ ] ★ 假设可证否且有 basis；变量有操作定义/测量/单位/范围；含自变量/因变量/混杂
- [ ] ★ 对照 ≥2 且每个 `excludes` 排除哪类混杂；非只有空白对照
- [ ] ★ 步骤 ≥3、有 duration_days 与判读/产出、DAG 无未知依赖；设备/物料来自合同
- [ ] ★ 参数覆盖 domain 且在域内、不超设备量程、每个参数有 `parameter_sources`
- [ ] ★ 成本 = Σqty×合同价、工期 = 关键路径+max(货期,审批)+设备等待，与重算一致；物料单价=合同价
- [ ] ★ 必需验证逐条求值通过（或 `accepted_deviations`/`manual_validations` 有理由与替代）
- [ ] ★ 判读标准每条假设 ≥1（成功+失败判据）；风险 ≥3（trigger+alternative）；确认项 ≥3
      （安全伦理+设备+专家，open）
- [ ] ★ 锚点（`case.json#`/`calc:`/来源 id/材料路径）可解析且 ≥3；引文逐字来自来源
- [ ] 未确认的安全/伦理/设备/专家事项不写成已具备事实；organizer 合同不写成真实批准

## 使用增益 25

- [ ] 相同输入下，基础 Agent 容易缺的项（参数域/设备量程/必需验证/成本工期重算、对照的
      excludes、风险 trigger/alternative、版本判定与重算一致）由 `recompute.py` + `validate_plan.py`
      硬门禁兜底
- [ ] `calculations.json` 让评审无需重算即可复核每一步；`audit_report.md` 给出候选对照与检查项
- [ ] `revisions.json` 说明"为什么选它、改了什么、依据是什么"，减少人工返工与澄清轮次
- [ ] 方案可直接拿去排期/报价：步骤×时长×设备、物料×数量×单价×货期、时间窗/预算对照

## 创新增益 15

- [ ] 版本化候选的确定性重算与 `viable` 判定；推荐/否决必须与重算一致
- [ ] 按设备量程与参数域裁剪参数（capability checks + domain checks 同时成立）
- [ ] 按研究目标反推对照（vehicle/positive/blank 各排除什么混杂）与判读标准（成功/失败）
- [ ] refinement 审计：相对候选的每个改动都要 `field/from/to/reason/evidence`
- [ ] `accepted_deviations`/`manual_validations` 让"无法自动判定/不可避免偏差"也诚实可复核

## 可靠体验 10

- [ ] frontmatter 中英文触发词；Step 0–8 命令可复制
- [ ] 全部确定性（同输入同输出），无网络依赖
- [ ] 异常处理覆盖：字段名不同、未知验证类型、域与量程冲突、日期窗口、币种/单位、设备不在
      合同、无价格合同、所有候选不可行、预算紧
- [ ] 错误码+where+修法清楚；可循环到 PASS
- [ ] 仅 Python 标准库；PDF 多后端+内置回退

## 生态贡献 10

- [ ] `SKILL.md` + `reference/`（六要素、schema、合同算术、清单）+ `templates/`（final_plan、
      revisions、result）+ `examples/`（合成输入 + 示例输出）
- [ ] `selfcheck.py` 43 项断言（含 14 个负例、确定性、stale assemble 拒绝）
- [ ] 公开 GitHub 目录（`GITHUB_URL.txt`）；维护信息与版本
- [ ] 资源可复用：合同算术与校验可迁移到其它湿实验方案；模板可直接改

## 交付前 30 秒

- [ ] `python3 scripts/recompute.py --work /app/work` → final_plan 无 negatives、所有验证通过
- [ ] `python3 scripts/validate_plan.py --work /app/work` → `VALIDATION PASS`
- [ ] `python3 scripts/assemble.py --work /app/work --output /app/output` → `ASSEMBLE PASS`
- [ ] `/app/output` 11 个文件非空；`result.json` 含 `case_id` 与全部合同字段
- [ ] `experimental_plan.md` 的数字与 `calculations.json` 对得上
