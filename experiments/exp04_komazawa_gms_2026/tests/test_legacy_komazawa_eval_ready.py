"""Tests for Komazawa GMS Experiment C constraint rules and 100/20 benchmark generation."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent.constraint_tools import compute_plan_status
from experiments.exp04_komazawa_gms_2026.legacy_specs.komazawa_benchmark_builder import (
    DEFAULT_KOMAZAWA_DIR,
    build_komazawa_20_constraints_specs,
    build_komazawa_100_specs,
)


def test_compute_plan_status_komazawa_gms_rules() -> None:
    grad_req = {
        "department_code": "GM",
        "total_credits": 132.0,
        "general_education_credits": 14.0,
        "general_designated_credits": 0.0,
        "foreign_language_credits": 0.0,
        "major_credits": 98.0,
        "major_required_credits": 22.0,
        "major_elective_required_credits": 12.0,
        "wide_elective_credits": 20.0,
        "annual_credit_cap": 49,
        "online_credit_cap": 68,
        "elective_required_groups_json": {"1": 4.0, "2": 4.0, "3": 2.0, "4": 2.0},
        "thesis_requirements": {"mandatory_courses_completed": ["基礎セミナーa"]},
    }
    completed = [
        {
            "syllabus_id": "400101",
            "course_code": "400101",
            "subject_name": "Oral Communication I",
            "credits": 2.0,
            "requirement_type": "required",
            "delivery_mode": "face_to_face",
            "semester": "前期",
            "term_schedule": "月1",
            "paired_slots": ["水・1"],
        },
        {
            "syllabus_id": "417001",
            "course_code": "417001",
            "subject_name": "インターネットとメディア",
            "credits": 2.0,
            "requirement_type": "elective_required",
            "elective_required_group": "3",
            "delivery_mode": "online_hybrid",
            "semester": "後期",
            "term_schedule": "月1",
        },
    ]
    planned = [
        {
            "syllabus_id": "400201",
            "course_code": "400201",
            "subject_name": "Written Communication I",
            "credits": 2.0,
            "requirement_type": "required",
            "registration_method": "A",
            "teaching_type": "◎抽",
            "delivery_mode": "face_to_face",
            "semester": "前期",
            "term_schedule": "火2",
            "paired_slots": ["木・2"],
        },
        {
            "syllabus_id": "499999",
            "course_code": "499999",
            "subject_name": "競合テスト科目",
            "credits": 2.0,
            "requirement_type": "elective",
            "delivery_mode": "online_hybrid",
            "semester": "前期",
            "term_schedule": "木2",
        },
    ]

    status = compute_plan_status(
        completed_rows=completed,
        planned_rows=planned,
        grad_req=grad_req,
        master_classifications=[],
    )
    assert status["department_code"] == "GM"
    assert status["remaining_credits"]["total_credits"] == 124.0
    assert status["remaining_credits"]["wide_elective_credits"] == 20.0
    assert status["elective_required_groups_status"]["3"]["remaining"] == 0.0
    assert status["elective_required_groups_status"]["1"]["remaining"] == 4.0
    assert status["annual_credit_cap_status"] == {
        "planned_total_credits": 4.0,
        "annual_credit_cap": 49,
        "exceeded": False,
    }
    assert status["online_credit_cap_status"] == {
        "online_credits": 4.0,
        "online_credit_cap": 68,
        "exceeded": False,
    }
    assert len(status["timetable_summary"]["schedule_conflicts"]) == 1
    assert status["timetable_summary"]["schedule_conflicts"][0]["slot"] == "木2"
    assert any("抽選科目" in w for w in status["registration_risks"])


@pytest.mark.skipif(
    not (DEFAULT_KOMAZAWA_DIR / "gms_specialized_courses_detail.json").exists(),
    reason="Komazawa GMS parsed data not present",
)
def test_komazawa_100_and_20_benchmarks_generation() -> None:
    s100 = build_komazawa_100_specs(DEFAULT_KOMAZAWA_DIR)
    assert len(s100) == 100
    cats = {}
    for item in s100:
        cats[item["category"]] = cats.get(item["category"], 0) + 1
        assert item["relevance_grades"]
    assert cats == {
        "cat1_semantic": 25,
        "cat2_attribute": 25,
        "cat3_prereq": 25,
        "cat4_alternative": 25,
    }

    s20 = build_komazawa_20_constraints_specs(DEFAULT_KOMAZAWA_DIR)
    assert len(s20) == 20
    assert all(item["computed_ground_truth"]["department_code"] == "GM" for item in s20)
