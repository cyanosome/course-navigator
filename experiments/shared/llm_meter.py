"""Shared LLM request/token metering, retry classification, and ADK helper utilities."""

from __future__ import annotations

import os
from collections.abc import Sequence
import uuid

from google.adk import Event, Runner, Workflow
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.llm_agent import LlmAgent
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.sessions import InMemorySessionService
from google.genai import errors as genai_errors
from google.genai import types

from agent import runner
from agent.schemas import AnswerPayload

RETRYABLE_STATUS = (429, 503)
MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 30
RUN_TIMEOUT_SECONDS = 300
SET_MODEL_RESPONSE = "set_model_response"
ERROR_MAX_CHARS = 500
SECRET_ENV_NAMES = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "DB_PASSWORD", "NEO4J_PASSWORD")
_DEFAULT_USER_ID = "eval-runner"


class BudgetExhausted(RuntimeError):
    """全体の LLM リクエスト予算に達した（次のリクエストは送っていない）。"""


class RunCapExceeded(RuntimeError):
    """1実行あたりの LLM リクエスト上限に達した。"""


class RouteMismatch(RuntimeError):
    """条件が想定した経路（LLM ノード）を通らなかった。"""


class LlmMeter:
    """LlmAgent の before/after_model_callback として LLM リクエスト数とトークン数を数える。

    リクエストの中身は変えない。予算と1実行の上限は、リクエストを送る前に例外で止める。
    """

    def __init__(self, budget: int, per_run_cap: int) -> None:
        self.budget = budget
        self.per_run_cap = per_run_cap
        self.total = 0
        self.reset_run()

    def reset_run(self) -> None:
        self.run_requests = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.thoughts_tokens = 0
        self.model_versions: list[str] = []

    def before_model(
        self, callback_context: CallbackContext, llm_request: LlmRequest
    ) -> LlmResponse | None:
        if self.total >= self.budget:
            raise BudgetExhausted(f"LLM リクエストの予算 {self.budget} 回に達しました")
        if self.run_requests >= self.per_run_cap:
            raise RunCapExceeded(f"1実行あたりの上限 {self.per_run_cap} 回に達しました")
        self.total += 1
        self.run_requests += 1
        return None

    def after_model(
        self, callback_context: CallbackContext, llm_response: LlmResponse
    ) -> LlmResponse | None:
        usage = llm_response.usage_metadata
        if usage is not None:
            self.input_tokens += usage.prompt_token_count or 0
            self.output_tokens += usage.candidates_token_count or 0
            self.thoughts_tokens += usage.thoughts_token_count or 0
        version = llm_response.model_version
        if version and version not in self.model_versions:
            self.model_versions.append(version)
        return None

    def instrument(self, agent: LlmAgent) -> LlmAgent:
        agent.before_model_callback = self.before_model
        agent.after_model_callback = self.after_model
        return agent


def find_exception[E: BaseException](error: BaseException | None, kind: type[E]) -> E | None:
    """例外グループ（MCP の anyio が包む）と __cause__ をたどって kind の例外を探す。"""
    if error is None:
        return None
    if isinstance(error, kind):
        return error
    if isinstance(error, BaseExceptionGroup):
        for inner in error.exceptions:
            if (found := find_exception(inner, kind)) is not None:
                return found
    return find_exception(error.__cause__, kind)


def redact_secrets(text: str) -> str:
    for name in SECRET_ENV_NAMES:
        secret = os.environ.get(name)
        if secret:
            text = text.replace(secret, "***")
    return text


def describe_error(error: BaseException, *, timeout_seconds: int = RUN_TIMEOUT_SECONDS) -> str:
    if isinstance(error, TimeoutError):
        return f"TimeoutError: {timeout_seconds} 秒を超えました"
    return redact_secrets(f"{type(error).__name__}: {error}")[:ERROR_MAX_CHARS]


def retryable_status(error: BaseException | None) -> int | None:
    api_error = find_exception(error, genai_errors.APIError)
    if api_error is not None and api_error.code in RETRYABLE_STATUS:
        return api_error.code
    return None


def llm_node(workflow: Workflow) -> LlmAgent:
    """Workflow は構築時に LlmAgent を複製するので、実際に動くグラフ内のノードを取り出す。"""
    if workflow.graph is None:
        raise RuntimeError(f"{workflow.name} のグラフが構築されていません")
    agents = [node for node in workflow.graph.nodes if isinstance(node, LlmAgent)]
    if len(agents) != 1:
        raise RuntimeError(f"{workflow.name} の LlmAgent ノードが1つではありません: {len(agents)}")
    return agents[0]


async def run_events(node: Workflow, question: str, *, user_id: str = _DEFAULT_USER_ID) -> list[Event]:
    active = Runner(node=node, session_service=InMemorySessionService(), auto_create_session=True)
    return [
        event
        async for event in active.run_async(
            user_id=user_id,
            session_id=uuid.uuid4().hex,
            new_message=types.Content(role="user", parts=[types.Part(text=question)]),
        )
    ]


def message_text(event: Event) -> str | None:
    """終端の LlmAgent ノードが出した最終メッセージ（構造化出力の JSON 文字列）を返す。"""
    is_final_message = (
        not event.partial
        and event.node_info is not None
        and event.node_info.message_as_output
        and event.content is not None
        and event.content.role == "model"
        and not event.get_function_calls()
    )
    if not is_final_message:
        return None
    text = "".join(part.text for part in event.content.parts or [] if part.text and not part.thought)
    return text if text.strip() else None


def final_payload(events: Sequence[Event]) -> AnswerPayload:
    """終端ノードの出力を取り出す。関数ノードは AnswerPayload、LlmAgent ノードは JSON 文字列。"""
    for event in reversed(events):
        if isinstance(event.output, AnswerPayload):
            return event.output
        if isinstance(event.output, dict):
            return AnswerPayload.model_validate(event.output)
        if (text := message_text(event)) is not None:
            return AnswerPayload.model_validate_json(text)
    for event in reversed(events):
        if (
            not event.partial
            and event.content is not None
            and event.content.role == "model"
            and not event.get_function_calls()
        ):
            text = "".join(part.text for part in event.content.parts or [] if part.text and not part.thought)
            if text.strip():
                return AnswerPayload.model_validate_json(text)
    raise RuntimeError("Workflow が AnswerPayload を返しませんでした")


def node_sequence(events: Sequence[Event]) -> list[str]:
    return runner._collapse_repeats(
        name for event in events if (name := runner._node_name(event)) is not None
    )
