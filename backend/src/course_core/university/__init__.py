"""大学別ポリシー抽象化パッケージ（UniversityManager / UniversityPolicy）。"""

from course_core.university.base import UniversityPolicy
from course_core.university.manager import UniversityManager

__all__ = ["UniversityManager", "UniversityPolicy"]
