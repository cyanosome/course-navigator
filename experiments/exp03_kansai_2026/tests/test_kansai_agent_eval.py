"""実験 A（Option 1: Neo4j 統一 4 条件）ツール分離・指標計算・temperature 設定の単体テスト。"""

from __future__ import annotations

import pytest
from google.adk.tools.base_toolset import BaseToolset

from agent import courses_tools
from experiments.exp03_kansai_2026.scripts.kansai_100_generator import Kansai100QuerySpec
from experiments.shared.agent_metrics import aggregate_records, build_corpus_lookups, format_summary_markdown, score_agent_run
from experiments.shared.agent_tools import (
    CONDITION_ALIASES,
    build_exp_a_agent,
    search_hybrid,
    search_vector,
    search_vector_meta,
)
from experiments.shared.corpus import DIRECT_PREREQ_RULES, load_kansai_bundle


class _StubToolset(BaseToolset):
    async def get_tools(self, readonly_context=None):
        return []

    async def close(self):
        return None


def test_build_exp_a_agent_orthogonal_tools_and_temp(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-only")
    stub_mcp = _StubToolset()
    a1 = build_exp_a_agent("A1_pure_graph_mcp", model="gemini-3.8-flash", temperature=0.2, mcp_toolset=stub_mcp)
    a2 = build_exp_a_agent("A2_pure_vector_tool", model="gemini-3.8-flash", temperature=0.2)
    a3 = build_exp_a_agent("A3_vector_metadata_tool", model="gemini-3.8-flash", temperature=0.2)
    a4 = build_exp_a_agent("A4_hybrid_graphrag_mcp", model="gemini-3.8-flash", temperature=0.2, mcp_toolset=stub_mcp)

    assert a1.tools == [stub_mcp, courses_tools.get_course_details]
    assert a2.tools == [search_vector, courses_tools.get_course_details]
    assert a3.tools == [search_vector_meta, courses_tools.get_course_details]
    assert a4.tools == [stub_mcp, search_hybrid, courses_tools.get_course_details]

    import re

    for ag in (a1, a2, a3, a4):
        assert ag.model == "gemini-3.8-flash"
        assert ag.generate_content_config.temperature == pytest.approx(0.2)
        # ADK の {var} テンプレート展開が誤発火しないことを保証
        assert not re.findall(r"\{[a-zA-Z_][a-zA-Z0-9_]*\}", ag.instruction)
    assert len(set(CONDITION_ALIASES.values())) == 4


@pytest.mark.data
def test_score_agent_run_and_aggregate():
    bundle = load_kansai_bundle()
    lookups = build_corpus_lookups(bundle.courses, bundle.curriculum_graph, DIRECT_PREREQ_RULES)

    first = bundle.courses[0]
    second = next(c for c in bundle.courses if c["course_code"] != first["course_code"])
    sid1, code1 = str(first["syllabus_id"]), str(first["course_code"])
    sid2, code2 = str(second["syllabus_id"]), str(second["course_code"])

    spec = Kansai100QuerySpec(
        question_id="q01",
        category="cat4_substitution",
        question="テスト質問",
        fulltext_query="テスト",
        relevance_grades={code1: 2},
        forbidden_codes=[code2],
        expected_exact_syllabus_ids=[sid1],
    )
    tool_calls = [{"name": "search_hybrid", "args": {}, "result_summary": f'{{"syllabus_id": "{sid1}"}}'}]

    m = score_agent_run(
        spec,
        cited_sids=[sid1, sid2],
        unverified_sids=["999999"],
        tool_calls=tool_calls,
        lookups=lookups,
        llm_calls=2,
        input_tokens=500,
        output_tokens=150,
        latency_ms=1200,
    )
    assert m.recall_10 == pytest.approx(1.0)
    assert m.exact_syllabus_match == pytest.approx(1.0)
    assert m.forbidden_count == 1
    assert m.unverified_count == 1
    assert m.unverified_rate == pytest.approx(1 / 3)
    # sid1 はツール出力内にあり、sid2 はツール出力外
    assert m.tool_grounded_rate == pytest.approx(0.5)

    summary = aggregate_records(
        [{"condition": "A4_hybrid_graphrag_mcp", "category": "cat4_substitution", "metrics": m.model_dump(), "error": None}]
    )
    md = format_summary_markdown(summary, model="gemini-3.8-flash", temperature=0.2)
    assert "A4_hybrid_graphrag_mcp" in md
    assert "gemini-3.8-flash" in md
