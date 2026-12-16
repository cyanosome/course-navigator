"""Canonical University-Agnostic Graph & Course Contracts + UUIDv7 Foundation.

Defines:
  - RFC 9562 UUIDv7 generator (`generate_uuidv7`) — no SHA-1 dependency.
  - Composite natural-key builders (`build_course_key`, `build_group_key`).
  - Canonical Pydantic v2 contracts shared by Kansai, Komazawa, and future universities:
    * `CanonicalCourseRecord`
    * `CanonicalCourseGroup`
    * `CanonicalGroupEdge`
    * `CanonicalCourseEdge` (with strict separation of `evidence` vs `reason`)
    * `CanonicalCurriculumGraph` (no DiplomaPolicy)
"""

from __future__ import annotations

import os
import time
import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

DeliveryMode = Literal["face_to_face", "online_hybrid", "online_ondemand"]
CourseEdgeType = Literal[
    "REQUIRES_PREREQUISITE",
    "RECOMMENDS_PREREQUISITE",
    "COREQUISITE_OR_SERIES",
    "INCOMPATIBLE_WITH",
]

_UNIVERSITY_CODE_MAP: dict[str, str] = {
    "関西大学": "kansai",
    "kansai": "kansai",
    "駒澤大学": "komazawa",
    "komazawa": "komazawa",
    "長崎大学": "nagasaki",
    "nagasaki": "nagasaki",
}


def generate_uuidv7() -> uuid.UUID:
    """Generate an RFC 9562 UUIDv7 (48-bit Unix ms timestamp + 74-bit randomness)."""
    uuid7_fn = getattr(uuid, "uuid7", None)
    if callable(uuid7_fn):
        return uuid7_fn()
    # Fallback for Python < 3.14
    ts_ms = time.time_ns() // 1_000_000
    rand_bytes = os.urandom(10)
    rand_a = int.from_bytes(rand_bytes[:2], "big") & 0x0FFF
    rand_b = int.from_bytes(rand_bytes[2:], "big") & ((1 << 62) - 1)
    value = (ts_ms & ((1 << 48) - 1)) << 80
    value |= 0x7 << 76
    value |= rand_a << 64
    value |= 0b10 << 62
    value |= rand_b
    return uuid.UUID(int=value)


def infer_university_code(university_name_or_code: str | None, default: str = "kansai") -> str:
    """Normalize a university name or code into a lowercase identifier."""
    raw = (university_name_or_code or "").strip()
    if not raw:
        return default
    return _UNIVERSITY_CODE_MAP.get(raw.lower(), _UNIVERSITY_CODE_MAP.get(raw, raw.lower()))


def build_course_key(university_code: str, academic_year: int, syllabus_id: str) -> str:
    """Build deterministic composite natural key `{university_code}:{academic_year}:{syllabus_id}`."""
    return f"{university_code.strip().lower()}:{int(academic_year)}:{str(syllabus_id).strip()}"


def build_group_key(university_code: str, department: str, academic_year: int, group_id: str) -> str:
    """Build composite natural key for CourseGroup scoping across universities."""
    return f"{university_code.strip().lower()}:{department.strip()}:{int(academic_year)}:{group_id.strip()}"


def build_subject_key(university_code: str, academic_year: int, normalized_name: str) -> str:
    """Build composite natural key for logical Subject nodes (`{univ}:{year}:{norm_name}`)."""
    return f"{university_code.strip().lower()}:{int(academic_year)}:{normalized_name.strip()}"


def build_seminar_key(university_code: str, academic_year: int, instructor_name: str) -> str:
    """Build composite natural key for instructor Seminar/Lab nodes (`{univ}:{year}:seminar:{instructor}`)."""
    return f"{university_code.strip().lower()}:{int(academic_year)}:seminar:{instructor_name.strip()}"


class CanonicalCourseRecord(BaseModel):
    """Unified course syllabus record across universities."""

    syllabus_id: str
    academic_year: int = 2026
    subject_name: str
    course_code: str | None = None
    timetable_code: str | None = None
    subtitle: str | None = None
    credits: float | None = None
    year_range: str | None = None
    class_name: str | None = None
    semester: str | None = None
    term_schedule: str | None = None
    language: str | None = None
    teaching_type: str | None = None
    detail_url: str | None = None
    description: str | None = None
    objectives: str | None = None
    instructors: list[Any] = Field(default_factory=list)
    department_codes: list[str] = Field(default_factory=list)
    faculties: list[str] = Field(default_factory=list)

    # University-agnostic extensions
    university_code: str | None = None
    course_key: str | None = None
    course_uuid: str | None = None
    delivery_mode: DeliveryMode | None = None
    registration_method: str | None = None


class CanonicalMemberCourse(BaseModel):
    raw_name: str | None = None
    normalized_name: str | None = None
    syllabus_id: str | None = None
    course_code: str | None = None
    course_key: str | None = None


class CanonicalCourseGroup(BaseModel):
    group_id: str
    label: str
    academic_year: int = 0
    semester: str | None = None
    member_courses: list[CanonicalMemberCourse] = Field(default_factory=list)


class CanonicalGroupEdge(BaseModel):
    source_group_id: str
    target_group_id: str
    edge_type: str = "prerequisite"
    is_major_connection: bool = True


class CanonicalCourseEdge(BaseModel):
    source_name: str
    target_name: str
    source_norm: str | None = None
    target_norm: str | None = None
    edge_type: CourseEdgeType
    is_mandatory: bool = False
    same_instructor: bool = False
    evidence: str = ""
    reason: str = ""
    source_origin: str = "curriculum"


class CanonicalSubjectNode(BaseModel):
    subject_key: str
    name: str
    normalized_name: str
    university_code: str
    academic_year: int = 2026
    credits: float | None = None
    req_type: str | None = None
    syllabus_ids: list[str] = Field(default_factory=list)


class CanonicalSeminarLink(BaseModel):
    syllabus_id: str
    course_key: str | None = None
    stage: str


class CanonicalSeminarNode(BaseModel):
    seminar_key: str
    name: str
    instructor_name: str
    university_code: str
    academic_year: int = 2026
    stages: list[str] = Field(default_factory=list)
    courses: list[CanonicalSeminarLink] = Field(default_factory=list)


class CanonicalCurriculumGraph(BaseModel):
    university_code: str | None = None
    university: str
    faculty: str
    department: str
    academic_year: int = 2026
    subjects: list[CanonicalSubjectNode] = Field(default_factory=list)
    seminars: list[CanonicalSeminarNode] = Field(default_factory=list)
    groups: list[CanonicalCourseGroup] = Field(default_factory=list)
    edges: list[CanonicalGroupEdge] = Field(default_factory=list)
    course_edges: list[CanonicalCourseEdge] = Field(default_factory=list)
