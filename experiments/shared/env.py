"""隔離評価環境（cn-eval-*）および Gemini API 設定の共通ヘルパー。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

from google import genai

from experiments.shared.paths import REPO_ROOT

DEFAULT_EVAL_AGENT_MODEL: Final = "gemini-3.8-flash"
DEFAULT_EVAL_TEMPERATURE: Final = 0.2
ENV_HOST_PATHS: Final = (
    Path("/repo/.env.host"),
    Path("/backend_app/.env.host"),
    REPO_ROOT / ".env",
)
ENV_HOST_PATH: Final = ENV_HOST_PATHS[0]
_ALLOWED_EVAL_HOSTS: Final = {"cn-eval-pgvector", "cn-eval-neo4j", "localhost", "127.0.0.1"}


def read_host_env_var(name: str) -> str:
    """プロセス環境変数、無ければ .env.host / .env から値を読む（秘密値はログ出力しない）。"""
    direct = os.getenv(name, "").strip().strip("'\"")
    if direct and not (name == "GEMINI_API_KEY" and direct == "gemini"):
        return direct
    for candidate in ENV_HOST_PATHS:
        if not candidate.exists():
            continue
        prefix = f"{name}="
        for raw_line in candidate.read_text("utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or not line.startswith(prefix):
                continue
            val = line.split("=", 1)[1].strip().strip("'\"")
            if val:
                return val
    return ""


def load_gemini_key() -> str:
    key = read_host_env_var("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY not found in environment or /backend_app/.env.host")
    return key


def eval_pg_config() -> dict[str, str]:
    host = os.getenv("EVAL_DB_HOST", "cn-eval-pgvector")
    port = os.getenv("EVAL_DB_PORT", "5432")
    name = os.getenv("EVAL_DB_NAME", "coursenavigator_eval")
    user = os.getenv("EVAL_DB_USER", "eval")
    password = os.getenv("EVAL_DB_PASSWORD", "eval_password_only")
    if host not in _ALLOWED_EVAL_HOSTS:
        raise RuntimeError(f"Unsafe EVAL_DB_HOST for isolated eval: {host!r}")
    return {"host": host, "port": port, "name": name, "user": user, "password": password}


def eval_neo4j_config() -> tuple[str, str, str]:
    uri = os.getenv("EVAL_NEO4J_URI", "bolt://cn-eval-neo4j:7687")
    user = os.getenv("EVAL_NEO4J_USER", "neo4j")
    password = os.getenv("EVAL_NEO4J_PASSWORD", "eval_password_only")
    if not any(allowed in uri for allowed in _ALLOWED_EVAL_HOSTS):
        raise RuntimeError(f"Unsafe EVAL_NEO4J_URI for isolated eval: {uri!r}")
    return uri, user, password


def apply_eval_runtime_env(
    *,
    model: str = DEFAULT_EVAL_AGENT_MODEL,
    temperature: float = DEFAULT_EVAL_TEMPERATURE,
    enable_mcp: bool = True,
) -> dict[str, str]:
    """course_core.config / agent モジュールが隔離評価 DB と評価用モデルを参照するよう環境変数を設定する。"""
    pg = eval_pg_config()
    neo_uri, neo_user, neo_password = eval_neo4j_config()
    gemini_key = load_gemini_key()

    updates = {
        "DB_HOST": pg["host"],
        "DB_PORT": pg["port"],
        "DB_NAME": pg["name"],
        "DB_USER": pg["user"],
        "DB_PASSWORD": pg["password"],
        "NEO4J_URI": neo_uri,
        "NEO4J_USER": neo_user,
        "NEO4J_PASSWORD": neo_password,
        "GEMINI_API_KEY": gemini_key,
        "GOOGLE_API_KEY": gemini_key,
        "AGENT_MODEL": model,
        "AGENT_TEMPERATURE": str(temperature),
        "AGENT_ENABLE_MCP": "true" if enable_mcp else "false",
        "AGENT_LLM_ENABLED": "true",
    }
    for k, v in updates.items():
        os.environ[k] = v

    # 既に course_core.config が import 済みでも現在値に同期させる
    from course_core import config

    config.AGENT_MODEL = model
    config.AGENT_TEMPERATURE = temperature
    config.AGENT_ENABLE_MCP = enable_mcp
    config.AGENT_LLM_ENABLED = True
    config.GEMINI_API_KEY = gemini_key
    config.DB_HOST = pg["host"]
    config.DB_PORT = int(pg["port"])
    config.DB_NAME = pg["name"]
    config.DB_USER = pg["user"]
    config.DB_PASSWORD = pg["password"]
    config.NEO4J_URI = neo_uri
    config.NEO4J_USER = neo_user
    config.NEO4J_PASSWORD = neo_password

    return {
        "pg_host": pg["host"],
        "pg_db": pg["name"],
        "neo4j_uri": neo_uri,
        "model": model,
        "temperature": str(temperature),
    }


def make_genai_client() -> genai.Client:
    return genai.Client(api_key=load_gemini_key())
