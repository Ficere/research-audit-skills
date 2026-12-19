# 交付前质量清单

## A. 结果质量 R（100 分：R1 50 / R2 25 / R3 15 / R4 10）

- [ ] **R1 二元判断**：每个候选严格 `应修改`/`应保留`；没有“建议修改”“视情况”等中间值。
- [ ] **R1 语境化**：每条判断都基于本段/相邻段/小节/研究命题；没有凭“AI 常用词”下结论。
- [ ] **R1 保护优先**：定义、方法顺序、证据限定、结论边界、临床/适用人群、测量互证、
      理论框架、伦理边界、研究命题均未被误判为应修改；不确定时默认应保留并记录。
- [ ] **R2 语境功能**：`context_function` 落到具体功能类与本句内容（不是空话）。
- [ ] **R2 依据**：`evidence[].quote` 为原稿逐字原文；`locator` 指到段/句/批注；
      `rationale` 说明为何支持判断；未把规则/评分指令当原文。
- [ ] **R3 编辑边界**：应修改项写清只清理什么、保留什么（`protected_content` 或 handling）；
      应保留项写清保护的功能/边界；未改写原文、未扩到候选之外。
- [ ] **R3 重度误伤检查**：没有把承担正式定义/方法步骤/适用条件/否定范围/证据边界的
      候选判为应修改并主张删除或削弱其关键功能；没有把无信息包装判为必须保留且理由
      显示未审阅语境。
- [ ] **R4 结构化交付**：候选编号、判断、观察特征、语境功能、依据、处理方向齐全；
      每个候选恰好一次；组候选只出现组 id。

## B. Skill 质量 S（100 分：S1 30 / S2 30 / S3 20 / S4 20）

- [ ] **S1 语境化判断**：Skill 读取锚点与上下文，明确“规则命中 ≠ 编辑结论”，
      理由可回指原文，不把形式机械判错。
- [ ] **S2 边界保护**：强制二元输出、不越出候选范围；保护定义/条件/否定/方法顺序/
      证据与结论边界；修改项说明保留内容；锁定/范围外不改。
- [ ] **S3 输入与复用**：明确 Word 锚点、候选清单、分组映射、批注、范围要求的读取方式；
      可配置体裁/作者范围/指定语境；输出字段稳定完整；有 `output_contract` 映射。
- [ ] **S4 复现与记录**：说明加载方式、依赖（仅标准库）、运行步骤、异常状态与完成判据；
      保留 `document.json`/`candidates.json`/`judgments.json`/`validation.json` 供复核。

## C. 运行契约

- [ ] 只提交文本文件（`.md/.txt/.json/.py/.yaml/.csv/.html/.svg` 等）；
      **不含** PNG/PDF/DOCX/PPTX/ZIP 等二进制（本 Skill 的合成 docx 由脚本在 `work/` 生成，
      不放进提交包）。
- [ ] 文本资源 ≤50 个、单文件 ≤500KB、总计 ≤2MB、无符号链接。
- [ ] `SKILL.md` 有合法 YAML frontmatter（`name`、`description`）。
- [ ] 根目录有 `SUBMISSION.md`（好任务/好作品/好效果三节）与 `GITHUB_URL.txt`（公开链接）。
- [ ] 没有预制正式答案、没有写入凭证/API Key、没有声称未做的基准分数。

## D. 工具自检命令

```bash
SKILL=/skills/weekly-skill
python3 "$SKILL/scripts/selfcheck.py" --work /tmp/ctx-selfcheck
# 真实输入：
python3 "$SKILL/scripts/discover_input.py" --input /input --work /app/work
python3 "$SKILL/scripts/read_docx.py" --docx "<resolved>" --out /app/work/document.json --text-out /app/work/document.txt
python3 "$SKILL/scripts/scan_scope.py" --work /app/work
python3 "$SKILL/scripts/extract_candidates.py" --work /app/work
# 读 candidates.md / document.txt → 写 /app/work/judgments.json
python3 "$SKILL/scripts/validate_judgments.py" --work /app/work
python3 "$SKILL/scripts/assemble_output.py" --work /app/work --output /app/output
```
