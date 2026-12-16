"""Pytest configuration for the top-level experiments/ suite.

Ensures that both:
- repository root (so `import experiments...` works regardless of cwd)
- `backend/src` (so `import agent`, `import course_core`, `import api` work)
- `backend/tests` (so legacy shared fixtures such as `fake_graph` work)
are resolvable both on the host/CI and inside `cn-eval-runner`.
"""

from __future__ import annotations

import sys
from pathlib import Path

_EXPERIMENTS_ROOT = Path(__file__).resolve().parent
_REPO_ROOT = _EXPERIMENTS_ROOT.parent
_BACKEND_ROOT = _REPO_ROOT / "backend"
_BACKEND_SRC = _BACKEND_ROOT / "src"
_BACKEND_TESTS = _BACKEND_ROOT / "tests"

for _path in (_REPO_ROOT, _EXPERIMENTS_ROOT, _BACKEND_SRC, _BACKEND_TESTS):
    _s = str(_path)
    if _path.exists() and _s not in sys.path:
        sys.path.insert(0, _s)
