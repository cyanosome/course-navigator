"""
Database connection management for Neo4j graph loaders and verification tools.

暗黙の既定値（bolt://127.0.0.1:7687 / bolt://neo4j:7687 / neo4j / ダミーパスワード）は設けず、
未設定時は明示的な RuntimeError で Fail-Fast させる。
"""

import os
from typing import Dict, Optional

from neo4j import Driver, GraphDatabase

from src.loaders.postgres.db import load_env_file_vars

REQUIRED_NEO4J_ENVS = ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD")


def _resolve_required(
    key: str,
    explicit: Optional[str],
    file_vars: Dict[str, str],
) -> Optional[str]:
    if explicit:
        return explicit
    env_val = os.getenv(key)
    if env_val:
        return env_val
    file_val = file_vars.get(key)
    if file_val:
        return file_val
    return None


def get_neo4j_config(
    uri: Optional[str] = None,
    user: Optional[str] = None,
    password: Optional[str] = None,
) -> Dict[str, str]:
    """Resolve Neo4j connection configuration with Fail-Fast validation."""
    file_vars = load_env_file_vars()

    resolved = {
        "NEO4J_URI": _resolve_required("NEO4J_URI", uri, file_vars),
        "NEO4J_USER": _resolve_required("NEO4J_USER", user, file_vars),
        "NEO4J_PASSWORD": _resolve_required("NEO4J_PASSWORD", password, file_vars),
    }

    missing = [key for key in REQUIRED_NEO4J_ENVS if not resolved[key]]
    if missing:
        raise RuntimeError(
            "必須の環境変数が設定されていません: "
            + ", ".join(missing)
            + "。.env（または環境変数）で明示的に指定してください。"
        )

    return {
        "uri": resolved["NEO4J_URI"],
        "user": resolved["NEO4J_USER"],
        "password": resolved["NEO4J_PASSWORD"],
    }


def get_neo4j_driver(
    uri: Optional[str] = None,
    user: Optional[str] = None,
    password: Optional[str] = None,
) -> Driver:
    """Create a Neo4j driver using Fail-Fast environment configuration."""
    cfg = get_neo4j_config(uri=uri, user=user, password=password)
    return GraphDatabase.driver(cfg["uri"], auth=(cfg["user"], cfg["password"]))
