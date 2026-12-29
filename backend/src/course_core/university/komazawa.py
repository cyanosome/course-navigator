"""駒澤大学（GMS 学部等）向けポリシー実装。"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from course_core.university.base import ElectiveOverflowAllocation

_PROMPTS_DIR = Path(__file__).resolve().parents[2] / "agent" / "prompts"


class KomazawaPolicy:
    """駒澤大学 GMS の表記・単位充当・プロンプトポリシー。"""

    university_code = "komazawa"

    def normalize_semester(self, raw: str | None) -> str | None:
        if raw is None:
            return None
        s = raw.strip()
        if "前期" in s or "春" in s:
            return "前期"
        if "後期" in s or "秋" in s:
            return "後期"
        if "通年" in s:
            return "通年"
        return s or None

    def is_own_department(self, faculties: Sequence[str], own_faculty: str) -> bool:
        named = [faculty.strip() for faculty in faculties if faculty and faculty.strip()]
        return bool(named) and all(
            f == own_faculty or own_faculty in f or f in own_faculty for f in named
        )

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
        el_req_overflow = max(
            0.0, major_elective_required_earned - major_elective_required_target
        )
        return ElectiveOverflowAllocation(
            designated_overflow_to_elective=designated_overflow,
            elective_required_overflow_to_wide=el_req_overflow if wide_elective_target > 0 else 0.0,
            major_elective_overflow_to_elective=0.0 if wide_elective_target > 0 else el_req_overflow,
        )

    def answer_prompt_path(self) -> Path:
        return _PROMPTS_DIR / "compose_answer.md"

    def refine_prompt_path(self) -> Path:
        return _PROMPTS_DIR / "kansai_refine.md"
