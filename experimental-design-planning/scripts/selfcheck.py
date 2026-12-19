#!/usr/bin/env python3
"""End-to-end self-check on a synthetic experimental-design case (self-authored, fictional).

Wheat seedling salt-stress x endophyte-inoculation greenhouse factorial design with 3
versioned candidate plans, resource/price/booking contracts, finite parameter domains,
required validation rules and an explicit effect-size/power requirement.

Runs discovery -> extraction -> draft -> design_input -> design_calc -> design_review ->
validation -> assembly, then 22 negative mutations (verdict conflict, infeasible
recommendation, arithmetic-driven blockers, domain violations, missing controls/custom
validation/confirmations/safety/decision fields, bad refs, matrix, missing info).
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import read_json, write_json, write_text  # noqa: E402
from validate_design import run_validation  # noqa: E402

TEAM_PROTOCOL = """# Synthetic protocol excerpt (fictional self-check material)

Study: wheat seedling salt stress x endophyte inoculation, greenhouse factorial design.
Independent factors: inoculation (control / inoculated) and salt concentration (0, 100, 200 mM NaCl).
Primary outcome: shoot dry biomass (g/plant) at day 21; secondary outcome: leaf chlorophyll content (SPAD).
Each treatment combination is replicated; blocks control for greenhouse bench position.
A negative control (blank substrate, no plant) and a salt-free baseline are required.
Biosafety approval is required before inoculation; the spectrophotometer is an external shared instrument.
Effect-size planning assumption: delta = 0.45 g, sd = 0.5 g, alpha = 0.05, power = 0.80, dropout 10%.
"""

TASK_MD = """# 合成自检案例：小麦盐胁迫 × 内生菌接种的温室实验方案设计（虚构）

请在 90 天与 60,000 CNY 约束内，对 3 个候选方案（v1/v2/v3）逐一评估并给出推荐方案：
假设/变量/对照、步骤与参数、预算/工期/样本量/功效的重算、判读标准、风险与异常处置、确认项。
本文件为 Skill 自检用的虚构材料，不是正式案例。
"""


def plan_v1():
    return {
        "plan_id": "v1", "label": "最小规模（2×3，6 重复，1 区组）",
        "factors": [{"name": "inoculation", "levels": ["control", "inoculated"]},
                    {"name": "salt_mM", "levels": [0, 100, 200]}],
        "replicates_per_group": 6, "blocks": 1,
        "parameters": {"inoculum_concentration_cfu_ml": 1e7, "salt_mM": 200, "chamber_temp_C": 24,
                       "light_hours": 14, "sampling_day": 21},
        "sample_availability": {"available": 48, "unit": "pots"},
        "line_items": [
            {"item": "wheat seeds (bag)", "qty": 10, "unit_price": 500, "lead_time_days": 3},
            {"item": "pots", "qty": 60, "unit_price": 2, "lead_time_days": 2},
            {"item": "endophyte inoculant", "qty": 1, "unit_price": 300, "lead_time_days": 5},
            {"item": "substrate (bag)", "qty": 10, "unit_price": 40, "lead_time_days": 4},
            {"item": "chlorophyll assay kit", "qty": 2, "unit_price": 2500, "lead_time_days": 7, "equipment_id": "EQ-READER"},
        ],
        "steps": [
            {"name": "prepare substrate", "duration_days": 5, "equipment_id": "EQ-AUTOCLAVE"},
            {"name": "sow and raise seedlings", "duration_days": 10, "depends_on": ["prepare substrate"]},
            {"name": "inoculate", "duration_days": 3, "depends_on": ["sow and raise seedlings"], "equipment_id": "EQ-CHAMBER"},
            {"name": "salt treatment", "duration_days": 2, "depends_on": ["inoculate"], "equipment_id": "EQ-CHAMBER"},
            {"name": "sample and assay", "duration_days": 1, "depends_on": ["salt treatment"], "equipment_id": "EQ-READER"},
        ],
        "control_groups": [
            {"name": "blank substrate", "role": "negative", "n": 6, "separate": True},
            {"name": "salt-free baseline", "role": "baseline", "n": 6, "included_in_conditions": True},
        ],
        "variables": {"randomization": "randomized within bench", "blinding": "not implemented"},
        "risks": [
            {"risk": "contamination in one batch", "severity": "medium", "fallback": "repeat the affected batch"},
            {"risk": "seed germination below 80%", "severity": "low", "fallback": "resow from spare seed"},
        ],
        "ethics": {"required": True, "status": "pending", "approval_days": 10},
    }


def plan_v2():
    return {
        "plan_id": "v2", "label": "中等规模（2×3，8 重复，3 区组）",
        "factors": [{"name": "inoculation", "levels": ["control", "inoculated"]},
                    {"name": "salt_mM", "levels": [0, 100, 200]}],
        "replicates_per_group": 8, "blocks": 3,
        "parameters": {"inoculum_concentration_cfu_ml": 5e6, "salt_mM": 200, "chamber_temp_C": 22,
                       "light_hours": 14, "sampling_day": 21},
        "sample_availability": {"available": 200, "unit": "pots"},
        "line_items": [
            {"item": "wheat seeds (bag)", "qty": 20, "unit_price": 500, "lead_time_days": 3},
            {"item": "pots", "qty": 240, "unit_price": 2, "lead_time_days": 2},
            {"item": "endophyte inoculant", "qty": 2, "unit_price": 300, "lead_time_days": 5},
            {"item": "substrate (bag)", "qty": 30, "unit_price": 40, "lead_time_days": 4},
            {"item": "chlorophyll assay kit", "qty": 4, "unit_price": 2500, "lead_time_days": 7, "equipment_id": "EQ-READER"},
        ],
        "steps": [
            {"name": "prepare substrate", "duration_days": 5, "equipment_id": "EQ-AUTOCLAVE"},
            {"name": "sow and raise seedlings", "duration_days": 10, "depends_on": ["prepare substrate"]},
            {"name": "inoculate", "duration_days": 4, "depends_on": ["sow and raise seedlings"], "equipment_id": "EQ-CHAMBER"},
            {"name": "salt treatment", "duration_days": 3, "depends_on": ["inoculate"], "equipment_id": "EQ-CHAMBER"},
            {"name": "sample and assay", "duration_days": 2, "depends_on": ["salt treatment"], "equipment_id": "EQ-READER"},
        ],
        "control_groups": [
            {"name": "blank substrate", "role": "negative", "n": 12, "separate": True},
            {"name": "salt-free baseline", "role": "baseline", "n": 8, "included_in_conditions": True},
        ],
        "variables": {"randomization": "stratified by block, randomized within block (R seed 2027)",
                      "blinding": "assessor blind to treatment codes"},
        "risks": [
            {"risk": "biosafety approval delayed", "severity": "high", "fallback": "start with approved batch-1 subset", "escalation": "PI + biosafety office"},
            {"risk": "contamination in one block", "severity": "medium", "fallback": "drop affected block and re-run with spare pots"},
            {"risk": "external spectrophotometer queue", "severity": "medium", "fallback": "book backup slot or use backup lab"},
        ],
        "ethics": {"required": True, "status": "pending", "approval_days": 10},
    }


def plan_v3():
    return {
        "plan_id": "v3", "label": "田间扩展（2×3，6 重复，4 区组，含田间许可）",
        "factors": [{"name": "inoculation", "levels": ["control", "inoculated"]},
                    {"name": "salt_mM", "levels": [0, 100, 200]}],
        "replicates_per_group": 6, "blocks": 4,
        "parameters": {"inoculum_concentration_cfu_ml": 5e6, "salt_mM": 200, "chamber_temp_C": 24,
                       "light_hours": 18, "sampling_day": 21},
        "sample_availability": {"available": 120, "unit": "pots"},
        "line_items": [
            {"item": "wheat seeds (bag)", "qty": 20, "unit_price": 500, "lead_time_days": 3},
            {"item": "pots", "qty": 160, "unit_price": 2, "lead_time_days": 2},
            {"item": "endophyte inoculant", "qty": 2, "unit_price": 300, "lead_time_days": 5},
            {"item": "substrate (bag)", "qty": 20, "unit_price": 40, "lead_time_days": 4},
            {"item": "field permit and land fee", "qty": 1, "unit_price": 70000, "lead_time_days": 20},
            {"item": "chlorophyll assay kit", "qty": 4, "unit_price": 2500, "lead_time_days": 7, "equipment_id": "EQ-READER"},
        ],
        "steps": [
            {"name": "obtain field permit", "duration_days": 20, "wait_days": 10},
            {"name": "prepare substrate", "duration_days": 5, "equipment_id": "EQ-AUTOCLAVE"},
            {"name": "sow and raise seedlings", "duration_days": 10, "depends_on": ["prepare substrate"]},
            {"name": "inoculate", "duration_days": 4, "depends_on": ["sow and raise seedlings"], "equipment_id": "EQ-CHAMBER"},
            {"name": "salt treatment", "duration_days": 3, "depends_on": ["inoculate"]},
            {"name": "sample and assay", "duration_days": 2, "depends_on": ["salt treatment"], "equipment_id": "EQ-READER"},
        ],
        "control_groups": [
            {"name": "salt-free baseline", "role": "baseline", "n": 6, "included_in_conditions": True},
        ],
        "variables": {"randomization": "none", "blinding": "none"},
        "risks": [
            {"risk": "field permit rejected", "severity": "high"},
        ],
        "ethics": {"required": True, "status": "not_started", "approval_days": 14},
    }


def make_case(inp: Path):
    inp.mkdir(parents=True, exist_ok=True)
    case = {
        "case_id": "SELF-DESIGN-01",
        "task_instruction": "合成自检案例（虚构）：为小麦盐胁迫 × 内生菌接种的温室析因实验评估 3 个候选方案并给出推荐设计。",
        "objective": "评估内生菌接种（2 水平）× 盐浓度（3 水平）对小麦幼苗地上部干重与叶绿素含量的影响，并在 90 天、60,000 CNY 约束内完成。",
        "output_contract": ["case_id", "status", "result", "evidence", "uncertainties", "source_locations"],
        "sources": [{"id": "S1", "title": "Protocol excerpt (synthetic)", "path": "protocol.txt"}],
        "budget": {"limit": 60000, "currency": "CNY", "overhead_rate": 0.05},
        "deadline": {"start_date": "2027-01-04", "end_date": "2027-04-03"},
        "resources": [
            {"equipment_id": "EQ-CHAMBER", "name": "climate chamber", "status": "available", "booking_wait_days": 2},
            {"equipment_id": "EQ-READER", "name": "spectrophotometer (shared)", "status": "external", "booking_wait_days": 5},
            {"equipment_id": "EQ-AUTOCLAVE", "name": "autoclave", "status": "available", "booking_wait_days": 0},
        ],
        "ethics": {"required": True, "status": "pending", "approval_days": 10},
        "parameter_domains": [
            {"parameter": "inoculum_concentration_cfu_ml", "min": 1000000, "max": 100000000},
            {"parameter": "salt_mM", "allowed": [0, 100, 200]},
            {"parameter": "chamber_temp_C", "min": 20, "max": 26},
            {"parameter": "light_hours", "min": 12, "max": 16},
            {"parameter": "sampling_day", "min": 7, "max": 30},
        ],
        "design_requirements": {
            "effect_size": {"type": "two_group_mean", "delta": 0.45, "sd": 0.5, "groups": 2},
            "alpha": 0.05, "power": 0.8, "dropout_rate": 0.1, "min_controls": 2,
        },
        "required_validation": [
            {"rule_id": "V1", "kind": "budget_le", "text": "total cost must stay within the budget limit"},
            {"rule_id": "V2", "kind": "timeline_le", "text": "total duration must fit the 90-day window"},
            {"rule_id": "V3", "kind": "samples_ge", "target": 48, "text": "at least 48 samples are needed for the assay"},
            {"rule_id": "V4", "kind": "power_ge", "target": 0.8, "text": "planned design must reach 80% power"},
            {"rule_id": "V5", "kind": "param_in_domain", "text": "every parameter must stay in its finite domain"},
            {"rule_id": "V6", "kind": "params_covered", "text": "every finite-domain parameter must be set"},
            {"rule_id": "V7", "kind": "replicates_ge", "target": 6, "text": "at least 6 replicates per group"},
            {"rule_id": "V8", "kind": "controls_ge", "target": 2, "text": "at least 2 control groups"},
            {"rule_id": "V9", "kind": "randomization_present", "text": "randomization must be specified"},
            {"rule_id": "V10", "kind": "assessor_blinding", "text": "assay assessor must be blinded to treatment labels (custom local rule)"},
        ],
        "candidate_plans": [plan_v1(), plan_v2(), plan_v3()],
    }
    write_json(inp / "case.json", case)
    write_text(inp / "task.md", TASK_MD)
    write_text(inp / "protocol.txt", TEAM_PROTOCOL)


def build_design_input():
    return {
        "case_id": "SELF-DESIGN-01",
        "objective": "评估内生菌接种（2 水平）× 盐浓度（3 水平）对小麦幼苗地上部干重与叶绿素含量的影响，并在 90 天、60,000 CNY 约束内完成。",
        "research_question": "与不接种相比，内生菌接种能否在盐胁迫下提高小麦地上部干重，且效应量在计划样本量下可被检测？",
        "sources": [{"id": "S1", "title": "protocol.txt", "path": "protocol.txt", "source_ref": "case.json#sources[0]"}],
        "candidates": [
            {"**": "copy of case candidate_plans with explicit source refs", "plan_id": "v1",
             "label": "最小规模（2×3，6 重复，1 区组）",
             "factors": plan_v1()["factors"], "replicates_per_group": 6, "blocks": 1,
             "parameters": plan_v1()["parameters"], "sample_availability": {"available": 48, "unit": "pots"},
             "line_items": plan_v1()["line_items"], "steps": plan_v1()["steps"],
             "control_groups": plan_v1()["control_groups"], "variables": plan_v1()["variables"],
             "risks": plan_v1()["risks"], "ethics": plan_v1()["ethics"],
             "source_ref": "case.json#candidate_plans[0]"},
            {"plan_id": "v2", "label": "中等规模（2×3，8 重复，3 区组）",
             "factors": plan_v2()["factors"], "replicates_per_group": 8, "blocks": 3,
             "parameters": plan_v2()["parameters"], "sample_availability": {"available": 200, "unit": "pots"},
             "line_items": plan_v2()["line_items"], "steps": plan_v2()["steps"],
             "control_groups": plan_v2()["control_groups"], "variables": plan_v2()["variables"],
             "risks": plan_v2()["risks"], "ethics": plan_v2()["ethics"],
             "source_ref": "case.json#candidate_plans[1]"},
            {"plan_id": "v3", "label": "田间扩展（2×3，6 重复，4 区组，含田间许可）",
             "factors": plan_v3()["factors"], "replicates_per_group": 6, "blocks": 4,
             "parameters": plan_v3()["parameters"], "sample_availability": {"available": 120, "unit": "pots"},
             "line_items": plan_v3()["line_items"], "steps": plan_v3()["steps"],
             "control_groups": plan_v3()["control_groups"], "variables": plan_v3()["variables"],
             "risks": plan_v3()["risks"], "ethics": plan_v3()["ethics"],
             "source_ref": "case.json#candidate_plans[2]"},
        ],
        "contracts": {
            "currency": "CNY", "overhead_rate": 0.05,
            "budget": {"limit": 60000, "currency": "CNY", "overhead_rate": 0.05, "source_ref": "case.json#budget"},
            "deadline": {"start_date": "2027-01-04", "end_date": "2027-04-03", "source_ref": "case.json#deadline"},
            "resources": [
                {"equipment_id": "EQ-CHAMBER", "name": "climate chamber", "status": "available", "booking_wait_days": 2,
                 "source_ref": "case.json#resources[0]"},
                {"equipment_id": "EQ-READER", "name": "spectrophotometer (shared)", "status": "external", "booking_wait_days": 5,
                 "source_ref": "case.json#resources[1]"},
                {"equipment_id": "EQ-AUTOCLAVE", "name": "autoclave", "status": "available", "booking_wait_days": 0,
                 "source_ref": "case.json#resources[2]"},
            ],
            "ethics": {"required": True, "status": "pending", "approval_days": 10, "source_ref": "case.json#ethics"},
        },
        "parameter_domains": [
            {"parameter": "inoculum_concentration_cfu_ml", "min": 1000000, "max": 100000000, "source_ref": "case.json#parameter_domains[0]"},
            {"parameter": "salt_mM", "allowed": [0, 100, 200], "source_ref": "case.json#parameter_domains[1]"},
            {"parameter": "chamber_temp_C", "min": 20, "max": 26, "source_ref": "case.json#parameter_domains[2]"},
            {"parameter": "light_hours", "min": 12, "max": 16, "source_ref": "case.json#parameter_domains[3]"},
            {"parameter": "sampling_day", "min": 7, "max": 30, "source_ref": "case.json#parameter_domains[4]"},
        ],
        "required_validation": [dict(r, source_ref=f"case.json#required_validation[{i}]")
                                for i, r in enumerate(read_case_validation())],
        "design_requirements": {
            "effect_size": {"type": "two_group_mean", "delta": 0.45, "sd": 0.5, "groups": 2},
            "alpha": 0.05, "power": 0.8, "dropout_rate": 0.1, "min_controls": 2,
        },
        "assumptions": ["procurement and equipment booking waits are assumed parallel to ethics review; the conservative max of booking waits is used",
                        "overhead 5% applies to priced line items only"],
        "missing_info": ["greenhouse bench availability must be confirmed with the facility manager"],
    }


def read_case_validation():
    # keep in sync with make_case(); intentionally derived from the same definitions
    return [
        {"rule_id": "V1", "kind": "budget_le", "text": "total cost must stay within the budget limit"},
        {"rule_id": "V2", "kind": "timeline_le", "text": "total duration must fit the 90-day window"},
        {"rule_id": "V3", "kind": "samples_ge", "target": 48, "text": "at least 48 samples are needed for the assay"},
        {"rule_id": "V4", "kind": "power_ge", "target": 0.8, "text": "planned design must reach 80% power"},
        {"rule_id": "V5", "kind": "param_in_domain", "text": "every parameter must stay in its finite domain"},
        {"rule_id": "V6", "kind": "params_covered", "text": "every finite-domain parameter must be set"},
        {"rule_id": "V7", "kind": "replicates_ge", "target": 6, "text": "at least 6 replicates per group"},
        {"rule_id": "V8", "kind": "controls_ge", "target": 2, "text": "at least 2 control groups"},
        {"rule_id": "V9", "kind": "randomization_present", "text": "randomization must be specified"},
        {"rule_id": "V10", "kind": "assessor_blinding", "text": "assay assessor must be blinded to treatment labels (custom local rule)"},
    ]


def build_review(calcs):
    return {
        "case_id": "SELF-DESIGN-01",
        "objective": "评估内生菌接种（2 水平）× 盐浓度（3 水平）对小麦幼苗地上部干重与叶绿素含量的影响，并在 90 天、60,000 CNY 约束内完成。",
        "testable_question": "在盐浓度为 0/100/200 mM 时，与不接种相比，内生菌接种能否提高小麦地上部干重 0.45 g 以上？",
        "hypothesis": {
            "statement": "接种内生菌在不加盐与盐胁迫条件下均能提高小麦地上部干重，且效应量至少为 0.45 g/株。",
            "null": "接种与不接种的地上部干重均值差为 0。",
            "alternative": "接种组地上部干重均值高于未接种组 0.45 g/株以上。",
            "falsification": "若接种组相对未接种组的干重差 < 0.45 g 且 95% CI 跨 0，则假设被证否。",
        },
        "variables": {
            "independent": [
                {"name": "inoculation", "levels": ["control", "inoculated"], "source_ref": "case.json#candidate_plans[1].factors[0]"},
                {"name": "salt_mM", "levels": [0, 100, 200], "unit": "mM", "source_ref": "case.json#candidate_plans[1].factors[1]"},
            ],
            "dependent": [
                {"name": "shoot_dry_biomass", "metric": "shoot dry biomass per plant (g), day 21"},
                {"name": "leaf_chlorophyll", "metric": "SPAD reading, day 21"},
            ],
            "controlled": [
                {"name": "genotype", "how": "single cultivar (same seed lot)"},
                {"name": "light_hours", "how": "14 h/day in climate chamber"},
                {"name": "chamber_temp_C", "how": "22 °C"},
            ],
            "randomization": "stratified by block (bench position), randomized within block with a fixed seed",
            "blinding": "assay assessor blind to treatment labels; pots coded",
            "blocking": "3 blocks control greenhouse bench position",
        },
        "controls": [
            {"name": "blank substrate (negative control)", "role": "negative", "n_per_group": 12,
             "description": "pots with substrate only, no seedlings: checks contamination"},
            {"name": "salt-free baseline", "role": "baseline", "n_per_group": 8,
             "description": "0 mM NaCl with the same inoculation scheme: reference for salt effect"},
        ],
        "recommended_plan": "v2",
        "plan_verdicts": [
            {"plan_id": "v1", "verdict": "infeasible",
             "blocking_reasons": ["samples required 42 < 48 (V3 samples_ge fails)",
                                  "planned n=6 per group gives ~0.34 power < 0.80 (V4 power_ge fails)"]},
            {"plan_id": "v2", "verdict": "conditionally_feasible",
             "conditions": ["biosafety approval pending (10 d) must be obtained before inoculation",
                            "external spectrophotometer booking (5 d wait) must be reserved"]},
            {"plan_id": "v3", "verdict": "infeasible",
             "blocking_reasons": ["cost 87270 CNY exceeds 60000 limit (budget)",
                                  "light_hours=18 outside domain [12,16]",
                                  "biosafety approval not started",
                                  "120 samples available < 144 required",
                                  "only 1 control group < 2 required",
                                  "randomization not specified (V9)"]},
        ],
        "justification": {
            "why": "v2 is the only plan that meets the pre-specified power (>=0.80), sample (>=48), control (>=2) and domain rules within budget and deadline; it stays conditional only on biosafety approval and the external instrument booking.",
            "tradeoffs": ["v2 costs ~23.4k CNY and ~46 d versus v1's smaller footprint, because v1 cannot reach 80% power or 48 samples",
                          "v3 buys a field extension but exceeds budget, violates the light domain and leaves controls/randomization unspecified"],
            "comparison_matrix": [
                {"criterion": "cost (CNY)", "v1": "11361", "v2": "23394", "v3": "96306"},
                {"criterion": "total duration (d)", "v1": "43", "v2": "46", "v3": ">90"},
                {"criterion": "samples vs available", "v1": "42 vs 48", "v2": "156 vs 200", "v3": "144 vs 120"},
                {"criterion": "power at planned n", "v1": "0.34", "v2": "0.88", "v3": "0.72"},
            ],
        },
        "steps": [
            {"n": 1, "name": "Prepare and autoclave substrate", "action": "autoclave substrate, fill 240 pots in 3 bench blocks and label codes",
             "parameters": "EQ-AUTOCLAVE; substrate bags 30", "duration_days": 5},
            {"n": 2, "name": "Sow and raise seedlings", "action": "sow uniform wheat seeds, thin to one seedling per pot, 14 h light / 22 °C",
             "parameters": "light_hours=14; chamber_temp_C=22", "duration_days": 10},
            {"n": 3, "name": "Inoculate", "action": "apply endophyte inoculant to inoculated pots; apply blank carrier to controls; keep assessor blind",
             "parameters": "inoculum_concentration_cfu_ml=5e6; 4 d", "duration_days": 4},
            {"n": 4, "name": "Salt treatment", "action": "irrigate with 0/100/200 mM NaCl solution for 3 d; randomize positions each block",
             "parameters": "salt_mM ∈ {0,100,200}; 3 d", "duration_days": 3},
            {"n": 5, "name": "Sample and assay", "action": "harvest at day 21, record shoot dry biomass and SPAD, send coded samples to assay",
             "parameters": "sampling_day=21; EQ-READER booking", "duration_days": 2},
        ],
        "decision_criteria": [
            {"metric": "shoot dry biomass difference (inoculated - control)", "threshold": ">= 0.45 g/plant with 95% CI excluding 0",
             "timepoint": "day 21", "action_if_met": "support H1 and proceed to dose-response follow-up",
             "action_if_not_met": "do not claim benefit; inspect block/contamination controls and re-power"},
            {"metric": "contamination in blank substrate (negative control)", "threshold": "0 contaminated pots",
             "timepoint": "every 7 days", "action_if_met": "continue", "action_if_not_met": "discard affected block and repeat"},
        ],
        "risks": [
            {"plan_id": "v2", "risk": "biosafety approval delayed beyond 10 d", "severity": "high",
             "trigger": "approval not received by the planned inoculation date", "mitigation": "submit paperwork before sowing",
             "fallback": "run batch-1 subset only and extend timeline", "escalation": "PI -> biosafety office", "source_ref": "case.json#ethics"},
            {"plan_id": "v2", "risk": "contamination in one bench block", "severity": "medium",
             "trigger": "blank-substrate pots show growth or plates turn turbid", "mitigation": "sterile technique, blank controls per block",
             "fallback": "drop affected block and repeat with spare pots", "escalation": "greenhouse manager"},
            {"plan_id": "v2", "risk": "external spectrophotometer unavailable", "severity": "medium",
             "trigger": "booking queue longer than 5 d", "mitigation": "book early and confirm slot",
             "fallback": "use backup lab or extend sampling within day 21-24", "escalation": "facility manager"},
        ],
        "confirmations": [
            {"item": "Biosafety / ethics approval", "why": "required before inoculation; status pending with 10 d review",
             "who": "institutional biosafety committee (PI submits)", "status": "pending", "condition_code": "C_ETHICS",
             "source_ref": "case.json#ethics"},
            {"item": "Spectrophotometer booking", "why": "external shared instrument with 5 d booking wait", "who": "facility manager",
             "status": "needed", "condition_code": "C_EQUIPMENT_EXTERNAL", "source_ref": "case.json#resources[1]"},
            {"item": "Greenhouse bench allocation", "why": "3 blocks need bench space for ~30 d; not stated in contract",
             "who": "greenhouse manager", "status": "needed"},
            {"item": "Seed lot germination check", "why": "protocol assumes germination >= 80%", "who": "research assistant", "status": "needed",
             "source_ref": "b0001"},
        ],
        "safety": {
            "hazards": ["200 mM NaCl runoff (hypersaline waste)", "biosafety level 1 live inoculant handling"],
            "safety_measures": ["collect salt runoff for disposal", "gloves/lab coat, autoclave waste", "label pots by code"],
            "requires_training": ["biosafety level 1 training", "autoclave operation"],
            "expert_confirmation": ["biosafety officer for inoculant", "greenhouse manager for bench safety"],
        },
        "custom_validation": [
            {"rule_id": "V10", "pass": True, "actual": "pots coded; assessor has no access to treatment key",
             "note": "blinding implemented by coding; unblinding only after assay export", "source_ref": "b0001"}
        ],
        "missing_info": ["greenhouse bench availability not stated in the contract",
                         "germination rate of the seed lot is assumed >= 80% (protocol)"],
        "limitations": ["effect-size assumption (delta 0.45, sd 0.5) comes from the supplied protocol; a pilot may be needed",
                        "timeline uses conservative parallel-wait assumptions; actual booking may differ",
                        "biosafety status is pending at analysis time; recommendation is conditional"],
        "run_notes": {"partial": False},
    }


def run_cmd(args, expect=0):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != expect:
        raise AssertionError(f"cmd failed rc={r.returncode} (expected {expect}): {' '.join(map(str, args))}\nSTDOUT:\n{r.stdout[-2000:]}\nSTDERR:\n{r.stderr[-2000:]}")
    return r


def copy_work(src: Path, dst: Path):
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for name in ("blocks.json", "materials.txt", "materials.json", "doc_index.json", "input_manifest.json",
                 "case.pretty.json", "case_facts.txt", "draft_design_input.json"):
        if (src / name).exists():
            shutil.copy2(src / name, dst / name)
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=None)
    ap.add_argument("--examples-dir", default=None)
    a = ap.parse_args()
    tmp_root = Path(a.work) if a.work else Path(tempfile.mkdtemp(prefix="design-selfcheck-"))
    if tmp_root.exists():
        shutil.rmtree(tmp_root)
    tmp_root.mkdir(parents=True)
    inp, work, out = tmp_root / "input", tmp_root / "work", tmp_root / "output"
    make_case(inp)

    results = []

    def check(name, cond, detail=""):
        results.append({"name": name, "ok": bool(cond), "detail": detail})
        print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))

    # --- positive pipeline
    run_cmd([sys.executable, str(HERE / "probe_env.py"), "--work", str(work), "--input", str(inp)])
    run_cmd([sys.executable, str(HERE / "discover_input.py"), "--input", str(inp), "--work", str(work)])
    man = read_json(work / "input_manifest.json")
    check("discover: case_id", man["case_id"] == "SELF-DESIGN-01")
    check("discover: contract mapped", "result" in man["output_contract"], str(man["output_contract"]))
    run_cmd([sys.executable, str(HERE / "extract_docs.py"), "--input", str(inp), "--work", str(work)])
    draft = read_json(work / "draft_design_input.json")
    check("extract: blocks", len(read_json(work / "blocks.json")) >= 1)
    check("draft: candidates detected", len(draft.get("candidates") or []) >= 3, str(len(draft.get("candidates") or [])))
    check("draft: resources detected", len(draft.get("resources") or []) >= 3)
    check("draft: price items detected", len(draft.get("price_items") or []) >= 3)
    check("draft: domains detected", len(draft.get("parameter_domains") or []) >= 5)
    check("draft: validation detected", len(draft.get("required_validation") or []) >= 5)

    di = build_design_input()
    di.pop("candidates", None)
    di["candidates"] = [
        {"plan_id": "v1", "label": plan_v1()["label"], "factors": plan_v1()["factors"], "replicates_per_group": 6, "blocks": 1,
         "parameters": plan_v1()["parameters"], "sample_availability": {"available": 48, "unit": "pots"},
         "line_items": plan_v1()["line_items"], "steps": plan_v1()["steps"], "control_groups": plan_v1()["control_groups"],
         "variables": plan_v1()["variables"], "risks": plan_v1()["risks"], "ethics": plan_v1()["ethics"],
         "source_ref": "case.json#candidate_plans[0]"},
        {"plan_id": "v2", "label": plan_v2()["label"], "factors": plan_v2()["factors"], "replicates_per_group": 8, "blocks": 3,
         "parameters": plan_v2()["parameters"], "sample_availability": {"available": 200, "unit": "pots"},
         "line_items": plan_v2()["line_items"], "steps": plan_v2()["steps"], "control_groups": plan_v2()["control_groups"],
         "variables": plan_v2()["variables"], "risks": plan_v2()["risks"], "ethics": plan_v2()["ethics"],
         "source_ref": "case.json#candidate_plans[1]"},
        {"plan_id": "v3", "label": plan_v3()["label"], "factors": plan_v3()["factors"], "replicates_per_group": 6, "blocks": 4,
         "parameters": plan_v3()["parameters"], "sample_availability": {"available": 120, "unit": "pots"},
         "line_items": plan_v3()["line_items"], "steps": plan_v3()["steps"], "control_groups": plan_v3()["control_groups"],
         "variables": plan_v3()["variables"], "risks": plan_v3()["risks"], "ethics": plan_v3()["ethics"],
         "source_ref": "case.json#candidate_plans[2]"},
    ]
    write_json(work / "design_input.json", di)
    run_cmd([sys.executable, str(HERE / "design_calc.py"), "--work", str(work)])
    calcs = read_json(work / "calculations.json")
    by = {p["plan_id"]: p for p in calcs["plans"]}
    v1, v2, v3 = by["v1"], by["v2"], by["v3"]
    check("calc: 3 plans", len(by) == 3)
    check("calc: v1 samples 42", v1["checks"]["samples"]["required"] == 42, str(v1["checks"]["samples"]))
    v1_fail = {v["rule_id"] for v in v1["checks"]["validations"] if v.get("status") == "fail"}
    check("calc: v1 infeasible (V3 samples + V4 power)", v1["verdict"] == "infeasible" and
          "B_VALIDATION" in {b["code"] for b in v1["blockers"]} and {"V3", "V4"} <= v1_fail,
          str(v1["blockers"]) + " " + str(v1_fail))
    exp_v2_sub = 20 * 500 + 240 * 2 + 2 * 300 + 30 * 40 + 4 * 2500
    check("calc: v2 budget arithmetic", abs(v2["checks"]["budget"]["total"] - exp_v2_sub * 1.05) < 0.01,
          f"{v2['checks']['budget']['total']} vs {exp_v2_sub*1.05}")
    check("calc: v2 timeline 46/90", v2["checks"]["timeline"]["total_days"] == 46 and v2["checks"]["timeline"]["allowed_days"] == 90,
          json.dumps(v2["checks"]["timeline"]))
    check("calc: v2 samples 156/200", v2["checks"]["samples"]["required"] == 156 and v2["checks"]["samples"]["available"] == 200,
          str(v2["checks"]["samples"]))
    pw = v2["checks"]["power"]
    check("calc: v2 power >=0.80 with n=24", pw["n_per_group_used"] == 24 and pw["achieved_power"] >= 0.8 and pw["adequate"],
          json.dumps(pw))
    check("calc: v2 required n/group 20 (23 with dropout)", pw["required_n_per_group"] == 20 and pw["required_n_per_group_dropout_adjusted"] == 23,
          json.dumps(pw))
    check("calc: v2 conditionally feasible (ethics+external)", v2["verdict"] == "conditionally_feasible" and
          {"C_ETHICS", "C_EQUIPMENT_EXTERNAL"} <= {c["code"] for c in v2["conditions"]}, str(v2["conditions"]))
    check("calc: v3 infeasible (budget+param+ethics+samples+controls)",
          v3["verdict"] == "infeasible" and
          {"B_BUDGET", "B_PARAM", "B_ETHICS", "B_SAMPLES", "B_CONTROLS"} <= {b["code"] for b in v3["blockers"]},
          str([b["code"] for b in v3["blockers"]]))
    check("calc: validation V10 manual", any(v["status"] == "manual" for v in v2["checks"]["validations"]))

    review = build_review(calcs)
    write_json(work / "design_review.json", review)
    run_cmd([sys.executable, str(HERE / "validate_design.py"), "--work", str(work)])
    val = read_json(work / "validation.json")
    check("validate: PASS", val["ok"], json.dumps(val.get("errors"), ensure_ascii=False)[:700])
    check("validate: recommended conditionally_feasible", val["recommended"] == "v2" and val["recommended_verdict"] == "conditionally_feasible")
    run_cmd([sys.executable, str(HERE / "assemble_outputs.py"), "--input", str(inp), "--work", str(work), "--output", str(out)])
    names = {p.name for p in out.iterdir() if p.is_file()}
    for need in ("design_report.md", "result.json", "design_plan.json", "comparison.json", "calculations.json",
                 "risks.json", "confirmations.json", "evidence.json", "checklist.json"):
        check(f"assemble: {need}", need in names and (out / need).stat().st_size > 0)
    res = read_json(out / "result.json")
    check("result: status ok", res["status"] == "ok", res.get("status"))
    check("result: recommended v2", res["recommended_plan"] == "v2" and res["recommended_verdict"] == "conditionally_feasible")
    for f in ("case_id", "status", "result", "evidence", "uncertainties", "source_locations"):
        check(f"result: contract field {f}", f in res)
    check("result: contract outputs exist", all((out / f).exists() for f in res.get("outputs", {}).values()))
    rep = (out / "design_report.md").read_text()
    for sec in ("## 摘要", "## 1.", "## 2.", "## 3.", "## 4.", "## 5.", "## 6.", "## 7.", "## 8.", "## 9.", "## 10."):
        check(f"report: section {sec}", sec in rep)
    check("report: formula text", "critical_path 24 + procurement 7 + booking 5 + ethics 10 = 46" in rep, "formula missing")
    check("report: recommended conditional", "conditionally_feasible" in rep)
    check("report: risk/confirmation/safety sections filled", "Biosafety / ethics approval" in rep and "Biosafety" in rep)
    ckl = read_json(out / "checklist.json")
    check("checklist: 7+ constraint rows", len(ckl["constraints"]) >= 7, str(len(ckl["constraints"])))
    cmp_doc = read_json(out / "comparison.json")
    check("comparison: 3 candidates with verdicts", len(cmp_doc["candidates"]) == 3 and all(c.get("verdict") for c in cmp_doc["candidates"]))
    rk = read_json(out / "risks.json")
    check("risks: 3 risks + safety", len(rk["risks"]) == 3 and rk["safety"].get("safety_measures"))
    ev = read_json(out / "evidence.json")
    check("evidence: refs collected", ev["n_refs"] >= 15, str(ev["n_refs"]))

    def mutate(name, fn, expect_codes, expect_ok=False, recalc=False, di_mut=None):
        neg = copy_work(work, tmp_root / ("neg_" + name))
        for f in ("design_input.json", "design_review.json", "calculations.json"):
            if (work / f).exists():
                shutil.copy2(work / f, neg / f)
        d2 = json.loads(json.dumps(di))
        r2 = json.loads(json.dumps(review))
        if di_mut:
            di_mut(d2)
            write_json(neg / "design_input.json", d2)
            if recalc:
                run_cmd([sys.executable, str(HERE / "design_calc.py"), "--work", str(neg)])
        if fn:
            fn(d2, r2)
            write_json(neg / "design_review.json", r2)
        if json.dumps(d2, sort_keys=True) != json.dumps(di, sort_keys=True) and not recalc:
            write_json(neg / "design_input.json", d2)
        res_ = run_validation(neg)
        codes = {e["code"] for e in res_["errors"]}
        ok = all(c in codes for c in expect_codes) and res_["ok"] == expect_ok
        check(f"negative[{name}] -> {expect_codes}", ok, f"got {sorted(codes)}")
        return res_

    def pv(r2, pid):
        return next(x for x in r2["plan_verdicts"] if x["plan_id"] == pid)

    mutate("verdict_conflict", lambda d, r: pv(r, "v1").__setitem__("verdict", "conditionally_feasible"), ["E_VERDICT_CONFLICT"])
    mutate("recommend_infeasible", lambda d, r: r.__setitem__("recommended_plan", "v1"), ["E_RECOMMEND_INFEASIBLE"])
    mutate("one_control", lambda d, r: r.__setitem__("controls", r["controls"][:1]), ["E_CONTROLS"])
    mutate("high_risk_no_fallback", lambda d, r: r["risks"][0].__setitem__("fallback", ""), ["E_RISKS"])
    mutate("no_null_hypothesis", lambda d, r: r["hypothesis"].__setitem__("null", ""), ["E_HYPOTHESIS"])
    mutate("no_independent", lambda d, r: r["variables"].__setitem__("independent", []), ["E_VARIABLES"])
    mutate("bad_review_ref", lambda d, r: r["confirmations"][0].__setitem__("source_ref", "case.json#nope[3]"), ["E_REVIEW_REF"])
    mutate("bad_input_ref", lambda d, r: d["candidates"][1].__setitem__("source_ref", "case.json#missing"), ["E_INPUT_REF"])
    mutate("custom_conflict", lambda d, r: r["custom_validation"].append(
        {"rule_id": "V2", "pass": False, "actual": ">90 d", "note": "claimed overrun"}), ["E_CUSTOM_CONFLICT"])
    mutate("custom_missing", lambda d, r: r.__setitem__("custom_validation", []), ["E_CUSTOM_MISSING"])
    mutate("no_ethics_confirmation", lambda d, r: r.__setitem__("confirmations", [c for c in r["confirmations"] if c.get("condition_code") != "C_ETHICS"]),
           ["E_CONFIRM_ETHICS"])
    mutate("no_safety", lambda d, r: r.pop("safety", None), ["E_SAFETY"])
    mutate("decision_no_alt_action", lambda d, r: r["decision_criteria"][0].pop("action_if_not_met", None), ["E_DECISION"])
    mutate("steps_too_few", lambda d, r: r.__setitem__("steps", r["steps"][:2]), ["E_STEPS"])
    mutate("verdict_missing_plan", lambda d, r: r["plan_verdicts"].pop(2), ["E_VERDICTS"])
    mutate("conditional_no_conditions", lambda d, r: (r["plan_verdicts"][1].pop("conditions", None)), ["E_CONDITIONS"])
    mutate("matrix_missing_candidates", lambda d, r: r["justification"].__setitem__(
        "comparison_matrix", [{"criterion": "cost"}, {"criterion": "time"}]), ["E_MATRIX"])
    mutate("missing_info_empty", lambda d, r: r.__setitem__("missing_info", []), ["E_MISSING_INFO"])
    mutate("no_risks_for_recommended", lambda d, r: r.__setitem__("risks", [x for x in r["risks"] if x.get("plan_id") != "v2"]),
           ["E_RISKS"])
    mutate("safety_hazard_no_expert", lambda d, r: r["safety"].__setitem__("expert_confirmation", []), ["E_SAFETY"])

    # arithmetic-driven: make v2 exceed budget by raising kit price
    def _raise_price(d):
        d["candidates"][1]["line_items"][4]["unit_price"] = 30000
    mutate("v2_over_budget_recalc", None, ["E_RECOMMEND_INFEASIBLE"], recalc=True, di_mut=_raise_price)
    # domain-driven: v2 light_hours out of domain
    def _bad_light(d):
        d["candidates"][1]["parameters"]["light_hours"] = 20
    mutate("v2_domain_violation_recalc", None, ["E_RECOMMEND_INFEASIBLE"], recalc=True, di_mut=_bad_light)

    # --- missing input / review paths
    working = copy_work(work, tmp_root / "noinputs")
    out2 = tmp_root / "out_noinputs"
    run_cmd([sys.executable, str(HERE / "assemble_outputs.py"), "--input", str(inp), "--work", str(working), "--output", str(out2)])
    res2 = read_json(out2 / "result.json")
    check("missing analysis: status failed (no candidates)", res2["status"] == "failed", res2.get("status"))
    check("missing analysis: honest errors", {e["code"] for e in res2["validation"]["errors"]} >= {"E_INPUT_MISSING", "E_REVIEW_MISSING", "E_CALC_MISSING"})
    check("missing analysis: report still written", (out2 / "design_report.md").exists())

    # determinism of recomputation
    import importlib
    sys.path.insert(0, str(HERE))
    import design_calc
    c1 = design_calc.compute_plan(di["candidates"][1], 1, di, di["contracts"], di["parameter_domains"], di["required_validation"], di["design_requirements"])
    c2 = design_calc.compute_plan(di["candidates"][1], 1, di, di["contracts"], di["parameter_domains"], di["required_validation"], di["design_requirements"])
    check("determinism: recomputation identical", json.dumps(c1, sort_keys=True) == json.dumps(c2, sort_keys=True))

    n_ok = sum(1 for x in results if x["ok"])
    print(f"RESULT: {'PASS' if n_ok == len(results) else 'FAIL'} ({n_ok}/{len(results)} checks)")
    write_json(tmp_root / "selfcheck_results.json", {"ok": n_ok == len(results), "checks": results})

    if a.examples_dir:
        exd = Path(a.examples_dir)
        syn, eo = exd / "synthetic_case", exd / "example_output"
        for d in (syn, eo):
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True)
        for f in ("case.json", "task.md", "protocol.txt"):
            shutil.copy2(inp / f, syn / f)
        for p in out.iterdir():
            if p.is_file():
                shutil.copy2(p, eo / p.name)
        shutil.copy2(work / "design_input.json", eo / "design_input.input.example.json")
        shutil.copy2(work / "design_review.json", eo / "design_review.input.example.json")
        shutil.copy2(work / "validation.json", eo / "validation.output.example.json")
        write_text(exd / "README.md",
                   "# 示例（合成自检案例，非正式案例答案）\n\n"
                   "- `synthetic_case/`：自造的虚构小麦盐胁迫 × 内生菌接种温室析因实验（3 个候选方案 v1/v2/v3、资源/价格/预约/伦理契约、"
                   "有限参数域、10 条必需验证含 1 条本地自定义规则、效应量/功效要求）+ 协议摘录。\n"
                   "- `example_output/`：本 Skill 在该合成案例上的**示例输出**（`case_id=SELF-DESIGN-01`，不是正式案例结果），"
                   "由 `scripts/selfcheck.py` 生成；`*.input.example.json` 为 Agent 按 schema 写入的输入。\n\n"
                   "复现：`python3 scripts/selfcheck.py --work /tmp/design-selfcheck`\n")
    sys.exit(0 if n_ok == len(results) else 1)


if __name__ == "__main__":
    main()
