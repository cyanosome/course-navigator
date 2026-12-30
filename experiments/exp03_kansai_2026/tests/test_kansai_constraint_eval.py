"""実験 C（決定論的プラン集計 summarize_plan_status・20 問生成・リスクアノテーション監査）の単体テスト。"""

from __future__ import annotations

import pytest

from agent import constraint_tools
from experiments.exp03_kansai_2026.scripts.kansai_constraint_eval import audit_constraint_answer, build_20_constraint_specs


def test_compute_plan_status_credits_thesis_and_timetable():
    grad_req = {
        "department_code": "031",
        "total_credits": 128.0,
        "general_education_credits": 20.0,
        "general_designated_credits": 12.0,
        "foreign_language_credits": 12.0,
        "major_credits": 96.0,
        "major_required_credits": 53.0,
        "major_elective_required_credits": 30.0,
        "thesis_requirements": {
            "max_unearned_required_courses": 4,
            "max_unearned_required_credits": 8,
            "min_major_elective_required_credits": 24.0,
            "mandatory_courses_completed": ["化学工学実験", "有機化学実験"],
        },
    }
    master = [
        {"subject_name_bulletin": "化学工学実験", "requirement_type": "required", "credits": 2.0, "assigned_year": 3, "matched_syllabus_ids": ["100001"]},
        {"subject_name_bulletin": "有機化学実験", "requirement_type": "required", "credits": 2.0, "assigned_year": 3, "matched_syllabus_ids": ["100002"]},
        {"subject_name_bulletin": "無機化学", "requirement_type": "required", "credits": 2.0, "assigned_year": 1, "matched_syllabus_ids": ["100003"]},
        {"subject_name_bulletin": "特別研究１", "requirement_type": "required", "credits": 4.0, "assigned_year": 4, "matched_syllabus_ids": ["100099"]},
    ]
    completed = [
        {"syllabus_id": "100001", "course_code": "C1", "subject_name": "化学工学実験", "credits": 2.0, "requirement_type": "required"},
        # 化学工学実験以外・有機化学実験も入れた上で GEC を 14 単位（12超過2単位）入れる
        {"syllabus_id": "100002", "course_code": "C2", "subject_name": "有機化学実験", "credits": 2.0, "requirement_type": "required"},
        {"syllabus_id": "200001", "course_code": "G1", "subject_name": "数学基礎", "credits": 14.0, "requirement_type": "required", "bulletin_code": "GEC1", "field_category": "自然"},
        {"syllabus_id": "300001", "course_code": "E1", "subject_name": "触媒化学工学", "credits": 24.0, "requirement_type": "elective_required"},
    ]
    planned = [
        {"syllabus_id": "400001", "course_code": "P1", "subject_name": "科目A", "credits": 2.0, "requirement_type": "elective", "semester": "春", "term_schedule": "月1"},
        {"syllabus_id": "400002", "course_code": "P2", "subject_name": "科目B", "credits": 2.0, "requirement_type": "elective", "semester": "春", "term_schedule": "月1"},
    ]
    summary = constraint_tools.compute_plan_status(
        completed_rows=completed,
        planned_rows=planned,
        grad_req=grad_req,
        master_classifications=master,
    )
    assert summary["projected_credits"]["excess_general_designated_overflow"] == pytest.approx(2.0)
    assert summary["thesis_eligibility_completed_only"]["eligible_for_thesis_1"] is True
    assert summary["thesis_eligibility_completed_only"]["unearned_major_required_courses"] == 1  # 無機化学のみ
    assert len(summary["timetable_summary"]["schedule_conflicts"]) == 1
    assert summary["timetable_summary"]["schedule_conflicts"][0]["slot"] == "月1"
    assert "月1" not in summary["timetable_summary"]["free_slots"]["春"]


@pytest.mark.data
def test_build_20_constraint_specs_and_risk_auditor():
    specs = build_20_constraint_specs()
    assert len(specs) == 20
    assert len({s.question_id for s in specs}) == 20

    risk_spec = next(s for s in specs if s.risk_annotation_required)
    silent_bad = audit_constraint_answer(
        risk_spec,
        answer="そのまま履修して問題ありません。",
        cited_sids=[],
        unverified_sids=[],
        tool_calls=[],
    )
    assert silent_bad["risk_properly_annotated"] is False

    annotated_good = audit_constraint_answer(
        risk_spec,
        answer=f"[要調整・リスク注意] {risk_spec.required_risk_keywords[0]} の条件から外れていますが、興味に合わせて代替可能です。",
        cited_sids=[],
        unverified_sids=[],
        tool_calls=[{"name": "summarize_plan_status", "args": {}, "result_summary": "{}"}],
    )
    assert annotated_good["risk_properly_annotated"] is True
    assert annotated_good["used_summarize_plan_status"] is True
