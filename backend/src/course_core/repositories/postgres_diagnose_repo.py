"""診断のエンジンが使う科目の一覧を読む SQL（読み取り専用）。

一覧の項目（CourseSummary）と同じ列に、keyword の「到達目標」（objectives）を足して、大学・年度の全科目を1回で読む。
"""

from typing import TYPE_CHECKING, Final

from course_core.repositories.postgres_courses_repo import _SUMMARY_COLUMNS

if TYPE_CHECKING:  # 実行時は asyncpg を読まない（型だけ）
    import asyncpg

__all__ = ["fetch_courses_for_diagnose"]

_FETCH_COURSES: Final = (
    f"SELECT {_SUMMARY_COLUMNS}, c.objectives, NULL::text AS kind FROM courses c "
    "WHERE c.academic_year = $1 ORDER BY c.syllabus_id"
)
_FETCH_COURSES_SCOPED: Final = (
    f"SELECT {_SUMMARY_COLUMNS}, c.objectives, NULL::text AS kind FROM courses c "
    "WHERE c.university_code = $1 AND c.academic_year = $2 ORDER BY c.syllabus_id"
)


async def fetch_courses_for_diagnose(
    conn: "asyncpg.Connection",
    academic_year: int,
    *,
    university_code: str | None = None,
) -> list["asyncpg.Record"]:
    """大学・年度の全科目を読む。並びは syllabus_id の昇順。"""
    if university_code is not None:
        return await conn.fetch(_FETCH_COURSES_SCOPED, university_code, academic_year)
    return await conn.fetch(_FETCH_COURSES, academic_year)
