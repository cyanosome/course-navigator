"""環境変数から DB 接続設定を読み込むモジュール。

DB / Neo4j の接続設定にはフォールバック（既定値）を設けない。
未設定の場合は起動時（lifespan）に明示的な RuntimeError で Fail-Fast する。
モジュール読み込みだけでは副作用を起こさない（`import api.main` を安全に保つ）。
"""

import os

# 実行環境（development / production）と本番APIゲート
APP_ENV = os.getenv("APP_ENV", "development").lower()
IS_PRODUCTION = APP_ENV == "production"
ENABLE_TEST_ROUTES = os.getenv(
    "ENABLE_TEST_ROUTES", "false" if IS_PRODUCTION else "true"
).lower() in ("true", "1", "yes")
ENABLE_OPENAPI_DOCS = os.getenv(
    "ENABLE_OPENAPI_DOCS", "false" if IS_PRODUCTION else "true"
).lower() in ("true", "1", "yes")

# PostgreSQL 接続設定（すべて .env / 環境変数で明示指定する）
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("POSTGRES_DB")
DB_USER = os.getenv("POSTGRES_USER")
DB_PASSWORD = os.getenv("POSTGRES_PASSWORD")

# Neo4j 接続設定（すべて .env / 環境変数で明示指定する）
NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USER = os.getenv("NEO4J_USER")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")

# LLM Agent 設定 (Google ADK & Neo4j MCP)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
# gemini-2.5-flash は新規 API ユーザーには 404（提供終了）を返すため 3.8-flash を既定にする。
# adk web の agent.py は gemini-3.5-flash を直書きしており、こちらとは揃っていない。
AGENT_MODEL = os.getenv("AGENT_MODEL", "gemini-3.5-flash-lite")
AGENT_TEMPERATURE = float(os.getenv("AGENT_TEMPERATURE", "0.2"))
AGENT_ENABLE_MCP = os.getenv("AGENT_ENABLE_MCP", "true").lower() in ("true", "1", "yes")
AGENT_INSTRUCTION_PATH = os.getenv(
    "AGENT_INSTRUCTION_PATH", "src/agent/prompts/compose_answer.md"
)

# 未設定時に起動を止める必須環境変数
REQUIRED_SECRETS = (
    "DB_HOST",
    "DB_PORT",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "NEO4J_URI",
    "NEO4J_USER",
    "NEO4J_PASSWORD",
)


def validate_required_env() -> None:
    """必須の DB / Neo4j 環境変数が設定されているか検証する。

    未設定のものがあれば RuntimeError を送出する。lifespan（起動時）から呼び出す。
    """
    missing = [name for name in REQUIRED_SECRETS if not os.getenv(name)]
    if missing:
        raise RuntimeError(
            "必須の環境変数が設定されていません: "
            + ", ".join(missing)
            + "。.env（または環境変数）で明示的に指定してください。"
        )
