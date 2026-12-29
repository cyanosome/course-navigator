"""関西大学向けポリシー実装。"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from course_core.university.base import ElectiveOverflowAllocation

_PROMPTS_DIR = Path(__file__).resolve().parents[2] / "agent" / "prompts"


class KansaiPolicy:
    """関西大学（環境都市工学部等）の表記・単位充当・プロンプトポリシー。"""

    university_code = "kansai"

    def normalize_semester(self, raw: str | None) -> str | None:
        if raw is None:
            return None
        s = raw.strip()
        if "春" in s or "前期" in s:
            return "春"
        if "秋" in s or "後期" in s:
            return "秋"
        if "通年" in s:
            return "通年"
        return s or None

    def is_own_department(self, faculties: Sequence[str], own_faculty: str) -> bool:
        named = [faculty for faculty in faculties if faculty]
        return bool(named) and all(own_faculty.startswith(faculty) for faculty in named)

    def allocate_elective_overflow(
        self,
        *,
        general_designated_earned: float,
        general_designated_required: float,
        major_elective_required_earned: float,
        major_elective_required_target: float,
        wide_elective_target: float,
    ) -> ElectiveOverflowAllocation:
        designated_overflow = max(0.0, general_designated_earned - general_designated_required)
        major_elective_overflow = max(
            0.0, major_elective_required_earned - major_elective_required_target
        )
        return ElectiveOverflowAllocation(
            designated_overflow_to_elective=designated_overflow,
            elective_required_overflow_to_wide=0.0,
            major_elective_overflow_to_elective=major_elective_overflow,
        )

    def answer_prompt_path(self) -> Path:
        return _PROMPTS_DIR / "kansai_answer.md"

    def refine_prompt_path(self) -> Path:
        return _PROMPTS_DIR / "kansai_refine.md"
