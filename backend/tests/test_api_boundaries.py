"""API 本番ゲート（/test/* および OpenAPI docs の無効化）の境界テスト。"""

from __future__ import annotations

import importlib

from fastapi.testclient import TestClient

from api import main as api_main
from course_core import config


def test_production_hides_test_routes_and_openapi(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("ENABLE_TEST_ROUTES", raising=False)
    monkeypatch.delenv("ENABLE_OPENAPI_DOCS", raising=False)
    try:
        importlib.reload(config)
        importlib.reload(api_main)

        assert api_main.app.openapi_url is None
        assert api_main.app.docs_url is None
        assert api_main.app.redoc_url is None
        assert api_main.ACTIVE_ROUTERS == api_main.PROD_ROUTERS

        client = TestClient(api_main.app)
        for blocked in (
            "/openapi.json",
            "/api/openapi.json",
            "/docs",
            "/api/docs",
            "/test/postgres",
            "/api/test/postgres",
            "/test/neo4j",
            "/api/test/neo4j",
            "/test/integrated",
            "/api/test/integrated",
            "/test/agent",
            "/api/test/agent",
        ):
            assert client.get(blocked).status_code == 404, f"{blocked} should be 404 in production"
    finally:
        monkeypatch.undo()
        importlib.reload(config)
        importlib.reload(api_main)


def test_development_enables_test_routes_and_openapi(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("ENABLE_TEST_ROUTES", raising=False)
    monkeypatch.delenv("ENABLE_OPENAPI_DOCS", raising=False)
    try:
        importlib.reload(config)
        importlib.reload(api_main)

        assert api_main.app.openapi_url == "/openapi.json"
        assert api_main.ACTIVE_ROUTERS == api_main.ALL_ROUTERS

        client = TestClient(api_main.app)
        res = client.get("/openapi.json")
        assert res.status_code == 200
        paths = set(res.json().get("paths", {}).keys())
        assert "/test/postgres" in paths
        assert "/api/test/postgres" in paths
        assert "/departments" in paths
        assert "/api/departments" in paths
    finally:
        monkeypatch.undo()
        importlib.reload(config)
        importlib.reload(api_main)
