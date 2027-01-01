from datetime import date

from agent.year_context import build_year_notice, current_academic_year


def test_current_academic_year_boundary():
    assert current_academic_year(date(2027, 3, 31)) == 2026
    assert current_academic_year(date(2027, 4, 1)) == 2027
    assert current_academic_year(date(2026, 12, 31)) == 2026
    assert current_academic_year(date(2027, 1, 1)) == 2026


def test_build_year_notice_match_and_mismatch():
    same = build_year_notice(2026, "2026-12-31", current_year=2026)
    assert "2026年度シラバス" in same
    assert "年度注意" not in same

    diff = build_year_notice(2026, "2026-12-31", current_year=2027)
    assert "年度注意" in diff
    assert "2026年度" in diff
    assert "2027年度" in diff
