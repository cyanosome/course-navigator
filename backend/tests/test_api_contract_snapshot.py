"""frontend が手で写している backend の定数を JSON に書き出し、ずれを検出する（API 契約の差分テスト）。

JSON は frontend/tests/contract/backend-contract.json。frontend の tests/contract/apiContract.test.ts が同じ JSON を読み、
frontend の定数と照らす。backend の定数を変えるとこのテストが落ちる。意図した変更なら、backend で次を走らせて
JSON を作り直し、frontend の写しも直す:

    UPDATE_API_CONTRACT=1 uv run pytest tests/test_api_contract_snapshot.py

同意書の番号の形は、正規表現の方言（Pydantic の Rust の regex と JavaScript の RegExp）が違うので、
文字列を比べず、同じ見本を両方に当てた結果で照らす。見本の結果は backend の ConsentIn に通して決める。

frontend のディレクトリが無い環境（compose の backend コンテナは ./backend だけを /backend_app に載せる）では
JSON と照らせないので skip する。ただし CI（環境変数 CI が true か 1。大文字小文字は問わない）では skip せずに落とす。
書き直し（UPDATE_API_CONTRACT=1）は、CI のときと frontend が無いときは断って落とす。
"""

import json
import os
from pathlib import Path
from typing import Any, Final

import pytest
from fastapi import FastAPI
from pydantic import BaseModel, ValidationError

from agent import route_options
from agent.route_options import AssistIn
from api import contract
from api.routers import assist, catalog
from api.routers import research as research_router
from course_core.catalog import search
from course_core.diagnose import primitives
from course_core.research import events
from course_core.schemas import diagnose as diagnose_schemas
from course_core.schemas.research import ConsentIn

# テストファイル（backend/tests）から見た ../../frontend/tests/contract/backend-contract.json
CONTRACT_JSON: Final = Path(__file__).resolve().parents[2] / "frontend" / "tests" / "contract" / "backend-contract.json"
FRONTEND_DIR: Final = CONTRACT_JSON.parents[2]
UPDATE_ENV: Final = "UPDATE_API_CONTRACT"
# GitHub Actions は CI=true を立てる。大文字小文字を問わず true か 1 なら CI とみなす
CI_ENV: Final = "CI"
_CI_VALUES: Final = frozenset({"true", "1"})
_UPDATE_COMMAND: Final = f"{UPDATE_ENV}=1 uv run pytest tests/test_api_contract_snapshot.py"
_ABOUT: Final = (
    "backend/tests/test_api_contract_snapshot.py が backend の定数から書き出す。手で直さない。"
    f"作り直すときは backend で {_UPDATE_COMMAND} を走らせる。"
    "frontend/tests/contract/apiContract.test.ts が frontend の定数と照らす。"
)

# 同意書の番号（ConsentIn.form_serial）の見本。結果（受け付けるか）は ConsentIn に通して決める。
# 長さの境目（1・16・17 文字）、使えない記号、全角、末尾の改行（Python の re の $ は改行の前でも合う）を入れる。
_FORM_SERIAL_SAMPLES: Final = (
    "1",
    "A-001",
    "abcDEF-123",
    "0123456789ABCDEF",
    "0123456789ABCDEFG",
    "",
    "A_001",
    "A 001",
    "A+1",
    "A/1",
    "A.1",
    "Ａ001",
    "１２３",
    "同意-1",
    "A1\n",
)
_DUMMY_CONSENT_VERSION: Final = "v1"


def _schema_property(model: type[BaseModel], name: str) -> dict[str, Any]:
    """Pydantic の型の JSON Schema の1項目（API が外に示す制約）。"""
    return model.model_json_schema()["properties"][name]


def _form_serial_accepted(value: str) -> bool:
    try:
        ConsentIn.model_validate({"consent_version": _DUMMY_CONSENT_VERSION, "form_serial": value, "agreed": True})
    except ValidationError as exc:
        locations = {error["loc"] for error in exc.errors()}
        if locations != {("form_serial",)}:
            raise AssertionError(f"form_serial 以外の項目で断られた: {locations}") from exc
        return False
    return True


def _courses_limit() -> dict[str, Any]:
    """D4 GET /courses の limit（1回の件数）の制約。OpenAPI に出る値を読む。"""
    app = FastAPI()
    app.include_router(catalog.router)
    parameters = app.openapi()["paths"]["/courses"]["get"]["parameters"]
    return next(parameter["schema"] for parameter in parameters if parameter["name"] == "limit")


def build_contract() -> dict[str, Any]:
    """frontend が写している backend の定数（JSON に書き出す形）。"""
    return {
        "_about": _ABOUT,
        # api/contract.py の CONTRACT_VERSION ↔ frontend の apiTypes.ts の CONTRACT_VERSION
        "contract_version": contract.CONTRACT_VERSION,
        # schemas/research.py の ConsentIn.form_serial ↔ apiTypes.ts の FORM_SERIAL_PATTERN（pattern は参考。照らすのは samples）
        "form_serial": {
            "pattern": _schema_property(ConsentIn, "form_serial")["pattern"],
            "samples": [
                {"value": value, "accepted": _form_serial_accepted(value)} for value in _FORM_SERIAL_SAMPLES
            ],
        },
        # agent/route_options.py の PLAN_* ↔ apiTypes.ts の PLAN_CONTEXT_LIMITS
        "plan_context": {
            "summary_max_chars": route_options.PLAN_SUMMARY_MAX_CHARS,
            "terms_max": route_options.PLAN_TERMS_MAX,
            "ids_per_term_max": route_options.PLAN_IDS_PER_TERM_MAX,
            "year_max": route_options.PLAN_YEAR_MAX,
        },
        # schemas/diagnose.py の COMPLETED_MAX など ↔ apiTypes.ts の HISTORY_LIMITS
        "history": {
            "completed_max": diagnose_schemas.COMPLETED_MAX,
            "registered_terms_max": diagnose_schemas.REGISTERED_TERMS_MAX,
            "registered_ids_per_term_max": diagnose_schemas.REGISTERED_IDS_PER_TERM_MAX,
        },
        "assist": {
            # AssistIn.question の max_length ↔ diagnose.ts の QUESTION_MAX_CHARS
            "question_max_chars": _schema_property(AssistIn, "question")["maxLength"],
            # routers/assist.py の ASSIST_TIMEOUT_SECONDS。frontend の state.ts の ASK_TIMEOUT_MS より短い約束
            "timeout_seconds": assist.ASSIST_TIMEOUT_SECONDS,
        },
        # catalog/search.py の MAX_QUERY_* と routers/catalog.py の limit の上限 ↔ keyword.ts の MAX_WORDS・MAX_QUERY_CHARS・
        # PAGE_SIZE（上限以下か。画面は limit を毎回送るので、limit の既定は照らさない）
        "course_search": {
            "max_query_words": search.MAX_QUERY_WORDS,
            "max_query_chars": search.MAX_QUERY_CHARS,
            "limit_max": _courses_limit()["maximum"],
        },
        # diagnose/primitives.py の slot_avoid の曜日・時限 ↔ status.ts の CHECK_DAYS・CHECK_PERIODS
        "checkpoint": {
            "days": list(primitives._DAYS),
            "periods": list(range(primitives._PERIOD_MIN, primitives._PERIOD_MAX + 1)),
        },
        # research/events.py の CLIENT_EVENT_TYPES ↔ apiTypes.ts の CLIENT_EVENT_TYPES（並びは問わない）
        "client_event_types": sorted(events.CLIENT_EVENT_TYPES),
    }


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    """入れ子の dict を「a.b」の名前の1段にする（配列はそのまま1つの値）。"""
    if not isinstance(value, dict):
        return {prefix: value}
    flat: dict[str, Any] = {}
    for key, item in value.items():
        flat.update(_flatten(item, f"{prefix}.{key}" if prefix else key))
    return flat


def _describe(key: str, backend_value: Any, saved_value: Any) -> str:
    """ずれた1項目の説明。配列は、片方にだけある要素を出す（並びだけが違うときは全体を出す）。"""
    if isinstance(backend_value, list) and isinstance(saved_value, list):
        backend_only = [item for item in backend_value if item not in saved_value]
        saved_only = [item for item in saved_value if item not in backend_value]
        if backend_only or saved_only:
            return f"- {key}: backend にだけある {backend_only!r}、JSON にだけある {saved_only!r}"
    return f"- {key}: backend は {backend_value!r}、JSON は {saved_value!r}"


def _differences(backend: dict[str, Any], saved: dict[str, Any]) -> list[str]:
    expected, actual = _flatten(backend), _flatten(saved)
    lines = []
    for key in sorted(expected.keys() | actual.keys()):
        if key not in actual:
            lines.append(f"- {key}: JSON に無い（backend は {expected[key]!r}）")
        elif key not in expected:
            lines.append(f"- {key}: backend に無い（JSON は {actual[key]!r}）")
        elif expected[key] != actual[key]:
            lines.append(_describe(key, expected[key], actual[key]))
    return lines


def _in_ci() -> bool:
    return os.environ.get(CI_ENV, "").lower() in _CI_VALUES


def _write_contract(data: dict[str, Any]) -> None:
    CONTRACT_JSON.parent.mkdir(parents=True, exist_ok=True)
    CONTRACT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def test_research_router_copies_the_contract_version():
    """研究の口（routers/research.py）が持つ約束のヘッダと版の写しが、api/contract.py と同じ。"""
    assert research_router.CONTRACT_HEADER == contract.CONTRACT_HEADER
    assert research_router.CONTRACT_VERSION == contract.CONTRACT_VERSION


def test_form_serial_samples_have_both_outcomes():
    """見本に、受け付けるものと断るものの両方がある（片方だけでは形の照らし合わせにならない）。"""
    outcomes = {_form_serial_accepted(value) for value in _FORM_SERIAL_SAMPLES}
    assert outcomes == {True, False}


def test_backend_contract_json_matches_backend_constants():
    """frontend が読む JSON が、backend の今の定数と同じ。ずれたら、どの項目かと作り直し方を出す。"""
    backend = build_contract()
    update = os.environ.get(UPDATE_ENV) == "1"
    if update and _in_ci():
        raise AssertionError(f"CI では JSON を書き直さない。{UPDATE_ENV}=1 を外してください。")
    if not FRONTEND_DIR.is_dir():
        if update:
            raise AssertionError(
                f"frontend が無いので書き直せない: {FRONTEND_DIR}。リポ全体のある所で {_UPDATE_COMMAND} を走らせてください。"
            )
        reason = (
            f"frontend のディレクトリがありません: {FRONTEND_DIR}。"
            "backend だけを載せたコンテナの中など、frontend が無い環境では照らせない。"
        )
        if _in_ci():
            raise AssertionError(f"{reason}CI（環境変数 {CI_ENV} が true か 1）ではリポ全体を checkout して照らすので落とします。")
        pytest.skip(reason)
    if update:
        _write_contract(backend)
        return
    if not CONTRACT_JSON.is_file():
        raise AssertionError(f"JSON がありません: {CONTRACT_JSON}\n作るには backend で {_UPDATE_COMMAND}")
    saved = json.loads(CONTRACT_JSON.read_text(encoding="utf-8"))
    differences = _differences(backend, saved)
    assert not differences, (
        f"backend の定数と {CONTRACT_JSON.name} がずれています:\n"
        + "\n".join(differences)
        + f"\n意図した変更なら、backend で {_UPDATE_COMMAND} を走らせて JSON を作り直し、"
        "frontend の写し（frontend/tests/contract/apiContract.test.ts が照らす定数）も直してください。"
    )
