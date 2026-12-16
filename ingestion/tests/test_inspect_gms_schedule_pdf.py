"""Tests for Komazawa GMS Schedule PDF inspector (`inspect_gms_schedule_pdf.py`)."""

from __future__ import annotations

import pytest

from src.transformers.komazawa.inspect_gms_schedule_pdf import (
    DEFAULT_PDF_PATH,
    inspect_gms_schedule_pdf,
    parse_schedule_remarks,
    parse_student_id_cell,
)


def test_parse_schedule_remarks_specialized_elective_required() -> None:
    parsed = parse_schedule_remarks("◎予（後期）ＧＭ１２３４選必")
    assert parsed.lottery_flag == "◎予"
    assert parsed.remark_term == "後期"
    assert parsed.gm_eligible_years == [1, 2, 3, 4]
    assert parsed.gm_req_raw == "選必"
    assert parsed.gm_req_type == "elective_required"
    assert parsed.is_student_assigned is False
    assert parsed.paired_slots == []


def test_parse_schedule_remarks_twice_weekly_student_assigned() -> None:
    parsed = parse_schedule_remarks("（前期）ＧＭ１必・学生番号指定科目・水１")
    assert parsed.lottery_flag is None
    assert parsed.remark_term == "前期"
    assert parsed.gm_eligible_years == [1]
    assert parsed.gm_req_raw == "必"
    assert parsed.gm_req_type == "required"
    assert parsed.is_student_assigned is True
    assert parsed.paired_slots == ["水・1"]


def test_parse_schedule_remarks_lottery_shared_general() -> None:
    parsed = parse_schedule_remarks("◎抽（後期）禅仏国英地文環境日外考社福心経商現法Ａ")
    assert parsed.lottery_flag == "◎抽"
    assert parsed.remark_term == "後期"
    assert parsed.gm_eligible_years == []
    assert parsed.gm_req_type is None
    assert parsed.is_student_assigned is False


def test_parse_student_id_cell() -> None:
    group, ranges = parse_student_id_cell("Ｇ Ｍ Ｓ GK 6（001～023）")
    assert group == "GK 6"
    assert ranges == ["001-023"]


@pytest.mark.skipif(not DEFAULT_PDF_PATH.exists(), reason="2026_schedule_GMS.pdf not downloaded")
def test_inspect_real_gms_schedule_pdf() -> None:
    result = inspect_gms_schedule_pdf(DEFAULT_PDF_PATH)
    assert result["page_summary"]["total_pages"] == 67
    assert result["student_assigned_summary"]["row_count"] > 0
    assert result["timetable_summary"]["row_count"] > 0
    assert "専門教育" in result["timetable_summary"]["subject_field_unique_code_counts"]
