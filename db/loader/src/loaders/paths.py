"""Centralized parsed dataset path resolution for db/loader."""

from __future__ import annotations

import os
from pathlib import Path

LOADER_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_PARSED_ROOT = LOADER_ROOT / "data" / "parsed"


def resolve_parsed_root() -> Path:
    """Resolve the parsed data root directory.

    Priority:
      1. COURSE_DATA_DIR / PARSED_DATA_DIR environment variable
      2. db/loader/data/parsed (populated via `make fetch-data`)
    """
    env_dir = os.getenv("COURSE_DATA_DIR") or os.getenv("PARSED_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    return DEFAULT_PARSED_ROOT


def resolve_university_dir(university: str = "kansai", academic_year: int = 2026) -> Path:
    """Resolve `<parsed_root>/university/<university>/<academic_year>`."""
    return resolve_parsed_root() / "university" / university / str(academic_year)
