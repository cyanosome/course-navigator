"""departments マスタテーブルを読む SQL リポジトリ（読み取り専用）。"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import asyncpg

__all__ = [
    "departments_table_exists",
    "fetch_department_by_id",
    "fetch_departments",
]


async def departments_table_exists(conn: "asyncpg.Connection") -> bool:
    row = await conn.fetchrow("SELECT to_regclass('public.departments') IS NOT NULL AS exists")
    return bool(row and row["exists"])


async def fetch_departments(conn: "asyncpg.Connection") -> list["asyncpg.Record"]:
    return await conn.fetch("SELECT * FROM departments ORDER BY syllabus_year DESC, id")


async def fetch_department_by_id(
    conn: "asyncpg.Connection", department_id: str
) -> "asyncpg.Record | None":
    return await conn.fetchrow("SELECT * FROM departments WHERE id = $1", department_id)
