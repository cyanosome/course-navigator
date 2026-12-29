"""Backend の OpenAPI スキーマおよび Frontend 用 TypeScript 型定義をオフラインで生成・検証するスクリプト。

DB・LLM への接続やサーバー起動を行わずに `PROD_ROUTERS` の OpenAPI 定義を抽出し、
`frontend/openapi.snapshot.json` と `frontend/src/navi/generated/apiSchema.ts` を出力する。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

# 本番契約対象（PROD_ROUTERS）のみ・OpenAPI 有効でアプリを構築する
os.environ.setdefault("APP_ENV", "production")
os.environ["ENABLE_OPENAPI_DOCS"] = "true"
os.environ["ENABLE_TEST_ROUTES"] = "false"

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_SRC = REPO_ROOT / "backend" / "src"
if str(BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(BACKEND_SRC))

from api.main import app  # noqa: E402

DEFAULT_OPENAPI_OUT = REPO_ROOT / "frontend" / "openapi.snapshot.json"
DEFAULT_TS_OUT = REPO_ROOT / "frontend" / "src" / "navi" / "generated" / "apiSchema.ts"

_IDENT_RE = re.compile(r"[^A-Za-z0-9_]")


def _ts_ident(name: str) -> str:
    cleaned = _IDENT_RE.sub("_", name)
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"_{cleaned}"
    return cleaned


def _schema_to_ts(schema: dict[str, Any], indent: int = 0) -> str:
    if "$ref" in schema:
        ref = str(schema["$ref"])
        return _ts_ident(ref.rsplit("/", 1)[-1])

    if "const" in schema:
        return json.dumps(schema["const"], ensure_ascii=False)

    if "enum" in schema:
        return " | ".join(json.dumps(v, ensure_ascii=False) for v in schema["enum"])

    for key in ("anyOf", "oneOf"):
        if key in schema:
            parts = [_schema_to_ts(sub, indent) for sub in schema[key]]
            return " | ".join(dict.fromkeys(parts))

    if "allOf" in schema:
        parts = [_schema_to_ts(sub, indent) for sub in schema["allOf"]]
        return " & ".join(parts)

    schema_type = schema.get("type")
    if isinstance(schema_type, list):
        return " | ".join(_schema_to_ts({**schema, "type": t}, indent) for t in schema_type)

    if schema_type == "string":
        return "string"
    if schema_type in ("integer", "number"):
        return "number"
    if schema_type == "boolean":
        return "boolean"
    if schema_type == "null":
        return "null"
    if schema_type == "array":
        items = schema.get("items")
        if isinstance(items, dict):
            inner = _schema_to_ts(items, indent)
            if " | " in inner or " & " in inner:
                return f"Array<{inner}>"
            return f"{inner}[]"
        return "unknown[]"
    if schema_type == "object" or "properties" in schema or "additionalProperties" in schema:
        props = schema.get("properties")
        additional = schema.get("additionalProperties")
        required = set(schema.get("required", []))
        if not props:
            if isinstance(additional, dict):
                val_type = _schema_to_ts(additional, indent)
                return f"Record<string, {val_type}>"
            return "Record<string, unknown>"
        pad = "  " * (indent + 1)
        close_pad = "  " * indent
        lines: list[str] = ["{"]
        for prop_name, prop_schema in props.items():
            opt = "" if prop_name in required else "?"
            prop_key = prop_name if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", prop_name) else json.dumps(prop_name)
            ts_type = _schema_to_ts(prop_schema, indent + 1)
            lines.append(f"{pad}{prop_key}{opt}: {ts_type}")
        if isinstance(additional, dict):
            lines.append(f"{pad}[key: string]: {_schema_to_ts(additional, indent + 1)}")
        elif additional is True:
            lines.append(f"{pad}[key: string]: unknown")
        lines.append(f"{close_pad}}}")
        return "\n".join(lines)

    return "unknown"


def render_typescript(spec: dict[str, Any]) -> str:
    schemas: dict[str, Any] = spec.get("components", {}).get("schemas", {})
    paths: dict[str, Any] = spec.get("paths", {})

    lines: list[str] = [
        "/**",
        " * Auto-generated from Backend FastAPI OpenAPI schema (`PROD_ROUTERS`).",
        " * Do not edit manually. Run `uv run python scripts/export_openapi.py` in `backend/`.",
        " */",
        "",
        "export const OPENAPI_PATHS = [",
    ]
    for path in sorted(paths):
        lines.append(f"  {json.dumps(path)},")
    lines.append("] as const")
    lines.append("")
    lines.append("export type OpenApiPath = (typeof OPENAPI_PATHS)[number]")
    lines.append("")

    for name in sorted(schemas):
        schema = schemas[name]
        ident = _ts_ident(name)
        ts_body = _schema_to_ts(schema, 0)
        if ts_body.startswith("{") and " & " not in ts_body and " | " not in ts_body:
            lines.append(f"export interface {ident} {ts_body}")
        else:
            lines.append(f"export type {ident} = {ts_body}")
        lines.append("")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Export and verify FastAPI OpenAPI schema & TS types")
    parser.add_argument("--openapi-out", type=Path, default=DEFAULT_OPENAPI_OUT)
    parser.add_argument("--ts-out", type=Path, default=DEFAULT_TS_OUT)
    parser.add_argument("--check", action="store_true", help="Verify files match generated output without modifying")
    args = parser.parse_args()

    spec = app.openapi()
    openapi_text = json.dumps(spec, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ts_text = render_typescript(spec)

    if args.check:
        mismatches: list[str] = []
        for path, expected in ((args.openapi_out, openapi_text), (args.ts_out, ts_text)):
            if not path.exists():
                mismatches.append(f"missing: {path}")
            elif path.read_text(encoding="utf-8") != expected:
                mismatches.append(f"out-of-date: {path}")
        if mismatches:
            sys.stderr.write("OpenAPI contract drift detected:\n  " + "\n  ".join(mismatches) + "\n")
            sys.stderr.write("Run: cd backend && uv run python scripts/export_openapi.py\n")
            return 1
        return 0

    for path, content in ((args.openapi_out, openapi_text), (args.ts_out, ts_text)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
