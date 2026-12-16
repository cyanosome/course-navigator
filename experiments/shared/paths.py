"""Centralized path resolution for host, CI, and cn-eval-runner container environments."""

from __future__ import annotations

import os
from pathlib import Path

SHARED_DIR = Path(__file__).resolve().parent
EXPERIMENTS_ROOT = SHARED_DIR.parent
REPO_ROOT = EXPERIMENTS_ROOT.parent
BACKEND_ROOT = REPO_ROOT / "backend"
BACKEND_SRC = BACKEND_ROOT / "src"
BACKEND_TESTS = BACKEND_ROOT / "tests"
GOLDEN_PATH = BACKEND_TESTS / "golden" / "questions.json"
SEED_PATH = BACKEND_ROOT / "seed" / "courses.json"


def resolve_komazawa_data_dir() -> Path | None:
    """Resolve the Komazawa 2026 parsed ingestion directory across host, CI, and Docker."""
    env_dir = os.getenv("KOMAZAWA_DATA_DIR")
    candidates: list[Path] = []
    if env_dir:
        candidates.append(Path(env_dir))
    candidates.extend(
        [
            REPO_ROOT / "db" / "loader" / "data" / "parsed" / "university" / "komazawa" / "2026",
            REPO_ROOT.parent / "course-navigator-ingestion" / "data" / "parsed" / "university" / "komazawa" / "2026",
            Path("/komazawa_data"),
            Path("/tmp/komazawa_data"),
        ]
    )
    for candidate in candidates:
        if (candidate / "gms_specialized_courses_detail.json").exists():
            return candidate
    return None


def resolve_kansai_data_dir() -> Path:
    """Resolve the Kansai 2026 parsed ingestion directory (raises or returns fallback Path)."""
    env_dir = os.getenv("EVAL_DATA_DIR") or os.getenv("KANSAI_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    for candidate in (
        REPO_ROOT / "db" / "loader" / "data" / "parsed" / "university" / "kansai" / "2026",
        REPO_ROOT.parent / "course-navigator-ingestion" / "data" / "parsed" / "university" / "kansai" / "2026",
        Path("/kansai_data"),
    ):
        if candidate.exists():
            return candidate
    return REPO_ROOT / "db" / "loader" / "data" / "parsed" / "university" / "kansai" / "2026"
