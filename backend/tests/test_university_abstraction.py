"""Phase 3: UniversityManager・DB スコープ分離・departments レジストリの単体テスト。"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock

import pytest

from course_core.catalog.registry import DepartmentEntry, resolve_department, resolve_departments
from course_core.repositories import postgres_courses_repo, postgres_requirements_repo
from course_core.university import UniversityManager


def test_university_manager_fail_fast_on_unknown_or_invalid() -> None:
    with pytest.raises(ValueError, match="university_code"):
        UniversityManager.get("Kansai-Univ")
    with pytest.raises(KeyError, match="Unknown university_code"):
        UniversityManager.get("unknown_univ")


def test_university_manager_policies_behave_distinctly() -> None:
    kansai = UniversityManager.get("kansai")
    komazawa = UniversityManager.get("komazawa")

    assert kansai.is_own_department(["環"], "環境都市工学部") is True
    assert kansai.is_own_department(["文"], "環境都市工学部") is False
    assert komazawa.is_own_department(["グローバル・メディア・スタディーズ学部"], "グローバル・メディア・スタディーズ学部") is True

    k_alloc = kansai.allocate_elective_overflow(
        general_designated_earned=14.0,
        general_designated_required=12.0,
        major_elective_required_earned=32.0,
        major_elective_required_target=30.0,
        wide_elective_target=0.0,
    )
    assert k_alloc.designated_overflow_to_elective == pytest.approx(2.0)
    assert k_alloc.major_elective_overflow_to_elective == pytest.approx(2.0)

    m_alloc = komazawa.allocate_elective_overflow(
        general_designated_earned=0.0,
        general_designated_required=0.0,
        major_elective_required_earned=16.0,
        major_elective_required_target=12.0,
        wide_elective_target=20.0,
    )
    assert m_alloc.elective_required_overflow_to_wide == pytest.approx(4.0)


def test_postgres_courses_repo_scopes_by_university_and_year() -> None:
    async def _run() -> None:
        conn = AsyncMock()
        conn.fetch.return_value = []
        conn.fetchrow.return_value = None
        conn.fetchval.return_value = 0

        await postgres_courses_repo.count_courses(conn, 2026, university_code="komazawa")
        sql, *args = conn.fetchval.call_args.args
        assert "university_code = $1 AND academic_year = $2" in sql
        assert args == ["komazawa", 2026]

        await postgres_courses_repo.fetch_courses_by_ids(
            conn,
            ["100001"],
            kinds_department_code="GM",
            university_code="komazawa",
            academic_year=2026,
        )
        sql, *args = conn.fetch.call_args.args
        assert "cr.university_code = c.university_code" in sql
        assert "cr.academic_year = c.academic_year" in sql
        assert "c.university_code = $2 AND c.academic_year = $3" in sql
        assert args == ["GM", "komazawa", 2026, ["100001"]]

        await postgres_courses_repo.fetch_course_detail(
            conn,
            "100001",
            kinds_department_code="031",
            university_code="kansai",
            academic_year=2026,
        )
        sql, *args = conn.fetchrow.call_args.args
        assert "c.university_code = $2 AND c.academic_year = $3 AND c.syllabus_id = $4" in sql
        assert args == ["031", "kansai", 2026, "100001"]

        await postgres_requirements_repo.count_course_kinds(
            conn, "GM", university_code="komazawa", academic_year=2026
        )
        sql, *args = conn.fetch.call_args.args
        assert "university_code = $1 AND academic_year = $2 AND department_code = $3" in sql
        assert args == ["komazawa", 2026, "GM"]

    asyncio.run(_run())


def test_resolve_departments_reads_db_first() -> None:
    async def _run() -> None:
        conn = AsyncMock()
        row_data = {
            "id": "komazawa-gms-2026",
            "university_code": "komazawa",
            "university": "駒澤大学",
            "faculty": "グローバル・メディア・スタディーズ学部",
            "name": "グローバル・メディア学科",
            "syllabus_year": 2026,
            "data_version": "2026-12-29",
            "pg_academic_year": 2026,
            "pg_faculty_code": "GMS",
            "pg_department_code": "GM",
            "neo4j_faculty": "グローバル・メディア・スタディーズ学部",
            "neo4j_department": "グローバル・メディア学科",
        }
        conn.fetch.return_value = [row_data]
        conn.fetchrow.return_value = {"exists": True}
        depts = await resolve_departments(conn)
        assert "komazawa-gms-2026" in depts
        assert isinstance(depts["komazawa-gms-2026"], DepartmentEntry)
        assert depts["komazawa-gms-2026"].university_code == "komazawa"

        conn.fetchrow.side_effect = [{"exists": True}, row_data]
        single = await resolve_department(conn, "komazawa-gms-2026")
        assert single is not None
        assert single.pg.department_code == "GM"

    asyncio.run(_run())
