# Audit report — SYN-PLAN-01 (experimental plan generation & refinement)

- status: **PASS** (violations 0, warnings 0)
- final plan: based_on=P2 recommended=P2 | cost 4310.0 / 24000.0 CNY | duration 16.5 d (critical path 7.5 + lead 6.0 / approval 0.0 + booking 3.0) / window 42.0 d
- six elements: {'hypotheses_variables': True, 'controls': True, 'equipment_materials': True, 'time_cost': True, 'parameter_ranges': True, 'risks_exceptions': True}
- elements: hyps=2 vars=4 controls=3 steps=6 decision_criteria=2 risks=3 confirmations=4 line_items=4

## Candidate versions (recomputed)

| plan | version | cost | budget ok | duration d | time ok | samples req/avail | negatives | failed validations | viable | revisions verdict |
|---|---|---:|---|---:|---|---|---|---|---|---|
| P1 | v1 | 8090 | True | 20 | True | 60.0/48.0 | ['samples_shortage', 'param_out_of_domain', 'param_out_of_domain', 'equipment_limit_exceeded'] | ['V3', 'V4', 'V5'] | False | rejected |
| P2 | v2 | 4310 | True | 16.5 | True | 48.0/48.0 | [] | [] | True | recommended |
| P3 | v3 | 4310 | True | 16.5 | True | 52.0/48.0 | ['samples_shortage', 'param_out_of_domain', 'equipment_limit_exceeded'] | ['V3', 'V6'] | False | rejected |

## Required validations (final plan)

| id | type | param | limit | computed | passed | detail |
|---|---|---|---:|---:|---|---|
| V1 | budget_leq |  | 24000.0 | 4310.0 | True | cost 4310 <= 24000.0 |
| V2 | time_leq |  | 42.0 | 16.5 | True | duration 16.5 d <= 42.0 d |
| V3 | samples_geq |  | 48.0 | 48 | True | available samples 48 >= 48.0 |
| V4 | param_in | centrifuge_rpm | None | 4000 | True | centrifuge_rpm=4000 in 500.0..15000.0 allowed=None -> ok |
| V5 | param_in | incubation_time_min | None | 30 | True | incubation_time_min=30 in None..None allowed=[15, 30, 45] -> ok |
| V6 | param_in | incubation_temp_C | None | 37 | True | incubation_temp_C=37 in 20.0..37.0 allowed=None -> ok |

## Checks

| check | ok | detail |
|---|---|---|
| C01_plan_objective | PASS | 在 42 天时间窗与 24,000 CNY 预算内，生成并优化一套可执行的 96 孔板 LDH 释放实验方案：检验二氧化硅纳米颗粒对 A549 细胞 LDH 释放的浓度依赖性，并排除溶剂或细胞密度差异造成的假象。 |
| C02_hypotheses_variables | PASS | hyps=2 roles={'independent': 1, 'dependent': 1, 'confounder': 2} |
| C03_controls | PASS | controls=3 types=['vehicle', 'positive', 'blank'] |
| C04_parameters | PASS | 6 parameters, 6 sources, domains=6 |
| C05_steps | PASS | steps=6 |
| C06_cost_samples | PASS | cost=4310.0 budget_ok=True samples={'required': 48, 'available': 48, 'shortage': 0.0, 'unit': 'wells'} |
| C07_decision_criteria | PASS | 2 criteria |
| C08_risks_confirmations | PASS | risks=3 confirmations=4 |
| C09_six_elements | PASS | {'hypotheses_variables': True, 'controls': True, 'equipment_materials': True, 'time_cost': True, 'parameter_ranges': Tru |
| C10_constraints | PASS | negatives=[] failed=[] unverified=[] |
| C11_revisions | PASS | versions=3 recommended=P2 |
| C12_refinements | PASS | changed=['parameters.seeding_density_per_well'] documented=['parameters.seeding_density_per_well'] |
| C13_anchors | PASS | 18/18 anchors resolved |
