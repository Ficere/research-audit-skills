# 共同字段比较矩阵（Common-field comparison matrix）

- case_id: `SELF-CMP-01`
- documents: 4 | fields: 10 | cells: 40
- status counts: {'reported': 39, 'not_reported': 1, 'unclear': 0, 'not_applicable': 0, 'missing': 0}

单元格格式：`值 单位`；`<not_reported>`/`<unclear>`/`<not_applicable>` 为状态；每个 reported 单元格的来源见 `comparison_matrix.json` 的 `paragraph_id` 与 `quote`。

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

## 字段定义

- **task**: （workorder 未给定义）
- **dataset**: （workorder 未给定义）
- **material**: （workorder 未给定义）
- **pollutant**: （workorder 未给定义）
- **metric**: （workorder 未给定义）
- **units**: （workorder 未给定义）
- **budget**: （workorder 未给定义）
- **value**: （workorder 未给定义）
- **conclusion**: （workorder 未给定义）
- **limitation**: （workorder 未给定义）
