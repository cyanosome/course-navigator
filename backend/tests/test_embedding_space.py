"""Unit tests for Backend Neo4j EmbeddingSpace resolution and Fail-Fast validation."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from services.embedding import (
    DEFAULT_DIMENSION,
    DEFAULT_EMBEDDING_MODEL,
    EmbeddingSpaceMismatchError,
    resolve_embedding_service_for_session,
)


def _mock_session_with_record(record: dict | None) -> MagicMock:
    result = MagicMock()
    result.single = AsyncMock(return_value=record)
    session = MagicMock()
    session.run = AsyncMock(return_value=result)
    return session


def test_resolve_embedding_service_fallback_when_no_node() -> None:
    session = _mock_session_with_record(None)
    svc = asyncio.run(resolve_embedding_service_for_session(session))
    assert svc.model == DEFAULT_EMBEDDING_MODEL
    assert svc.dimension == DEFAULT_DIMENSION


def test_resolve_embedding_service_known_profile() -> None:
    session = _mock_session_with_record(
        {
            "embedding_key": "google-genai:gemini-embedding-001:d768:cosine:norm",
            "provider": "google-genai",
            "model": "gemini-embedding-001",
            "dimension": 768,
            "query_task_type": None,
            "normalized": True,
        }
    )
    svc = asyncio.run(resolve_embedding_service_for_session(session))
    assert svc.model == "gemini-embedding-001"
    assert svc.dimension == 768
    assert svc.normalized is True


def test_resolve_embedding_service_dynamic_google_genai() -> None:
    session = _mock_session_with_record(
        {
            "embedding_key": "google-genai:gemini-embedding-002:d1536:cosine:norm",
            "provider": "google-genai",
            "model": "gemini-embedding-002",
            "dimension": 1536,
            "query_task_type": "RETRIEVAL_QUERY",
            "normalized": True,
        }
    )
    svc = asyncio.run(resolve_embedding_service_for_session(session))
    assert svc.model == "gemini-embedding-002"
    assert svc.dimension == 1536
    assert svc.task_type == "RETRIEVAL_QUERY"


def test_resolve_embedding_service_fail_fast_on_unknown_provider() -> None:
    session = _mock_session_with_record(
        {
            "embedding_key": "openai:text-embedding-3-large:d3072:cosine:norm",
            "provider": "openai",
            "model": "text-embedding-3-large",
            "dimension": 3072,
            "query_task_type": None,
            "normalized": True,
        }
    )
    with pytest.raises(EmbeddingSpaceMismatchError):
        asyncio.run(resolve_embedding_service_for_session(session))
