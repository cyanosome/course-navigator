"""大学別ポリシー解決マネージャ（Fail-Fast レジストリ）。"""

from __future__ import annotations

import re

from course_core.university.base import UniversityPolicy
from course_core.university.kansai import KansaiPolicy
from course_core.university.komazawa import KomazawaPolicy

_UNIVERSITY_CODE_RE = re.compile(r"^[a-z0-9_]+$")


class UniversityManager:
    """`university_code` から対応する `UniversityPolicy` を解決する。未登録コードは Fail-Fast。"""

    _policies: dict[str, UniversityPolicy] = {
        "kansai": KansaiPolicy(),
        "komazawa": KomazawaPolicy(),
    }

    @classmethod
    def register(cls, policy: UniversityPolicy) -> None:
        code = cls.validate_code(policy.university_code)
        cls._policies[code] = policy

    @classmethod
    def validate_code(cls, university_code: str) -> str:
        if not isinstance(university_code, str) or not _UNIVERSITY_CODE_RE.fullmatch(university_code):
            raise ValueError(
                f"Invalid university_code {university_code!r}: must match ^[a-z0-9_]+$"
            )
        return university_code

    @classmethod
    def get(cls, university_code: str) -> UniversityPolicy:
        code = cls.validate_code(university_code)
        policy = cls._policies.get(code)
        if policy is None:
            known = ", ".join(sorted(cls._policies))
            raise KeyError(
                f"Unknown university_code {code!r} (registered: {known})"
            )
        return policy

    @classmethod
    def registered_codes(cls) -> tuple[str, ...]:
        return tuple(sorted(cls._policies))
