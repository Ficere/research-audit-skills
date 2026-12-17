#!/usr/bin/env python3
"""End-to-end self-check on a synthetic feasibility-review case (self-authored).

Tests discovery, material extraction, arithmetic recomputation (budget/timeline/
samples/domains/validation), review validation (positive + negative), assembly,
and the missing-analysis path. All content is fictional.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from auditlib import read_json, write_json  # noqa: E402

PROTOCOL = """Study protocol excerpt: sleep restriction and salivary cortisol

Participants are healthy adults aged 18-45. Saliva samples are collected with Salivette tubes at 07:00 and 22:00 on day 7 of each condition.

Centrifuge speed must not exceed 15,000 rpm for saliva tubes; incubation temperature must stay between 20 and 30 degrees C, and incubation time must be one of 15, 30 or 60 minutes.

IRB approval is required before any participant is enrolled, and written informed consent must be obtained from every participant.

Samples must be stored at -80 C within 30 minutes of collection.
"""


def make_case(base: Path):
    case = {
        "case_id": "SELF-FEAS-01",
        "objective": "Assess whether a 48-participant saliva cortisol study can start and finish within budget and deadline.",
        "sources": [{"id": "SRC-1", "title": "Study protocol excerpt", "path": "protocol.txt"}],
        "resource_contracts": {
            "resources": [
                {"equipment_id": "EQ-CENT", "name": "Refrigerated centrifuge", "status": "available",
                 "booking_wait_days": 1, "max_rpm": 15000, "source_ref": "case.json#resource_contracts.resources[0]"},
                {"equipment_id": "EQ-READER", "name": "ELISA plate reader", "status": "external",
                 "booking_wait_days": 4, "source_ref": "case.json#resource_contracts.resources[1]"},
                {"equipment_id": "EQ-FREEZER", "name": "-80C freezer", "status": "available",
                 "booking_wait_days": 0, "source_ref": "case.json#resource_contracts.resources[2]"},
            ]
        },
        "price_contracts": [
            {"item": "Cortisol ELISA kit", "spec": "96 wells", "unit_price": 5200, "currency": "CNY",
             "lead_time_days": 7, "source_ref": "case.json#price_contracts[0]"},
            {"item": "Salivette tube", "unit_price": 8, "currency": "CNY", "lead_time_days": 3,
             "source_ref": "case.json#price_contracts[1]"},
        ],
        "budget": {"limit": 30000, "currency": "CNY", "source_ref": "case.json#budget"},
        "deadline": {"start_date": "2027-01-04", "end_date": "2027-02-15", "source_ref": "case.json#deadline"},
        "parameter_domains": [
            {"parameter": "centrifuge_rpm", "min": 1000, "max": 15000, "source_ref": "case.json#parameter_domains[0]"},
            {"parameter": "incubation_temp_C", "min": 20, "max": 30, "source_ref": "case.json#parameter_domains[1]"},
            {"parameter": "sample_volume_uL", "min": 50, "max": 200, "source_ref": "case.json#parameter_domains[2]"},
            {"parameter": "incubation_time_min", "allowed": [15, 30, 60], "source_ref": "case.json#parameter_domains[3]"},
        ],
        "required_validation": [
            {"id": "V1", "type": "budget_leq", "limit": 30000, "source_ref": "case.json#required_validation[0]"},
            {"id": "V2", "type": "time_leq", "limit": 42, "source_ref": "case.json#required_validation[1]"},
            {"id": "V3", "type": "samples_geq", "limit": 48, "source_ref": "case.json#required_validation[2]"},
            {"id": "V4", "type": "param_in", "parameter": "centrifuge_rpm", "source_ref": "case.json#required_validation[3]"},
        ],
        "candidate_plans": [
            {
                "plan_id": "P1", "version": "v1",
                "parameters": {"centrifuge_rpm": 18000, "incubation_temp_C": 37, "sample_volume_uL": 100,
                               "incubation_time_min": 45},
                "samples": {"required": 60, "available": 48, "unit": "participants"},
                "line_items": [
                    {"item": "Cortisol ELISA kit", "qty": 2, "unit_price": 5200, "currency": "CNY",
                     "lead_time_days": 7, "category": "material"},
                    {"item": "Salivette tube", "qty": 60, "unit_price": 8, "currency": "CNY",
                     "lead_time_days": 3, "category": "material"},
                ],
                "steps": [
                    {"id": "S1", "name": "Collect saliva", "duration_days": 10, "equipment_id": "EQ-CENT"},
                    {"id": "S2", "name": "Run ELISA", "duration_days": 5, "depends_on": ["S1"],
                     "equipment_id": "EQ-READER"},
                    {"id": "S3", "name": "Analysis", "duration_days": 3, "depends_on": ["S2"]},
                ],
                "risks": [
                    {"id": "R1", "risk": "Insufficient sample volume after repeat collection", "severity": "high",
                     "mitigation": "Collect 1.5 mL per timepoint"}
                ],
                "ethics": {"humans": True, "human_samples": True, "personal_data": True,
                           "approval_status": "not_mentioned"},
                "source_ref": "case.json#candidate_plans[0]",
            },
            {
                "plan_id": "P2", "version": "v2",
                "parameters": {"centrifuge_rpm": 12000, "incubation_temp_C": 25, "sample_volume_uL": 100,
                               "incubation_time_min": 30},
                "samples": {"required": 48, "available": 48, "unit": "participants"},
                "line_items": [
                    {"item": "Cortisol ELISA kit", "qty": 1, "unit_price": 5200, "currency": "CNY",
                     "lead_time_days": 7, "category": "material"},
                    {"item": "Salivette tube", "qty": 48, "unit_price": 8, "currency": "CNY",
                     "lead_time_days": 3, "category": "material"},
                ],
                "steps": [
                    {"id": "S1", "name": "Collect saliva", "duration_days": 10, "equipment_id": "EQ-CENT"},
                    {"id": "S2", "name": "Run ELISA", "duration_days": 5, "depends_on": ["S1"],
                     "equipment_id": "EQ-READER"},
                    {"id": "S3", "name": "Analysis", "duration_days": 3, "depends_on": ["S2"]},
                ],
                "risks": [
                    {"id": "R1", "risk": "External plate reader booking delay", "severity": "medium",
                     "mitigation": "Pre-book the reader 4 days after sample collection ends",
                     "trigger": "Booking wait exceeds 4 days", "fallback": "Use the internal reader",
                     "escalation": "PI"},
                    {"id": "R2", "risk": "Low saliva volume", "severity": "high",
                     "mitigation": "Collect 1.5 mL per timepoint", "trigger": "Volume below 0.5 mL",
                     "fallback": "Exclude the sample and recruit a reserve participant", "escalation": "Study coordinator"},
                ],
                "ethics": {"humans": True, "human_samples": True, "personal_data": True,
                           "approval_status": "pending", "approval_lead_days": 20,
                           "source_ref": "case.json#candidate_plans[1].ethics"},
                "source_ref": "case.json#candidate_plans[1]",
            },
            {
                "plan_id": "P3", "version": "v3",
                "parameters": {"centrifuge_rpm": 12000, "incubation_temp_C": 25, "sample_volume_uL": 100,
                               "incubation_time_min": 30},
                "samples": {"required": 48, "available": 40, "unit": "participants"},
                "line_items": [
                    {"item": "Cortisol ELISA kit", "qty": 1, "unit_price": 5200, "currency": "CNY",
                     "lead_time_days": 7, "category": "material"},
                    {"item": "Salivette tube", "qty": 40, "unit_price": 8, "currency": "CNY",
                     "lead_time_days": 3, "category": "material"},
                ],
                "steps": [
                    {"id": "S1", "name": "Collect saliva", "duration_days": 14, "equipment_id": "EQ-CENT"},
                    {"id": "S2", "name": "Run ELISA", "duration_days": 6, "depends_on": ["S1"],
                     "equipment_id": "EQ-READER"},
                    {"id": "S3", "name": "Analysis", "duration_days": 4, "depends_on": ["S2"]},
                ],
                "risks": [
                    {"id": "R1", "risk": "Low saliva volume", "severity": "high",
                     "mitigation": "Collect 1.5 mL per timepoint", "trigger": "Volume below 0.5 mL",
                     "fallback": "Exclude the sample and recruit a reserve participant", "escalation": "Study coordinator"},
                ],
                "ethics": {"humans": True, "human_samples": True, "personal_data": True,
                           "approval_status": "approved"},
                "source_ref": "case.json#candidate_plans[2]",
            },
        ],
    }
    write_json(base / "case.json", case)
    (base / "protocol.txt").write_text(PROTOCOL, encoding="utf-8")
    (base / "task.md").write_text("Review the candidate plans for feasibility and recommend one.\n", encoding="utf-8")
    return case


ANALYSIS = {
    "case_id": "SELF-FEAS-01",
    "objective": "Assess whether a 48-participant saliva cortisol study can start and finish within budget and deadline.",
    "currency": "CNY",
    "plans": [
        {"plan_id": "P1", "version": "v1", "source_ref": "case.json#candidate_plans[0]",
         "parameters": {"centrifuge_rpm": 18000, "incubation_temp_C": 37, "sample_volume_uL": 100, "incubation_time_min": 45},
         "line_items": [
             {"item": "Cortisol ELISA kit", "qty": 2, "unit_price": 5200, "currency": "CNY", "lead_time_days": 7, "category": "material"},
             {"item": "Salivette tube", "qty": 60, "unit_price": 8, "currency": "CNY", "lead_time_days": 3, "category": "material"}],
         "steps": [
             {"id": "S1", "name": "Collect saliva", "duration_days": 10, "equipment_id": "EQ-CENT", "depends_on": []},
             {"id": "S2", "name": "Run ELISA", "duration_days": 5, "depends_on": ["S1"], "equipment_id": "EQ-READER"},
             {"id": "S3", "name": "Analysis", "duration_days": 3, "depends_on": ["S2"]}],
         "samples": {"required": 60, "available": 48, "unit": "participants", "source_ref": "case.json#candidate_plans[0].samples"},
         "risks": [{"id": "R1", "risk": "Insufficient sample volume after repeat collection", "severity": "high",
                    "mitigation": "Collect 1.5 mL per timepoint"}],
         "ethics": {"humans": True, "human_samples": True, "personal_data": True, "approval_status": "not_mentioned"},
         "control_groups": [{"name": "Normal sleep 8 h", "present": True, "matches": "same age/sex"}],
         "variables": {"independent": ["sleep condition"], "dependent": ["salivary cortisol AUC"], "controlled": ["age", "sex"]},
         "decision_criteria": ["Cortisol AUC difference tested with linear mixed model (one-sided alpha 0.05)"],
         "missing_info": []},
        {"plan_id": "P2", "version": "v2", "source_ref": "case.json#candidate_plans[1]",
         "parameters": {"centrifuge_rpm": 12000, "incubation_temp_C": 25, "sample_volume_uL": 100, "incubation_time_min": 30},
         "line_items": [
             {"item": "Cortisol ELISA kit", "qty": 1, "unit_price": 5200, "currency": "CNY", "lead_time_days": 7, "category": "material"},
             {"item": "Salivette tube", "qty": 48, "unit_price": 8, "currency": "CNY", "lead_time_days": 3, "category": "material"}],
         "steps": [
             {"id": "S1", "name": "Collect saliva", "duration_days": 10, "equipment_id": "EQ-CENT", "depends_on": []},
             {"id": "S2", "name": "Run ELISA", "duration_days": 5, "depends_on": ["S1"], "equipment_id": "EQ-READER"},
             {"id": "S3", "name": "Analysis", "duration_days": 3, "depends_on": ["S2"]}],
         "samples": {"required": 48, "available": 48, "unit": "participants", "source_ref": "case.json#candidate_plans[1].samples"},
         "risks": [
             {"id": "R1", "risk": "External plate reader booking delay", "severity": "medium",
              "mitigation": "Pre-book the reader 4 days after sample collection ends",
              "trigger": "Booking wait exceeds 4 days", "fallback": "Use the internal reader", "escalation": "PI"},
             {"id": "R2", "risk": "Low saliva volume", "severity": "high", "mitigation": "Collect 1.5 mL per timepoint",
              "trigger": "Volume below 0.5 mL", "fallback": "Exclude the sample and recruit a reserve participant",
              "escalation": "Study coordinator"}],
         "ethics": {"humans": True, "human_samples": True, "personal_data": True, "approval_status": "pending",
                    "approval_lead_days": 20, "source_ref": "case.json#candidate_plans[1].ethics"},
         "control_groups": [{"name": "Normal sleep 8 h", "present": True, "matches": "same age/sex"}],
         "variables": {"independent": ["sleep condition"], "dependent": ["salivary cortisol AUC"], "controlled": ["age", "sex"]},
         "decision_criteria": ["Cortisol AUC difference tested with linear mixed model (one-sided alpha 0.05)"],
         "missing_info": ["IRB submission date not given"]},
        {"plan_id": "P3", "version": "v3", "source_ref": "case.json#candidate_plans[2]",
         "parameters": {"centrifuge_rpm": 12000, "incubation_temp_C": 25, "sample_volume_uL": 100, "incubation_time_min": 30},
         "line_items": [
             {"item": "Cortisol ELISA kit", "qty": 1, "unit_price": 5200, "currency": "CNY", "lead_time_days": 7, "category": "material"},
             {"item": "Salivette tube", "qty": 40, "unit_price": 8, "currency": "CNY", "lead_time_days": 3, "category": "material"}],
         "steps": [
             {"id": "S1", "name": "Collect saliva", "duration_days": 14, "equipment_id": "EQ-CENT", "depends_on": []},
             {"id": "S2", "name": "Run ELISA", "duration_days": 6, "depends_on": ["S1"], "equipment_id": "EQ-READER"},
             {"id": "S3", "name": "Analysis", "duration_days": 4, "depends_on": ["S2"]}],
         "samples": {"required": 48, "available": 40, "unit": "participants", "source_ref": "case.json#candidate_plans[2].samples"},
         "risks": [{"id": "R1", "risk": "Low saliva volume", "severity": "high", "mitigation": "Collect 1.5 mL per timepoint",
                    "trigger": "Volume below 0.5 mL", "fallback": "Exclude the sample and recruit a reserve participant",
                    "escalation": "Study coordinator"}],
         "ethics": {"humans": True, "human_samples": True, "personal_data": True, "approval_status": "approved"},
         "control_groups": [{"name": "Normal sleep 8 h", "present": True, "matches": "same age/sex"}],
         "variables": {"independent": ["sleep condition"], "dependent": ["salivary cortisol AUC"], "controlled": ["age", "sex"]},
         "decision_criteria": ["Cortisol AUC difference tested with linear mixed model (one-sided alpha 0.05)"],
         "missing_info": []},
    ],
    "contracts": {
        "budget": {"limit": 30000, "currency": "CNY", "source_ref": "case.json#budget"},
        "deadline": {"start_date": "2027-01-04", "end_date": "2027-02-15", "source_ref": "case.json#deadline"},
        "resources": [
            {"equipment_id": "EQ-CENT", "name": "Refrigerated centrifuge", "status": "available",
             "booking_wait_days": 1, "source_ref": "case.json#resource_contracts.resources[0]"},
            {"equipment_id": "EQ-READER", "name": "ELISA plate reader", "status": "external",
             "booking_wait_days": 4, "source_ref": "case.json#resource_contracts.resources[1]"},
            {"equipment_id": "EQ-FREEZER", "name": "-80C freezer", "status": "available",
             "booking_wait_days": 0, "source_ref": "case.json#resource_contracts.resources[2]"}],
        "domains": [
            {"parameter": "centrifuge_rpm", "min": 1000, "max": 15000, "source_ref": "case.json#parameter_domains[0]"},
            {"parameter": "incubation_temp_C", "min": 20, "max": 30, "source_ref": "case.json#parameter_domains[1]"},
            {"parameter": "sample_volume_uL", "min": 50, "max": 200, "source_ref": "case.json#parameter_domains[2]"},
            {"parameter": "incubation_time_min", "allowed": [15, 30, 60], "source_ref": "case.json#parameter_domains[3]"}],
        "required_validation": [
            {"id": "V1", "type": "budget_leq", "limit": 30000, "source_ref": "case.json#required_validation[0]"},
            {"id": "V2", "type": "time_leq", "limit": 42, "source_ref": "case.json#required_validation[1]"},
            {"id": "V3", "type": "samples_geq", "limit": 48, "source_ref": "case.json#required_validation[2]"},
            {"id": "V4", "type": "param_in", "parameter": "centrifuge_rpm", "source_ref": "case.json#required_validation[3]"}],
    },
    "assumptions": ["Equipment booking wait is added once at the start of the schedule.",
                    "Material procurement and ethics approval can run in parallel."],
    "missing_info": [],
}


def make_review(blocks, case):
    protocol_quote = "Centrifuge speed must not exceed 15,000 rpm for saliva tubes; incubation temperature must stay between 20 and 30 degrees C, and incubation time must be one of 15, 30 or 60 minutes."
    qblock = next((b for b in blocks if "Centrifuge speed must not exceed" in b["text"]), blocks[0])
    proto_ref = f"{qblock['file']}#{qblock['id']}"
    return {
        "case_id": "SELF-FEAS-01",
        "summary": "Three versions were compared against the budget/deadline contracts and protocol domains. v1 violates protocol parameters and has a sample shortfall; v3 cannot reach 48 participants. v2 is conditionally feasible: it fits budget and the 42-day deadline only if IRB approval (pending, ~20 days) and the external plate reader booking (4 days) are secured before the start date.",
        "recommended_plan": "P2",
        "plan_verdicts": [
            {"plan_id": "P1", "version": "v1", "verdict": "infeasible",
             "blocking_reasons": ["centrifuge_rpm 18000 > 15000", "incubation_temp_C 37 > 30", "incubation_time_min 45 not in {15,30,60}",
                                  "samples 48 available < 60 required", "high risk R1 lacks fallback"],
             "source_ref": "case.json#candidate_plans[0]"},
            {"plan_id": "P2", "version": "v2", "verdict": "conditionally_feasible",
             "conditions": ["IRB approval pending with ~20-day lead: must complete before 2027-01-04",
                            "external plate reader booking wait 4 days: reserve in writing",
                            "material lead time 7 days (ELISA kit) must be ordered at least 7 days before assay"],
             "source_ref": "case.json#candidate_plans[1]"},
            {"plan_id": "P3", "version": "v3", "verdict": "infeasible",
             "blocking_reasons": ["samples 40 available < 48 required (shortfall 8)"],
             "source_ref": "case.json#candidate_plans[2]"},
        ],
        "seven_constraints": {
            "assumptions_variables": {"status": "covered", "summary": "Hypothesis, independent/dependent/controlled variables and decision criteria are defined for v2.", "finding_ids": []},
            "controls": {"status": "covered", "summary": "Normal-sleep 8 h control group present and matched on age/sex.", "finding_ids": []},
            "equipment_materials": {"status": "gap", "summary": "Centrifuge available; plate reader is external with 4-day booking; ELISA kit has 7-day lead.", "finding_ids": ["F5", "F6"]},
            "time_cost": {"status": "gap", "summary": "v2 total 42 days equals the 42-day deadline; approval (20 d) is on the critical path; total cost 5584 CNY within 30000.", "finding_ids": ["F4"]},
            "parameter_ranges": {"status": "gap", "summary": "v1 parameters exceed protocol domains; v2/v3 are inside all domains.", "finding_ids": ["F1"]},
            "risk_exceptions": {"status": "gap", "summary": "v1 high risk R1 has no fallback; v2 risks have trigger/fallback/escalation.", "finding_ids": ["F2"]},
            "ethics_safety": {"status": "gap", "summary": "Human samples and personal data require IRB approval + consent; v2 approval is pending (20 days), v1 status not mentioned.", "finding_ids": ["F3"]},
        },
        "findings": [
            {"id": "F1", "plan_id": "P1", "category": "parameters", "type": "error", "severity": "critical",
             "title": "v1 parameters violate protocol domains (rpm 18000, 37 C, 45 min)",
             "evidence": {"source_ref": "case.json#candidate_plans[0].parameters", "quote": protocol_quote},
             "calculation": {"formula": "parameter must lie in finite domain: rpm <= 15000; temp 20..30; time in {15,30,60}",
                             "inputs": {"centrifuge_rpm": 18000, "incubation_temp_C": 37, "incubation_time_min": 45},
                             "result": 18000, "limit": 15000, "unit": "rpm", "verdict": "fail"},
             "why": "The protocol excerpt caps centrifuge speed at 15,000 rpm, temperature at 20-30 C and lists incubation time {15,30,60}; v1 uses 18,000 rpm, 37 C and 45 min, so the assay cannot be run as written.",
             "suggestion": "Adopt the v2 parameters (12,000 rpm, 25 C, 30 min) or justify and document a protocol amendment before running the assay."},
            {"id": "F2", "plan_id": "P1", "category": "risk", "type": "error", "severity": "major",
             "title": "v1 high-severity sample-volume risk has no fallback or trigger",
             "evidence": {"source_ref": "case.json#candidate_plans[0].risks[0]"},
             "why": "R1 is rated high severity (insufficient sample volume) but lists only a mitigation and no trigger or fallback, so the team has no executable response if volume is low.",
             "suggestion": "Copy the v2 R2 handling into v1: add trigger 'volume below 0.5 mL' and fallback 'exclude sample and recruit a reserve participant', with a named escalation owner."},
            {"id": "F3", "plan_id": "P1", "category": "ethics", "type": "insufficient_evidence", "severity": "major",
             "title": "v1 does not state ethics approval status for human samples",
             "evidence": {"source_ref": "case.json#candidate_plans[0].ethics", "quote": "IRB approval is required before any participant is enrolled, and written informed consent must be obtained from every participant."},
             "why": "Protocol requires IRB approval and written informed consent before enrolment; v1's ethics block omits approval status, and 'not written' cannot be treated as approved.",
             "suggestion": "State the IRB submission/approval date and consent form version in v1, and do not enrol participants until approval is granted."},
            {"id": "F4", "plan_id": "P2", "category": "timeline", "type": "insufficient_evidence", "severity": "major",
             "title": "v2 fits the 42-day deadline only if pending IRB approval takes <= 20 days from the start date",
             "evidence": {"source_ref": "case.json#candidate_plans[1].ethics", "quote": "IRB approval is required before any participant is enrolled, and written informed consent must be obtained from every participant."},
             "calculation": {"formula": "steps_critical_path_days + max(material_lead_days, approval_lead_days) + booking_wait_days",
                             "inputs": {"steps_days": 18, "material_lead_days": 7, "approval_lead_days": 20, "booking_wait_days": 4},
                             "result": 42, "limit": 42, "unit": "days", "verdict": "pass"},
             "why": "v2 steps total 18 days (10+5+3); the pending IRB approval adds a 20-day lead on the critical path, the ELISA kit lead is 7 days, and the external plate reader adds 4 booking days: 18 + 20 + 4 = 42 days, exactly the 42-day window 2027-01-04..2027-02-15. Any approval delay breaks the deadline.",
             "suggestion": "Confirm the IRB submission date and expected approval date; if approval will exceed 20 days, move the start date or request expedited review, and record the new end date in the deadline contract."},
            {"id": "F5", "plan_id": "P2", "category": "equipment", "type": "insufficient_evidence", "severity": "major",
             "title": "External plate reader is required for 4 booking days and is not yet reserved",
             "evidence": {"source_ref": "case.json#resource_contracts.resources[1]"},
             "why": "The contract lists EQ-READER as external with a 4-day booking wait; the plan's schedule budget includes this wait but no reservation is documented, so the 42-day completion depends on unconfirmed capacity.",
             "suggestion": "Pre-book the external plate reader for the 5-day ELISA window immediately after saliva collection and attach written confirmation; if unavailable, use the internal reader (v2 R1 fallback)."},
            {"id": "F6", "plan_id": "P2", "category": "materials", "type": "insufficient_evidence", "severity": "minor",
             "title": "ELISA kit lead time (7 days) must be ordered before the assay starts",
             "evidence": {"source_ref": "case.json#price_contracts[0]"},
             "why": "The price contract gives a 7-day lead time for the cortisol ELISA kit; the timeline includes it, but the procurement trigger date is not written into the plan.",
             "suggestion": "Place the ELISA kit order on 2026-12-28 or earlier (7 days before the planned assay start) and record the order number and expected delivery date in the plan."},
            {"id": "F7", "plan_id": "P3", "category": "samples", "type": "error", "severity": "critical",
             "title": "v3 has 40 available participants but needs 48",
             "evidence": {"source_ref": "case.json#candidate_plans[2].samples"},
             "calculation": {"formula": "usable_samples = available x yield_factor", "inputs": {"available": 40, "yield_factor": 1},
                             "result": 40, "limit": 48, "unit": "participants", "verdict": "fail"},
             "why": "v3 assumes 48 participants but only 40 are available in the materials; the shortfall is 8 participants and no recruitment plan is specified.",
             "suggestion": "Recruit 8 additional participants or reduce the target to 40 with a new sample-size justification; do not start v3 until the recruitment source is confirmed."},
            {"id": "F8", "plan_id": "GLOBAL", "category": "missing_info", "type": "unverifiable", "severity": "minor",
             "title": "IRB submission date and plate-reader booking calendar are not in the materials",
             "evidence": {"source_ref": "case.json#candidate_plans[1].ethics"},
             "why": "The materials state that approval is pending (~20 days) but give no submission date and no plate-reader calendar, so the conditional timeline cannot be verified to the day.",
             "suggestion": "Obtain the IRB submission receipt/expected date and the external plate-reader booking calendar from the study coordinator, then re-run calc_checks.py."},
        ],
        "plan": {
            "hypothesis": "Six-hour sleep restriction for one week increases morning salivary cortisol AUC compared with an 8-hour sleep control in healthy adults.",
            "variables": {"independent": ["sleep condition (6 h vs 8 h)"], "dependent": ["salivary cortisol AUC (07:00 and 22:00)"],
                          "controlled": ["age", "sex", "sampling time", "assay batch"]},
            "controls": ["Normal-sleep 8-hour group, matched on age and sex, sampled at the same times"],
            "steps": [
                {"id": "S1", "name": "IRB approval and participant enrolment", "duration_days": 0, "parameters": {}, "source_ref": "protocol.txt"},
                {"id": "S2", "name": "Collect saliva on day 7 of each condition", "duration_days": 10, "equipment_id": "EQ-CENT"},
                {"id": "S3", "name": "Run cortisol ELISA", "duration_days": 5, "depends_on": ["S2"], "equipment_id": "EQ-READER"},
                {"id": "S4", "name": "Statistical analysis", "duration_days": 3, "depends_on": ["S3"]}],
            "parameters": {"centrifuge_rpm": 12000, "incubation_temp_C": 25, "sample_volume_uL": 100, "incubation_time_min": 30},
            "resources": ["EQ-CENT (available, 1-day wait)", "EQ-READER (external, 4-day booking wait)",
                          "Cortisol ELISA kit x1 (5200 CNY, 7-day lead)", "Salivette tube x48 (8 CNY each, 3-day lead)",
                          "-80C freezer (available)"],
            "decision_criteria": ["Primary: difference in salivary cortisol AUC between 6-h and 8-h conditions, linear mixed model, one-sided alpha 0.05",
                                  "Feasibility gate: budget <= 30000 CNY; total duration <= 42 days; >= 48 participants; all parameters inside protocol domains"],
            "version_basis": "v2 (P2) with v2 parameters; retain v1/v3 as rejected alternatives.",
        },
        "risks": [
            {"id": "R1", "plan_id": "P2", "risk": "External plate reader booking delay", "severity": "medium",
             "trigger": "Booking wait exceeds 4 days", "mitigation": "Pre-book the reader 4 days after sample collection ends",
             "fallback": "Use the internal reader", "escalation": "PI"},
            {"id": "R2", "plan_id": "P2", "risk": "Low saliva volume", "severity": "high",
             "trigger": "Volume below 0.5 mL", "mitigation": "Collect 1.5 mL per timepoint",
             "fallback": "Exclude the sample and recruit a reserve participant", "escalation": "Study coordinator"},
            {"id": "R3", "plan_id": "P2", "risk": "IRB approval delayed beyond 20 days", "severity": "high",
             "trigger": "Approval not granted by 2027-01-04", "mitigation": "Submit IRB early and track weekly",
             "fallback": "Shift the start date and re-baseline the deadline contract", "escalation": "PI / department research office"},
        ],
        "confirmations": [
            {"id": "Q1", "item": "IRB approval status, submission date and expected approval date",
             "why": "Human saliva samples and personal data require IRB approval + written informed consent before enrolment; v2 approval is pending with ~20-day lead.",
             "who": "PI / IRB office", "source_ref": "case.json#candidate_plans[1].ethics"},
            {"id": "Q2", "item": "External plate reader availability for the 5-day ELISA window",
             "why": "Equipment contract lists EQ-READER as external with a 4-day booking wait.",
             "who": "Core facility manager", "source_ref": "case.json#resource_contracts.resources[1]"},
            {"id": "Q3", "item": "ELISA kit delivery date for 1 kit (96 wells)",
             "why": "Price contract gives 7-day lead time; the assay needs the kit before the 5-day run.",
             "who": "Procurement office", "source_ref": "case.json#price_contracts[0]"},
        ],
        "missing_info": ["IRB submission date not provided", "external plate-reader booking calendar not provided"],
        "limitations": ["Equipment daily capacity beyond one booking window is not stated; assumed one run per booked window.",
                        "Sample-size justification for 48 participants is not in the provided materials."],
    }


def run(cmd):
    return subprocess.run([sys.executable] + cmd, capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    args = ap.parse_args()
    base = Path(args.work) / "_selfcheck"
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True)
    failures, checks = [], 0

    def check(cond, msg):
        nonlocal checks
        checks += 1
        print(("ok: " if cond else "FAIL: ") + msg)
        if not cond:
            failures.append(msg)

    case_dir = base / "case"
    case_dir.mkdir()
    case = make_case(case_dir)
    work = base / "work"
    p = run([str(HERE / "discover_input.py"), "--input", str(case_dir), "--work", str(work)])
    check(p.returncode == 0, "discover_input runs")
    man = read_json(work / "input_manifest.json", {})
    check(man.get("case_id") == "SELF-FEAS-01", "case_id discovered")
    p = run([str(HERE / "extract_docs.py"), "--input", str(case_dir), "--work", str(work)])
    check(p.returncode == 0, "extract_docs runs")
    mats = read_json(work / "materials.json", {})
    check(len(mats.get("blocks", [])) >= 2, "protocol text extracted into blocks")
    check(any("candidate_plans" in t["path"] for t in mats.get("tables", [])), "candidate_plans table detected")
    check(any("centrifuge_rpm" in b["text"] or "15,000 rpm" in b["text"] for b in mats.get("blocks", [])),
          "protocol parameters visible in extracted text")

    # analysis + calculations
    write_json(work / "analysis.json", ANALYSIS)
    p = run([str(HERE / "calc_checks.py"), "--work", str(work)])
    check(p.returncode == 0, "calc_checks runs")
    calcs = read_json(work / "calculations.json", {})
    by = {str(x["plan_id"]): x for x in calcs.get("plans", [])}
    check(by["P1"]["verdict"] == "infeasible", "P1 recomputed infeasible")
    check(by["P2"]["verdict"] == "conditionally_feasible", "P2 recomputed conditionally_feasible")
    check(by["P3"]["verdict"] == "infeasible", "P3 recomputed infeasible")
    check(abs(by["P2"]["checks"]["budget"]["total_cost"] - 5584) < 0.01, "P2 total cost = 5584")
    check(abs(by["P1"]["checks"]["budget"]["total_cost"] - 10880) < 0.01, "P1 total cost = 10880")
    check(abs(by["P2"]["checks"]["timeline"]["total_days"] - 42) < 0.01, "P2 timeline = 42 days")
    check(by["P2"]["checks"]["timeline"]["verdict"] == "pass", "P2 timeline within 42-day limit")
    check(any("centrifuge_rpm" in b for b in by["P1"]["blockers"]), "P1 parameter blocker detected")
    check(any("shortfall" in b for b in by["P3"]["blockers"]), "P3 sample shortfall blocker detected")
    check(by["P2"]["checks"]["ethics"]["verdict"] == "conditional", "P2 ethics pending flagged as condition")
    check(calcs.get("recommended_order") and calcs["recommended_order"][0] == "P2", "P2 is first recommended")
    check(all(len(by[pid]["checks"]["required_validation"]) == 4 for pid in ("P1", "P2", "P3")),
          "4 required validations evaluated per plan")

    # review + validation + assembly
    review = make_review(mats.get("blocks", []), case)
    write_json(work / "feasibility_review.json", review)
    p = run([str(HERE / "validate_review.py"), "--work", str(work)])
    check(p.returncode == 0 and "RESULT: PASS" in p.stdout, "validate_review passes on valid review")
    out = base / "out"
    p = run([str(HERE / "assemble_outputs.py"), "--input", str(case_dir), "--work", str(work), "--output", str(out)])
    check(p.returncode == 0 and "RESULT: PASS" in p.stdout, "assemble_outputs gate passes")
    res = read_json(out / "result.json", {})
    check(res.get("case_id") == "SELF-FEAS-01", "result.json case_id")
    check(res.get("recommended_plan") == "P2", "result.json recommended plan P2")
    check(len(res.get("finding_items", [])) == 8, "result.json embeds 8 findings")
    check((out / "feasibility_report.md").exists() and "5584" in (out / "feasibility_report.md").read_text(encoding="utf-8"),
          "report includes recomputed cost")
    check(all((out / f).exists() for f in ("plan.json", "risks.json", "calculations.json", "checklist.json")),
          "plan/risk/calc/checklist files exist")

    # negative validation
    wneg = base / "workneg"
    shutil.copytree(work, wneg)
    bad = json.loads(json.dumps(review))
    bad["plan_verdicts"][1]["verdict"] = "feasible"          # contradicts conditions
    bad["findings"][3]["calculation"]["result"] = 99         # wrong arithmetic
    bad["findings"][0]["evidence"]["source_ref"] = "case.json#candidate_plans[9].parameters"
    bad["findings"][1]["suggestion"] = "完善方案"
    bad["findings"][2]["evidence"]["quote"] = "This sentence is not in any input material."
    del bad["seven_constraints"]["controls"]
    write_json(wneg / "feasibility_review.json", bad)
    p = run([str(HERE / "validate_review.py"), "--work", str(wneg)])
    check(p.returncode == 1 and "RESULT: FAIL" in p.stdout, "validate_review rejects bad review")
    check("but review verdict is 'feasible'" in p.stdout, "verdict contradiction detected")
    check("does not match recomputed values" in p.stdout, "wrong arithmetic detected")
    check("unresolved" in p.stdout, "bad source_ref detected")
    check("suggestion missing/generic" in p.stdout, "generic suggestion detected")
    check("not verbatim" in p.stdout, "fake quote detected")
    check("seven_constraints missing 'controls'" in p.stdout, "missing constraint category detected")

    # missing analysis
    wempty = base / "workempty"
    p = run([str(HERE / "calc_checks.py"), "--work", str(wempty)])
    check(p.returncode == 2 and "analysis.json missing" in p.stdout, "calc_checks refuses without analysis.json")

    print(f"RESULT: {'PASS' if not failures else 'FAIL'} ({checks - len(failures)}/{checks} checks)")
    if failures:
        for f in failures:
            print(" -", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
