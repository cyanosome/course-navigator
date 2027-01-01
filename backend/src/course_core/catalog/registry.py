"""学科の登録（departments.json）と、まとまりの補足（group_meta/<dept_id>.json）の読み込み。

DB に学科の表は無いので、dept_id を PostgreSQL のキー（年度・学部コード・学科コード）と
Neo4j の CourseGroup の faculty・department の名前に結びつける（api-contract.md 2.9）。
"""

import json
import re
from collections.abc import Collection
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict, Field, field_validator

from course_core.repositories import postgres_departments_repo

if TYPE_CHECKING:
    import asyncpg

__all__ = [
    "DepartmentEntry",
    "GroupMeta",
    "GroupMetaEntry",
    "InterestMeta",
    "load_departments",
    "load_group_meta",
    "resolve_department",
    "resolve_departments",
]

_CATALOG_DIR: Final = Path(__file__).resolve().parent
_DEPARTMENTS_PATH: Final = _CATALOG_DIR / "departments.json"
_GROUP_META_DIR: Final = _CATALOG_DIR / "group_meta"


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PgKey(_Strict):
    academic_year: int
    faculty_code: str  # graduation_requirements.faculty_code（例 "320"）
    department_code: str  # graduation_requirements / course_requirements の department_code（例 "031"）


class Neo4jKey(_Strict):
    faculty: str  # CourseGroup.faculty と同じ文字列
    department: str  # CourseGroup.department と同じ文字列


_UNIVERSITY_CODE_RE: Final = re.compile(r"^[a-z0-9_]+$")
_DEPT_ID_RE: Final = re.compile(r"^[a-z0-9_-]+$")


class DepartmentEntry(_Strict):
    id: str
    university_code: str = "kansai"
    university: str
    faculty: str
    name: str
    syllabus_year: int
    data_version: str
    pg: PgKey
    neo4j: Neo4jKey

    @field_validator("university_code")
    @classmethod
    def _validate_university_code(cls, v: str) -> str:
        if not _UNIVERSITY_CODE_RE.fullmatch(v):
            raise ValueError(f"Invalid university_code {v!r}: must match ^[a-z0-9_]+$")
        return v


def _entry_from_db_row(row: "asyncpg.Record") -> DepartmentEntry:
    return DepartmentEntry(
        id=row["id"],
        university_code=row["university_code"],
        university=row["university"],
        faculty=row["faculty"],
        name=row["name"],
        syllabus_year=int(row["syllabus_year"]),
        data_version=row["data_version"],
        pg=PgKey(
            academic_year=int(row["pg_academic_year"]),
            faculty_code=row["pg_faculty_code"],
            department_code=row["pg_department_code"],
        ),
        neo4j=Neo4jKey(
            faculty=row["neo4j_faculty"],
            department=row["neo4j_department"],
        ),
    )


async def resolve_departments(conn: "asyncpg.Connection") -> dict[str, DepartmentEntry]:
    """DB の `departments` マスタから学科一覧を解決する（表未作成・空時のみ静的登録へフォールバック）。"""
    if await postgres_departments_repo.departments_table_exists(conn):
        rows = await postgres_departments_repo.fetch_departments(conn)
        if rows:
            return {row["id"]: _entry_from_db_row(row) for row in rows}
    return load_departments()


async def resolve_department(conn: "asyncpg.Connection", dept_id: str) -> DepartmentEntry | None:
    """DB の `departments` マスタから単一学科を解決する。"""
    if await postgres_departments_repo.departments_table_exists(conn):
        row = await postgres_departments_repo.fetch_department_by_id(conn, dept_id)
        if row is not None:
            return _entry_from_db_row(row)
    return load_departments().get(dept_id)


class GroupMetaEntry(_Strict):
    name: str | None = None  # 画面の表記。無ければ label から作る
    plain: str | None = None  # 「なぜ」の文で使う短い呼び名
    common: bool = False  # 全学共通のまとまりか


class InterestExtraMeta(_Strict):
    syllabus_id: str
    why: str
    source: str


class InterestMeta(_Strict):
    id: str
    label: str
    targets: list[str]  # group_id
    extras: list[InterestExtraMeta] = Field(default_factory=list)


class GroupMeta(_Strict):
    note: str | None = None
    groups: dict[str, GroupMetaEntry] = Field(default_factory=dict)
    interests: list[InterestMeta] = Field(default_factory=list)


@cache
def load_departments() -> dict[str, DepartmentEntry]:
    """登録の全学科を id → 登録の値で返す。id の重複は設定の誤りとして止める。"""
    raw = json.loads(_DEPARTMENTS_PATH.read_text(encoding="utf-8"))
    entries = [DepartmentEntry.model_validate(item) for item in raw]
    departments = {entry.id: entry for entry in entries}
    if len(departments) != len(entries):
        raise ValueError(f"{_DEPARTMENTS_PATH.name} に同じ id の学科が複数あります。")
    return departments


@cache
def _read_group_meta_file(path: Path) -> GroupMeta:
    return GroupMeta.model_validate(json.loads(path.read_text(encoding="utf-8")))


def load_group_meta(
    dept_id: str,
    *,
    allowed_ids: Collection[str] | None = None,
    allow_missing: bool = True,
) -> GroupMeta:
    """学科のまとまりの補足。不正な id は拒否し、ファイル未配置時は空の GroupMeta() を返す。"""
    if not _DEPT_ID_RE.fullmatch(dept_id):
        raise ValueError(f"不正な学科 id です: {dept_id!r}")
    if allowed_ids is not None and dept_id not in allowed_ids:
        raise KeyError(f"登録に無い学科です: {dept_id}")
    path = _GROUP_META_DIR / f"{dept_id}.json"
    if not path.is_file():
        if allow_missing:
            return GroupMeta()
        raise FileNotFoundError(f"まとまりの補足のファイルがありません: group_meta/{path.name}")
    return _read_group_meta_file(path)
