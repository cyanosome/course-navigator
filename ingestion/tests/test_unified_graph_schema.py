"""Tests for the unified university-agnostic Graph & Postgres Schema and UUIDv7 foundation."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.loaders.graph.curriculum_loader import Neo4jCurriculumLoader
from src.loaders.graph.schema import (
    CONSTRAINTS,
    INGEST_COURSE_EDGE_QUERIES,
    INGEST_COURSE_SUBJECT_LINKS_QUERY,
    INGEST_SUBJECTS_QUERY,
)
from src.loaders.postgres.loader import UPSERT_COURSE_SQL, PostgresCourseLoader
from src.schema.canonical_graph import (
    CanonicalCourseRecord,
    CanonicalCurriculumGraph,
    build_course_key,
    generate_uuidv7,
    infer_university_code,
)

PARSED_BASE = Path(__file__).resolve().parent.parent / "data" / "parsed" / "university"
KANSAI_DIR = PARSED_BASE / "kansai" / "2026"
KOMAZAWA_DIR = PARSED_BASE / "komazawa" / "2026"


def test_uuidv7_and_composite_course_key() -> None:
    u1 = generate_uuidv7()
    u2 = generate_uuidv7()
    assert isinstance(u1, uuid.UUID)
    assert u1.version == 7
    assert u2.version == 7
    assert u1 != u2

    k_kansai = build_course_key("kansai", 2026, "406701")
    k_komazawa = build_course_key("komazawa", 2026, "406701")
    assert k_kansai == "kansai:2026:406701"
    assert k_komazawa == "komazawa:2026:406701"
    assert k_kansai != k_komazawa
    assert infer_university_code("関西大学") == "kansai"
    assert infer_university_code("駒澤大学") == "komazawa"


def test_postgres_loader_uuidv7_and_idempotency_sql() -> None:
    assert "COALESCE(courses.course_uuid, EXCLUDED.course_uuid)" in UPSERT_COURSE_SQL
    row = PostgresCourseLoader.entry_to_row(
        {
            "syllabus_id": "406701",
            "academic_year": 2026,
            "course_code": "3111188525",
            "subject_name": "メディアリテラシー",
        },
        university_code="komazawa",
    )
    assert len(row) == 44
    assert row[0] == "406701"
    assert uuid.UUID(row[1]).version == 7
    assert row[2] == "komazawa"


def test_dual_university_loader_abstraction_and_evidence_reason_separation(tmp_path: Path) -> None:
    kansai_courses = tmp_path / "kansai_courses.json"
    kansai_tree = tmp_path / "kansai_tree.json"
    komazawa_courses = tmp_path / "komazawa_courses.json"
    komazawa_tree = tmp_path / "komazawa_tree.json"

    # Intentionally use the same syllabus_id "406701" across both universities
    kansai_courses.write_text(
        json.dumps(
            [
                {
                    "syllabus_id": "406701",
                    "academic_year": 2026,
                    "course_code": "K001",
                    "subject_name": "化学工学基礎",
                    "credits": 2.0,
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    kansai_tree.write_text(
        json.dumps(
            {
                "university": "関西大学",
                "faculty": "環境都市工学部",
                "department": "エネルギー環境・化学工学科",
                "academic_year": 2026,
                "groups": [
                    {"group_id": "DP1", "label": "DP1", "academic_year": 0, "member_courses": []},
                    {
                        "group_id": "G_K1",
                        "label": "基礎",
                        "academic_year": 1,
                        "member_courses": [{"syllabus_id": "406701", "normalized_name": "化学工学基礎"}],
                    },
                ],
                "edges": [
                    {"source_group_id": "G_K1", "target_group_id": "DP1", "edge_type": "dp_contribution"}
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    komazawa_courses.write_text(
        json.dumps(
            [
                {
                    "syllabus_id": "406701",
                    "academic_year": 2026,
                    "course_code": "3111188525",
                    "subject_name": "メディアリテラシー",
                    "credits": 2.0,
                    "delivery_mode": "online_hybrid",
                    "description": "メディアリテラシーの授業概要テキスト",
                    "objectives": "批判的思考力を養う",
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    komazawa_tree.write_text(
        json.dumps(
            {
                "university_code": "komazawa",
                "university": "駒澤大学",
                "faculty": "グローバル・メディア・スタディーズ学部",
                "department": "グローバル・メディア学科",
                "academic_year": 2026,
                "groups": [
                    {
                        "group_id": "G_M1",
                        "label": "専門基礎",
                        "academic_year": 1,
                        "member_courses": [{"syllabus_id": "406701", "normalized_name": "メディアリテラシー"}],
                    }
                ],
                "edges": [],
                "course_edges": [
                    {
                        "source_name": "Webデザイン応用",
                        "target_name": "Webデザイン基礎",
                        "edge_type": "RECOMMENDS_PREREQUISITE",
                        "is_mandatory": False,
                        "same_instructor": True,
                        "evidence": "「Webデザイン基礎」を単位修得済みが望ましい。",
                        "reason": "事前履修を推奨しているため",
                        "source_origin": "layer2_syllabus_citation",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    assert not any("DiplomaPolicy" in c for c in CONSTRAINTS)
    assert any("course_uuid IS UNIQUE" in c for c in CONSTRAINTS)
    assert any("subject_key IS UNIQUE" in c for c in CONSTRAINTS)
    assert "MATCH (src:Subject)" in INGEST_COURSE_EDGE_QUERIES["RECOMMENDS_PREREQUISITE"]

    mock_driver = MagicMock()
    mock_session = MagicMock()
    mock_driver.session.return_value.__enter__.return_value = mock_session

    loader = Neo4jCurriculumLoader(driver=mock_driver)
    rep_k = loader.load_all(tree_path=kansai_tree, courses_path=kansai_courses)
    rep_m = loader.load_all(tree_path=komazawa_tree, courses_path=komazawa_courses)

    assert rep_k.dp_loaded == 0
    assert rep_k.dp_contributions_loaded == 0
    assert rep_m.subjects_loaded >= 1
    assert rep_m.course_edges_loaded == 1

    # Verify DiplomaPolicy query never ran and :Subject linking ran
    executed_sqls = [call.args[0] for call in mock_session.run.call_args_list]
    assert not any("DiplomaPolicy" in q for q in executed_sqls)
    assert INGEST_SUBJECTS_QUERY in executed_sqls
    assert INGEST_COURSE_SUBJECT_LINKS_QUERY in executed_sqls
    assert INGEST_COURSE_EDGE_QUERIES["RECOMMENDS_PREREQUISITE"] in executed_sqls

    # Inspect course batches passed to INGEST_COURSES_QUERY
    course_batches = [
        call.kwargs["batch"]
        for call in mock_session.run.call_args_list
        if "batch" in call.kwargs and "MERGE (c:Course" in call.args[0]
    ]
    assert course_batches[0][0]["course_key"] == "kansai:2026:406701"
    assert course_batches[1][0]["course_key"] == "komazawa:2026:406701"
    assert course_batches[1][0]["delivery_mode"] == "online_hybrid"
    assert course_batches[1][0]["description"] == "メディアリテラシーの授業概要テキスト"


@pytest.mark.skipif(
    not ((KANSAI_DIR / "curriculum_group_graph.json").exists() and (KOMAZAWA_DIR / "curriculum_group_graph.json").exists()),
    reason="Real Kansai/Komazawa parsed JSONs not present",
)
def test_real_kansai_and_komazawa_pass_canonical_contract() -> None:
    k_graph = json.loads((KANSAI_DIR / "curriculum_group_graph.json").read_text(encoding="utf-8"))
    m_graph = json.loads((KOMAZAWA_DIR / "curriculum_group_graph.json").read_text(encoding="utf-8"))

    k_model = CanonicalCurriculumGraph.model_validate(k_graph)
    m_model = CanonicalCurriculumGraph.model_validate(m_graph)
    assert k_model.university == "関西大学"
    assert m_model.university == "駒澤大学"
    assert not any(g.group_id.startswith("DP") for g in m_model.groups)

    for folder in (KANSAI_DIR, KOMAZAWA_DIR):
        courses = json.loads((folder / "courses_detail.json").read_text(encoding="utf-8"))
        for sample in courses[:20]:
            CanonicalCourseRecord.model_validate(sample)


def test_komazawa_seminars_in_canonical_graph() -> None:
    if not (KOMAZAWA_DIR / "curriculum_group_graph.json").exists():
        pytest.skip("Komazawa curriculum_group_graph.json not present")
    m_graph = json.loads((KOMAZAWA_DIR / "curriculum_group_graph.json").read_text(encoding="utf-8"))
    m_model = CanonicalCurriculumGraph.model_validate(m_graph)
    assert len(m_model.seminars) == 24
    total_links = sum(len(s.courses) for s in m_model.seminars)
    assert total_links == 134
    assert all(s.name.endswith("ゼミ") for s in m_model.seminars)
