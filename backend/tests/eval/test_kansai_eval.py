"""関西大学データベース比較実験ハーネスの単体テスト。"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from eval.kansai_corpus import (
    load_eval_db_config,
    matches_constraints,
    normalize_course_title,
    resolve_title_candidates,
)
from eval.kansai_metrics import (
    csr_at_k,
    forbidden_at_k,
    ndcg_at_k,
    ppc_at_k,
    pvr_at_k,
    recall_at_k,
)
from eval.kansai_retrievers import (
    KansaiRankedItem,
    _cypher_constraint_clause,
    _dedup_by_course_code,
    _pg_constraint_sql,
    _sanitize_fulltext_query,
)

SPECS_PATH = Path(__file__).resolve().parents[2] / "eval" / "specs" / "kansai_query_specs.json"


def test_eval_db_config_rejects_production_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVAL_DB_HOST", "postgres")
    with pytest.raises(ValueError, match="安全ガード"):
        load_eval_db_config()

    monkeypatch.setenv("EVAL_DB_HOST", "cn-eval-pgvector")
    monkeypatch.setenv("EVAL_NEO4J_URI", "bolt://neo4j:7687")
    with pytest.raises(ValueError, match="安全ガード"):
        load_eval_db_config()

    monkeypatch.setenv("EVAL_NEO4J_URI", "bolt://cn-eval-neo4j:7687")
    cfg = load_eval_db_config()
    assert cfg.pg_host == "cn-eval-pgvector"
    assert cfg.neo4j_uri == "bolt://cn-eval-neo4j:7687"


def test_title_normalization_and_constraints() -> None:
    assert normalize_course_title("物理化学Ⅱ") == "物理化学２"
    assert normalize_course_title("ユニットオペレーションⅠ") == "ユニットオペレーション１"
    assert resolve_title_candidates("微分積分Ⅱ・演習Ⅱ") == (
        "数学を学ぶ（微分積分２）",
        "数学を学ぶ（微分積分演習２）",
    )
    assert matches_constraints({"year_range": "２年次", "semester": "春"}, {"year": 2, "term": "春学期"})
    assert matches_constraints({"year_range": "２年次", "semester": "通年"}, {"year": 2, "term": "春学期"})
    assert not matches_constraints({"year_range": "３年次", "semester": "春"}, {"year": 2, "term": "春学期"})
    assert not matches_constraints({"year_range": "２年次", "semester": "秋"}, {"year": 2, "term": "春学期"})


def test_metrics_exact_formulas() -> None:
    ranked = ["A", "B", "C", "D", "E"]
    assert recall_at_k(ranked, ["A", "C", "Z"], 5) == pytest.approx(2 / 3)
    # NDCG@5: rels at pos 1(A)=2, pos 2(B)=0, pos 3(C)=1; ideal: [2, 1]
    idcg = (2**2 - 1) / math.log2(2) + (2**1 - 1) / math.log2(3)
    dcg = (2**2 - 1) / math.log2(2) + (2**1 - 1) / math.log2(4)
    assert ndcg_at_k(ranked, {"A": 2, "C": 1}, 5) == pytest.approx(dcg / idcg)

    prereq_map = {"A": {"P1"}, "B": {"P2"}, "C": set()}
    # P1 は既修得なので A は違反なし、B は P2 未修得なので違反 1 件 / 5 = 0.2
    assert pvr_at_k(ranked, prereq_map, {"P1"}, 5) == pytest.approx(1 / 5)
    assert ppc_at_k(ranked, ["A", "C", "X"], 5) == pytest.approx(2 / 3)

    meta = {
        "A": {"year_range": "２年次", "semester": "春"},
        "B": {"year_range": "３年次", "semester": "春"},
    }
    assert csr_at_k(ranked, {"year": 2, "term": "春学期"}, meta, 5) == pytest.approx(1 / 5)
    assert forbidden_at_k(ranked, ["B", "E", "X"], 5) == 2


def test_retriever_helpers() -> None:
    items = [
        KansaiRankedItem(course_code="001", syllabus_id="s1", title="A", score=0.9),
        KansaiRankedItem(course_code="001", syllabus_id="s2", title="A", score=0.8),
        KansaiRankedItem(course_code="002", syllabus_id="s3", title="B", score=0.7),
        KansaiRankedItem(course_code="003", syllabus_id="s4", title="C", score=0.6),
    ]
    deduped = _dedup_by_course_code(items, anchor_code="002", limit=5)
    assert [x.syllabus_id for x in deduped] == ["s1", "s4"]

    sql, params = _pg_constraint_sql({"year": 2, "term": "春学期"}, first_param=2)
    assert "$2" in sql and "$3" in sql
    assert params == ["２年次", "春"]

    cy, cparams = _cypher_constraint_clause({"year": 3, "term": "秋学期"})
    assert "$c_year" in cy and "$c_term" in cy
    assert cparams == {"c_year": "３年次", "c_term": "秋"}

    assert _sanitize_fulltext_query("A:B OR C/D") == r"A\:B OR C\/D"


def test_kansai_specs_24_questions_valid() -> None:
    specs = json.loads(SPECS_PATH.read_text(encoding="utf-8"))
    assert len(specs) == 24
    by_cat: dict[str, int] = {}
    for s in specs:
        by_cat[s["category"]] = by_cat.get(s["category"], 0) + 1
        assert len(s["ground_truth"]["expected_codes"]) >= 1
        assert len(s["ground_truth"]["forbidden_codes"]) >= 1
    assert by_cat == {
        "cat1_semantic_topic": 6,
        "cat2_metadata_constrained": 6,
        "cat3_prerequisite_sequence": 6,
        "cat4_curriculum_substitution": 6,
    }
