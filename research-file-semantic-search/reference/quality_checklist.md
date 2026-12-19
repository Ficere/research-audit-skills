# 质量清单（quality_checklist）

交付前逐项打勾；对应评分点：实际效果（完成度/正确性/完整性/可核验性）、使用增益（质量/效率/可验证）、创新（能力/方法/证据）、可靠体验（易用/稳定/异常）、生态（文档/复用/分享）。

## A. 完成度（实际效果）
- [ ] `read_case.py` 找齐全部问题（case + query_plan），问题 id 与 case 一致
- [ ] 所有输入文件都被盘点：`documents.json` 数量 = 输入文件数；每个文件有 sha256/大小/权限/状态/路线
- [ ] 每个问题都有结果（`answered/partial/not_found/needs_review`），无漏题
- [ ] 命中的文件、章节、页码/段落确实回答了问题（人工抽查 quote 与问题语义）
- [ ] 若问题有多个子要点/过滤维度，检查 `required_aspects`/`coverage.missing_aspects` 是否说明缺口

## B. 正确性（定位与引用）
- [ ] 每条 hit：`block_id` 对、`quote` 逐字、`page/section` 对、`sha256` 对
- [ ] `quote_start/end` 闭区间可复算（`verify_outputs.py` E3）
- [ ] 答案 claim 引用真实 `hit_ids`；数字/单位/年份来自原文或问题/过滤
- [ ] 没有把文件名/标题猜测当成内容证据；没有编造页码/引文/元数据
- [ ] 旧版本/副本标 `independent=false`；独立来源数按作品去重；同作品多个命中不吹成多份独立证据
- [ ] `filter_audit` 与 `filter_blockers` 与实际过滤一致；没有暗中放宽过滤

## C. 完整性（覆盖）
- [ ] 元数据字段（project/year/batch/version/doc_type/permission/tags/authors）尽其实抽取或标注缺失
- [ ] 版本/别名/重复关系在 `library_index.json` 可查；冲突/unresolved 说明
- [ ] 不可读/需 OCR/不支持/空文件都在 `issues.json` 与 `limitations` 列明，并给处置
- [ ] `not_found` 给原因 + 阻断条件 + 可选非答案预览；`needs_review` 指出缺口

## D. 可核验（回链）
- [ ] 报告每条命中含路径、版本、页/章节、块 id、quote、哈希、回链
- [ ] 复核命令 `verify_outputs.py --work /app/work` 可独立重跑
- [ ] `library_index.json` 保存文件哈希、权限、元数据来源、版本关系
- [ ] `operations_log.json` 记录索引/别名/版本/检索/恢复动作，状态诚实

## E. 使用增益与效率
- [ ] query_plan 的概念扩展明显优于原词搜索（用 1–2 个同义/缩写/中英变体验证命中变化）
- [ ] 副本去重、硬过滤、独立证据计数都实际生效（不是摆设）
- [ ] 运行在 900 秒/64 请求内完成；一次批量跑完基础管线
- [ ] 重跑同输入得到相同结果（确定性排序/无随机）

## F. 创新与生态
- [ ] 块级锚点 + 硬过滤审计 + 版本/副本独立性 + 证据门禁形成可复核流程（相对「文件名搜索」的实质改进）
- [ ] 说明完整：用途、输入输出、依赖、目录约定、限制、维护
- [ ] examples 清晰标注合成示例；不含正式案例答案；无二进制
- [ ] 文件 ≤50 / 单文件 ≤500KB / 总计 ≤2MB；扩展名在白名单

## G. 异常与稳定
- [ ] 无权限/加密/损坏/无文本层/空文件：不崩溃、不编造、有 status/errors/issues
- [ ] 扫描件能走 sidecar 恢复并重跑；恢复后 answer_plan/hit 引用同步
- [ ] 脚本在缺 PyMuPDF/pypdf/python-docx 等库时仍能运行（stdlib 回退）
- [ ] `compose_outputs.py` 打印 `RESULT: PASS`；`result.json` 含 `case_id` + 契约字段
- [ ] 没有在输出中写入凭据/密钥/个人隐私；未修改输入文件

## H. 常见扣分点
- 只返回整篇文件/整页，没有段落级定位
- 过滤条件被静默放宽或默认满足（缺字段当通过）
- 副本/旧版本被计为多份独立证据
- quote 不是原文（省略拼接/改写/翻译）
- 没有区分「文件缺失/无权限/无文本层/检索无命中」
- 未处理扫描件/权限/损坏文件，或崩溃
- 报告没有文件名/哈希/页码/章节，别人无法复核
- 预置答案、把合成示例当正式结果、提交二进制文件
