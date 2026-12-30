"""PostgreSQL Departments Master Loader.

Loads department_manifest.json into the PostgreSQL `departments` table
with idempotent upsert and university_code validation.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import psycopg

from src.loaders.postgres.db import get_connection
from src.loaders.postgres.loader import validate_university_code
from src.loaders.postgres.schema_requirements import create_requirements_tables

UPSERT_DEPARTMENT_SQL = """
INSERT INTO departments (
    id,
    university_code,
    university,
    faculty,
    name,
    syllabus_year,
    data_version,
    pg_academic_year,
    pg_faculty_code,
    pg_department_code,
    neo4j_faculty,
    neo4j_department
) VALUES (
    %(id)s,
    %(university_code)s,
    %(university)s,
    %(faculty)s,
    %(name)s,
    %(syllabus_year)s,
    %(data_version)s,
    %(pg_academic_year)s,
    %(pg_faculty_code)s,
    %(pg_department_code)s,
    %(neo4j_faculty)s,
    %(neo4j_department)s
)
ON CONFLICT (id) DO UPDATE SET
    university_code = EXCLUDED.university_code,
    university = EXCLUDED.university,
    faculty = EXCLUDED.faculty,
    name = EXCLUDED.name,
    syllabus_year = EXCLUDED.syllabus_year,
    data_version = EXCLUDED.data_version,
    pg_academic_year = EXCLUDED.pg_academic_year,
    pg_faculty_code = EXCLUDED.pg_faculty_code,
    pg_department_code = EXCLUDED.pg_department_code,
    neo4j_faculty = EXCLUDED.neo4j_faculty,
    neo4j_department = EXCLUDED.neo4j_department,
    updated_at = NOW();
"""


def _normalize_manifest_item(item: Dict[str, Any]) -> Dict[str, Any]:
    pg = item.get("pg") or {}
    neo4j = item.get("neo4j") or {}
    univ_code = validate_university_code(item.get("university_code"))
    return {
        "id": item["id"],
        "university_code": univ_code,
        "university": item["university"],
        "faculty": item["faculty"],
        "name": item["name"],
        "syllabus_year": int(item["syllabus_year"]),
        "data_version": item["data_version"],
        "pg_academic_year": int(pg.get("academic_year", item["syllabus_year"])),
        "pg_faculty_code": pg["faculty_code"],
        "pg_department_code": pg["department_code"],
        "neo4j_faculty": neo4j["faculty"],
        "neo4j_department": neo4j["department"],
    }


def load_departments_from_json(
    json_path: Path,
    *,
    conn: Optional[psycopg.Connection] = None,
    dry_run: bool = False,
) -> int:
    """Load one or more department manifest records into PostgreSQL `departments`."""
    if not json_path.exists():
        raise FileNotFoundError(f"Department manifest not found: {json_path}")

    raw = json.loads(json_path.read_text(encoding="utf-8"))
    items: List[Dict[str, Any]] = raw if isinstance(raw, list) else [raw]
    rows = [_normalize_manifest_item(item) for item in items]

    own_conn = conn is None
    active_conn = conn or get_connection()
    try:
        create_requirements_tables(active_conn)
        if dry_run:
            with active_conn.cursor() as cur:
                cur.executemany(UPSERT_DEPARTMENT_SQL, rows)
            active_conn.rollback()
            return len(rows)

        with active_conn.transaction():
            with active_conn.cursor() as cur:
                cur.executemany(UPSERT_DEPARTMENT_SQL, rows)
        return len(rows)
    finally:
        if own_conn and not active_conn.closed:
            active_conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Load department_manifest.json into PostgreSQL")
    parser.add_argument("--json", type=Path, required=True, help="Path to department_manifest.json")
    parser.add_argument("--dry-run", action="store_true", help="Rollback instead of committing")
    args = parser.parse_args()
    count = load_departments_from_json(args.json, dry_run=args.dry_run)
    print(f"Loaded {count} department(s) (dry_run={args.dry_run})")


if __name__ == "__main__":
    main()
