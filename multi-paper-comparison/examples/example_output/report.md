# 多文档比较与整合报告

- **case_id**: `SELF-CMP-01`
- **status**: `ok` — common-field matrix validated; comparability gates recomputed; synthesis restricted to comparable groups
- **generated_at**: 2026-12-18T23:09:54Z
- **documents**: 4 | **fields**: 10 | **cells**: 40 | **documents with reported cells**: 4
- **comparability dimensions**: ['task', 'metric', 'units', 'material', 'pollutant', 'budget', 'dataset']

## 摘要

Four papers were mapped onto ten common fields with paragraph-anchored quotes. D1 and D2 are comparable (rhodamine B/TiO2/dataset A/removal efficiency/percent/500 USD) and their removal efficiency pools to a mean of 93.5 percent; D3 (methylene blue/ZnO) and D4 (dataset C, mg/L, unreported budget) are not pooled.

## 语料清单

| source_document_id | file | title | paragraphs | status |
|---|---|---|---|---|
| D1 | corpus/D1.txt | TiO2 photocatalysis of rhodamine B in dataset A | 6 | ok |
| D2 | corpus/D2.txt | Repeated TiO2 photocatalysis of rhodamine B in dataset A | 6 | ok |
| D3 | corpus/D3.txt | ZnO adsorption of methylene blue in dataset B | 6 | ok |
| D4 | corpus/D4.txt | Low-concentration rhodamine B removal in dataset C | 6 | ok |

## 共同字段矩阵

| field | D1 | D2 | D3 | D4 |
|---|---|---|---|---|
| task | degrade rhodamine B | degrade rhodamine B | remove methylene blue | degrade rhodamine B |
| dataset | dataset A | dataset A | dataset B | dataset C |
| material | TiO2 | TiO2 | ZnO | TiO2 |
| pollutant | rhodamine B | rhodamine B | methylene blue | rhodamine B |
| metric | removal efficiency | removal efficiency | adsorption capacity | residual concentration |
| units | percent | percent | mg/g | mg/L |
| budget | 500 USD | 500 USD | 2000 USD | <not_reported> |
| value | 92.0 percent | 95.0 percent | 120.0 mg/g | 5.2 mg/L |
| conclusion | TiO2 achieved 92.0 percent removal efficiency of rhodamine B within 30 min. | TiO2 reached 95.0 percent removal efficiency of rhodamine B. | ZnO adsorbent reached 120 mg/g adsorption capacity. | Residual rhodamine B concentration reached 5.2 mg/L with TiO2. |
| limitation | no dark adsorption control was reported | no reusability cycles were tested | only one initial concentration was tested | budget information was not reported |

每个 reported 单元格的段落定位与逐字引文见 `comparison_matrix.json`（`anchor`/`quote`）与 `evidence_cards.json`。

## 可比性判定（先判定，后整合）

| source_document_id | task | metric | units | material | pollutant | budget | dataset | poolable | group |
|---|---|---|---|---|---|---|---|---|---|
| D1 | degrade rhodamine B | removal efficiency | percent | TiO2 | rhodamine B | 500 USD | dataset A | yes | G1 |
| D2 | degrade rhodamine B | removal efficiency | percent | TiO2 | rhodamine B | 500 USD | dataset A | yes | G1 |
| D3 | remove methylene blue | adsorption capacity | mg/g | ZnO | methylene blue | 2000 USD | dataset B | no | - |
| D4 | degrade rhodamine B | residual concentration | mg/L | TiO2 | rhodamine B | <not_reported> | dataset C | no | - |

两两判定：

| pair | verdict | differing dimensions | unreported dimensions |
|---|---|---|---|
| D1 vs D2 | comparable |  |  |
| D1 vs D3 | noncomparable | task: degrade rhodamine B ≠ remove methylene blue; metric: removal efficiency ≠ adsorption capacity; units: percent ≠ mg/g; material: TiO2 ≠ ZnO; pollutant: rhodamine B ≠ methylene blue; budget: 500 USD ≠ 2000 USD; dataset: dataset A ≠ dataset B |  |
| D1 vs D4 | noncomparable | metric: removal efficiency ≠ residual concentration; units: percent ≠ mg/L; dataset: dataset A ≠ dataset C | budget |
| D2 vs D3 | noncomparable | task: degrade rhodamine B ≠ remove methylene blue; metric: removal efficiency ≠ adsorption capacity; units: percent ≠ mg/g; material: TiO2 ≠ ZnO; pollutant: rhodamine B ≠ methylene blue; budget: 500 USD ≠ 2000 USD; dataset: dataset A ≠ dataset B |  |
| D2 vs D4 | noncomparable | metric: removal efficiency ≠ residual concentration; units: percent ≠ mg/L; dataset: dataset A ≠ dataset C | budget |
| D3 vs D4 | noncomparable | task: remove methylene blue ≠ degrade rhodamine B; metric: adsorption capacity ≠ residual concentration; units: mg/g ≠ mg/L; material: ZnO ≠ TiO2; pollutant: methylene blue ≠ rhodamine B; dataset: dataset B ≠ dataset C | budget |

## 可比组与定量整合

### G1：D1, D2

- 相同门控：{'task': 'degrade rhodamine b', 'metric': 'removal efficiency', 'units': 'percent', 'material': 'tio2', 'pollutant': 'rhodamine b', 'budget': '500 usd', 'dataset': 'dataset a'}
- 数值字段 `budget`：n=2，min=500.0，max=500.0，mean=500，SD(pop)=0 
  - D1: 500.0  (D1#p003)
  - D2: 500.0  (D2#p003)
- 数值字段 `value`：n=2，min=92.0，max=95.0，mean=93.5，SD(pop)=1.5 percent
  - D1: 92.0 percent (D1#p004)
  - D2: 95.0 percent (D2#p004)
- `conclusion`（并列，不合并）：D1: TiO2 achieved 92.0 percent removal efficiency of rhodamine B within 30 min.；D2: TiO2 reached 95.0 percent removal efficiency of rhodamine B.
- `limitation`（并列，不合并）：D1: no dark adsorption control was reported；D2: no reusability cycles were tested

## 不可比与未报告（保留，不合并）

- 文档 ['D3']：gate values differ from every other document；差异=[{'dimension': 'task', 'this': 'remove methylene blue', 'other': 'degrade rhodamine B', 'other_document': 'D1'}, {'dimension': 'metric', 'this': 'adsorption capacity', 'other': 'removal efficiency', 'other_document': 'D1'}, {'dimension': 'units', 'this': 'mg/g', 'other': 'percent', 'other_document': 'D1'}, {'dimension': 'material', 'this': 'ZnO', 'other': 'TiO2', 'other_document': 'D1'}, {'dimension': 'pollutant', 'this': 'methylene blue', 'other': 'rhodamine B', 'other_document': 'D1'}, {'dimension': 'budget', 'this': '2000 USD', 'other': '500 USD', 'other_document': 'D1'}, {'dimension': 'dataset', 'this': 'dataset B', 'other': 'dataset A', 'other_document': 'D1'}]
- 文档 ['D4']：one or more comparability gates are unreported；；未报告门控={'budget': '<not_reported>'}

两两不可比原因：

- D1 vs D3：差异=[{'dimension': 'task', 'a': 'degrade rhodamine B', 'b': 'remove methylene blue'}, {'dimension': 'metric', 'a': 'removal efficiency', 'b': 'adsorption capacity'}, {'dimension': 'units', 'a': 'percent', 'b': 'mg/g'}, {'dimension': 'material', 'a': 'TiO2', 'b': 'ZnO'}, {'dimension': 'pollutant', 'a': 'rhodamine B', 'b': 'methylene blue'}, {'dimension': 'budget', 'a': '500 USD', 'b': '2000 USD'}, {'dimension': 'dataset', 'a': 'dataset A', 'b': 'dataset B'}]；未报告=[]
- D1 vs D4：差异=[{'dimension': 'metric', 'a': 'removal efficiency', 'b': 'residual concentration'}, {'dimension': 'units', 'a': 'percent', 'b': 'mg/L'}, {'dimension': 'dataset', 'a': 'dataset A', 'b': 'dataset C'}]；未报告=[{'dimension': 'budget', 'a_status': 'reported', 'b_status': 'not_reported'}]
- D2 vs D3：差异=[{'dimension': 'task', 'a': 'degrade rhodamine B', 'b': 'remove methylene blue'}, {'dimension': 'metric', 'a': 'removal efficiency', 'b': 'adsorption capacity'}, {'dimension': 'units', 'a': 'percent', 'b': 'mg/g'}, {'dimension': 'material', 'a': 'TiO2', 'b': 'ZnO'}, {'dimension': 'pollutant', 'a': 'rhodamine B', 'b': 'methylene blue'}, {'dimension': 'budget', 'a': '500 USD', 'b': '2000 USD'}, {'dimension': 'dataset', 'a': 'dataset A', 'b': 'dataset B'}]；未报告=[]
- D2 vs D4：差异=[{'dimension': 'metric', 'a': 'removal efficiency', 'b': 'residual concentration'}, {'dimension': 'units', 'a': 'percent', 'b': 'mg/L'}, {'dimension': 'dataset', 'a': 'dataset A', 'b': 'dataset C'}]；未报告=[{'dimension': 'budget', 'a_status': 'reported', 'b_status': 'not_reported'}]
- D3 vs D4：差异=[{'dimension': 'task', 'a': 'remove methylene blue', 'b': 'degrade rhodamine B'}, {'dimension': 'metric', 'a': 'adsorption capacity', 'b': 'residual concentration'}, {'dimension': 'units', 'a': 'mg/g', 'b': 'mg/L'}, {'dimension': 'material', 'a': 'ZnO', 'b': 'TiO2'}, {'dimension': 'pollutant', 'a': 'methylene blue', 'b': 'rhodamine B'}, {'dimension': 'dataset', 'a': 'dataset B', 'b': 'dataset C'}]；未报告=[{'dimension': 'budget', 'a_status': 'reported', 'b_status': 'not_reported'}]

## 问题回答

- **Q1**：D1 and D2 are comparable on all gates (task, metric, units, material, pollutant, budget, dataset) and pool to a mean removal efficiency of 93.5 percent (92.0 and 95.0 percent). D3 differs in pollutant/material/metric/units/budget/dataset and D4 differs in dataset, metric and units and does not report a budget, so neither is pooled.
  - 证据 `D1#p004` — “92.0 percent at 25 degrees C”
  - 证据 `D2#p004` — “95.0 percent after 30 min”

## 缺口、未报告与限制

- 限制：Synthetic self-check corpus; not a hidden case.
- 限制：Only reported numeric values are pooled; no meta-analysis weighting is applied.

## 可复核路径

- 每个单元格：`comparison_matrix.json` → `rows[].anchor` = `source_document_id#paragraph_id`，`quote` 为该段逐字片段；`corpus.txt` 中 `[source_document_id#paragraph_id]` 可定位原文。
- 可比性：`comparability.json` 的 `documents`/`pairs`/`comparable_groups`；规则：所有门控都已报告且归一化后相同才可比；未报告门控不合并；不同门控不合并。
- 整合：`synthesis.json` 只含可比组内的统计；`excluded` 列出被排除文档及原因。
- 重跑：`python3 scripts/build_matrix.py --work $W` → `check_comparability.py` → `validate_outputs.py` → `assemble_outputs.py`。
