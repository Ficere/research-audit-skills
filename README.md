# research-audit-skills

Reusable, text-only Agent Skills for research-quality auditing. Each directory is a self-contained
skill (SKILL.md + scripts + reference + examples) that runs with Python 3 stdlib.

| Directory | Skill | What it does |
|---|---|---|
| `paper-logic-audit/` | 论文逻辑与论证审查 | Extracts a manuscript into block-anchored text, builds a claim–evidence matrix, checks fact/citation/method/statistics/argument/norms/cross-section consistency, and emits findings with verbatim quotes, precise locators, explainable severity and executable revision advice (plus honest unchecked/needs-review items). |
| `experiment-plan-feasibility/` | 实验方案可行性评估 | (added by its own submission) |
| `scientific-writing-fidelity/` | 科研写作保真改写 | (added by its own submission) |

Each directory contains its own `SKILL.md`, `scripts/`, `reference/`, `templates/`, `examples/`,
`SUBMISSION.md`, and `interface docs`. Start with the directory's `SKILL.md`.
