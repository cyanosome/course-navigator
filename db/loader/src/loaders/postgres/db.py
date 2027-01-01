"""
Database connection management for PostgreSQL loaders and verification tools.

暗黙の既定値（127.0.0.1 / 5432 / admin / ダミーパスワード）や `/.dockerenv` による
ホスト書き換えは設けず、未設定時は明示的な RuntimeError で Fail-Fast させる。
"""

import os
from pathlib import Path
from typing import Any, Dict, Optional

import psycopg
from psycopg.rows import dict_row

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
ENV_LOCATIONS = [
    PROJECT_ROOT / "db" / ".env",
    PROJECT_ROOT / ".env",
]

REQUIRED_PG_ENVS = (
    "DB_HOST",
    "DB_PORT",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
)


def load_env_file_vars() -> Dict[str, str]:
    """Load key-value pairs from .env files without external dependencies."""
    vars_found: Dict[str, str] = {}
    for env_path in ENV_LOCATIONS:
        if env_path.exists():
            try:
                content = env_path.read_text(encoding="utf-8", errors="replace")
                for line in content.splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        vars_found[k.strip()] = v.strip().strip("'\"")
            except Exception:
                pass
    return vars_found


def _resolve_required(
    key: str,
    explicit: Optional[Any],
    file_vars: Dict[str, str],
) -> Optional[str]:
    if explicit is not None and str(explicit) != "":
        return str(explicit)
    env_val = os.getenv(key)
    if env_val:
        return env_val
    file_val = file_vars.get(key)
    if file_val:
        return file_val
    return None


def get_db_config(
    host: Optional[str] = None,
    port: Optional[int] = None,
    dbname: Optional[str] = None,
    user: Optional[str] = None,
    password: Optional[str] = None,
) -> Dict[str, Any]:
    """Resolve database connection configuration with Fail-Fast validation.

    Resolution order:
    1. Explicit arguments
    2. Environment variables (DB_HOST, DB_PORT, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD)
    3. .env files in db/.env or .env

    未設定の必須項目があれば RuntimeError を送出する。
    """
    file_vars = load_env_file_vars()

    resolved = {
        "DB_HOST": _resolve_required("DB_HOST", host, file_vars),
        "DB_PORT": _resolve_required("DB_PORT", port, file_vars),
        "POSTGRES_DB": _resolve_required("POSTGRES_DB", dbname, file_vars),
        "POSTGRES_USER": _resolve_required("POSTGRES_USER", user, file_vars),
        "POSTGRES_PASSWORD": _resolve_required("POSTGRES_PASSWORD", password, file_vars),
    }

    missing = [key for key in REQUIRED_PG_ENVS if not resolved[key]]
    if missing:
        raise RuntimeError(
            "必須の環境変数が設定されていません: "
            + ", ".join(missing)
            + "。.env（または環境変数）で明示的に指定してください。"
        )

    return {
        "host": resolved["DB_HOST"],
        "port": int(resolved["DB_PORT"]),
        "dbname": resolved["POSTGRES_DB"],
        "user": resolved["POSTGRES_USER"],
        "password": resolved["POSTGRES_PASSWORD"],
    }


def get_connection(
    config: Optional[Dict[str, Any]] = None,
    row_factory=dict_row,
) -> psycopg.Connection:
    """Create and return a new psycopg connection with dictionary rows by default."""
    cfg = config or get_db_config()
    return psycopg.connect(
        host=cfg["host"],
        port=cfg["port"],
        dbname=cfg["dbname"],
        user=cfg["user"],
        password=cfg["password"],
        row_factory=row_factory,
    )
