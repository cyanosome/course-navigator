"""Tests for Phase 3 composite natural key, Fail-Fast validation, and departments loader."""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.loaders.postgres.loader import (
    PostgresCourseLoader,
    validate_unique_course_keys,
    validate_university_code,
)
from src.loaders.postgres.loader_departments import load_departments_from_json
from src.loaders.postgres.verify_data import diff_with_json


@pytest.mark.parametrize("bad_code", ["", None, "Kansai", "kansai-univ", "kansai univ"])
def test_validate_university_code_rejects_invalid(bad_code):
    with pytest.raises(ValueError, match="university_code"):
        validate_university_code(bad_code)


def test_validate_unique_course_keys_fails_fast_on_duplicate():
    entries = [
        {"university_code": "kansai", "academic_year": 2026, "syllabus_id": "100001", "subject_name": "A"},
        {"university_code": "kansai", "academic_year": 2026, "syllabus_id": "100001", "subject_name": "B"},
    ]
    with pytest.raises(ValueError, match="Duplicate"):
        validate_unique_course_keys(entries)


def test_validate_unique_course_keys_allows_same_syllabus_id_across_universities():
    entries = [
        {"university_code": "kansai", "academic_year": 2026, "syllabus_id": "100001", "subject_name": "A"},
        {"university_code": "komazawa", "academic_year": 2026, "syllabus_id": "100001", "subject_name": "B"},
    ]
    validate_unique_course_keys(entries)


def test_diff_with_json_scopes_by_university_and_year(tmp_path: Path):
    json_path = tmp_path / "komazawa_courses.json"
    json_path.write_text(
        json.dumps([
            {
                "university_code": "komazawa",
                "academic_year": 2026,
                "syllabus_id": "100001",
                "subject_name": "メディア論",
                "course_code": "GMS101",
                "credits": 2.0,
            }
        ]),
        encoding="utf-8",
    )
    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur
    mock_cur.fetchall.return_value = [
        {
            "university_code": "komazawa",
            "academic_year": 2026,
            "syllabus_id": "100001",
            "subject_name": "メディア論",
            "course_code": "GMS101",
            "credits": 2.0,
        }
    ]
    res = diff_with_json(mock_conn, json_path, university_code="komazawa", academic_year=2026)
    assert res["is_perfect_match"] is True
    executed_sql, params = mock_cur.execute.call_args[0]
    assert "university_code = %s AND academic_year = %s" in executed_sql
    assert params == ("komazawa", 2026)


def test_load_departments_from_json_dry_run(tmp_path: Path):
    manifest = tmp_path / "department_manifest.json"
    manifest.write_text(
        json.dumps({
            "id": "komazawa-gms-2026",
            "university_code": "komazawa",
            "university": "駒澤大学",
            "faculty": "グローバル・メディア・スタディーズ学部",
            "name": "グローバル・メディア学科",
            "syllabus_year": 2026,
            "data_version": "2026-12-29",
            "pg": {"academic_year": 2026, "faculty_code": "GMS", "department_code": "GM"},
            "neo4j": {"faculty": "グローバル・メディア・スタディーズ学部", "department": "グローバル・メディア学科"},
        }),
        encoding="utf-8",
    )
    mock_conn = MagicMock()
    count = load_departments_from_json(manifest, conn=mock_conn, dry_run=True)
    assert count == 1
    mock_conn.rollback.assert_called_once()


def test_load_departments_does_not_depend_on_courses_table(tmp_path: Path):
    manifest = tmp_path / "department_manifest.json"
    manifest.write_text(
        json.dumps({
            "id": "komazawa-gms-2026",
            "university_code": "komazawa",
            "university": "駒澤大学",
            "faculty": "グローバル・メディア・スタディーズ学部",
            "name": "グローバル・メディア学科",
            "syllabus_year": 2026,
            "data_version": "2026-12-29",
            "pg": {"academic_year": 2026, "faculty_code": "GMS", "department_code": "GM"},
            "neo4j": {"faculty": "グローバル・メディア・スタディーズ学部", "department": "グローバル・メディア学科"},
        }),
        encoding="utf-8",
    )
    mock_conn = MagicMock()
    mock_cur = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cur

    load_departments_from_json(manifest, conn=mock_conn, dry_run=True)

    executed_sqls = [call[0][0] for call in mock_cur.execute.call_args_list]
    assert any("CREATE TABLE IF NOT EXISTS departments" in sql for sql in executed_sqls)
    assert all("REFERENCES courses" not in sql for sql in executed_sqls)
