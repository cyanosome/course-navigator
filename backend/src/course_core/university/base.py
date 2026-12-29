"""大学別ポリシーの共通プロトコル定義。"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class ElectiveOverflowAllocation:
    """指定科目・選択必修の超過分を他区分へ充当した結果。"""

    designated_overflow_to_elective: float = 0.0
    elective_required_overflow_to_wide: float = 0.0
    major_elective_overflow_to_elective: float = 0.0


class UniversityPolicy(Protocol):
    """大学ごとの仕様差（学期表記・自学部判定・単位充当・プロンプト）をカプセル化する。"""

    university_code: str

    def normalize_semester(self, raw: str | None) -> str | None:
        """学期表記を正規化する（例: '春学期'/'前期' → '春'）。"""

    def is_own_department(self, faculties: Sequence[str], own_faculty: str) -> bool:
        """科目の対象学部表記が自学部のみかを判定する。"""

    def allocate_elective_overflow(
        self,
        *,
        general_designated_earned: float,
        general_designated_required: float,
        major_elective_required_earned: float,
        major_elective_required_target: float,
        wide_elective_target: float,
    ) -> ElectiveOverflowAllocation:
        """指定科目・選択必修の超過単位を他区分へ配分する。"""

    def answer_prompt_path(self) -> Path:
        """大学別の回答生成用システムプロンプトパスを返す。"""

    def refine_prompt_path(self) -> Path:
        """大学別のプラン微修正用システムプロンプトパスを返す。"""
