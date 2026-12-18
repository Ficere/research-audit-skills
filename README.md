# research-audit-skills

Reusable, text-only Agent Skills for research-quality auditing. Each directory is a self-contained
skill (SKILL.md + scripts + reference + examples) that runs with Python 3 stdlib.

| Directory | Skill | What it does |
|---|---|---|
| `paper-logic-audit/` | 论文逻辑与论证审查 | Extracts a manuscript into block-anchored text, builds a claim–evidence matrix, checks fact/citation/method/statistics/argument/norms/cross-section consistency, and emits findings with verbatim quotes, precise locators, explainable severity and executable revision advice (plus honest unchecked/needs-review items). |
| `experiment-plan-feasibility/` | 实验方案可行性评估 | (added by its own submission) |
| `scientific-writing-fidelity/` | 科研写作保真改写 | (added by its own submission) |
| `academic-presentation-organizer/` | 学术汇报内容组织 | Organizes a paper/research record into a template-based editable PPTX for a fixed audience, duration and slide count: one claim per slide, verbatim evidence anchors with locators/strength, figure/table references (or honest missing-asset notes), speaker notes, Q&A prep, render previews and page-level evidence map. |

Each directory contains its own `SKILL.md`, `scripts/`, `reference/`, `templates/`, `examples/`,
`SUBMISSION.md`, and `interface docs`. Start with the directory's `SKILL.md`.
| `research-proposal-plan/` | 开题报告与研究计划书 | Turns call guidelines, preliminary data and references into an editable research proposal / study plan (Markdown + Word + preview PNG/PDF): seven elements (background/gap, falsifiable questions, objectives with metric-threshold-sample-control-timepoint, work packages, milestones, risks with triggers/fallbacks, outcomes), question↔objective↔route↔milestone↔outcome alignment, duration/budget feasibility gates, evidence map (citation / source quote / explicit assumption) and change log. |
| `research-output-adaptation/` | 科研产出转化写作（受众/文体适配） | Adapts a research source (paper, abstract, technical report) for a specified audience and genre while preserving numbers/units, conditions, citations, figure/table numbers and claim strength, and delivers an evidence map plus a sentence-level change log: audience profile → retention plan (KEEP/COMPRESS/DROP + overrides) → constrained drafting → deterministic fidelity checks (16 checks, source/draft locators) → assembled `deliverable.md`, `preserved_facts`, `evidence_map`, `change_log`, `result.json` with every `output_contract` field. Text only, Python stdlib. Synthetic self-check (31 checks incl. 12 negative cases). |
