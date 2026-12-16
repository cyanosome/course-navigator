"""Loader boundary tests for course_edges Cypher ingestion."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

from src.loaders.graph.curriculum_loader import Neo4jCurriculumLoader
from src.loaders.graph.schema import INGEST_COURSE_EDGE_QUERIES


def test_curriculum_loader_ingests_all_course_edge_types(tmp_path: Path) -> None:
    courses_path = tmp_path / "courses_detail.json"
    tree_path = tmp_path / "curriculum_group_graph.json"

    courses_path.write_text(
        json.dumps(
            [
                {"syllabus_id": "400101", "academic_year": 2026, "subject_name": "Oral CommunicationⅠ"},
                {"syllabus_id": "400201", "academic_year": 2026, "subject_name": "Oral CommunicationⅡ"},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    tree_path.write_text(
        json.dumps(
            {
                "university": "駒澤大学",
                "faculty": "グローバル・メディア・スタディーズ学部",
                "department": "グローバル・メディア学科",
                "academic_year": 2026,
                "subjects": [
                    {
                        "subject_key": "komazawa:2026:oral_communication_1",
                        "name": "Oral CommunicationⅠ",
                        "normalized_name": "oral_communication_1",
                        "university_code": "komazawa",
                        "academic_year": 2026,
                        "syllabus_ids": ["400101"],
                    },
                    {
                        "subject_key": "komazawa:2026:oral_communication_2",
                        "name": "Oral CommunicationⅡ",
                        "normalized_name": "oral_communication_2",
                        "university_code": "komazawa",
                        "academic_year": 2026,
                        "syllabus_ids": ["400201"],
                    },
                ],
                "groups": [],
                "edges": [],
                "course_edges": [
                    {
                        "source_name": "Oral CommunicationⅡ",
                        "target_name": "Oral CommunicationⅠ",
                        "edge_type": "REQUIRES_PREREQUISITE",
                        "is_mandatory": True,
                        "same_instructor": False,
                        "evidence": "履修要項p.86明記",
                        "reason": "必修前提",
                        "source_origin": "handbook",
                    },
                    {
                        "source_name": "Oral CommunicationⅡ",
                        "target_name": "Oral CommunicationⅠ",
                        "edge_type": "RECOMMENDS_PREREQUISITE",
                        "is_mandatory": False,
                        "same_instructor": True,
                        "evidence": "シラバス記載",
                        "reason": "推奨前提",
                        "source_origin": "llm",
                    },
                    {
                        "source_name": "Oral CommunicationⅡ",
                        "target_name": "Oral CommunicationⅠ",
                        "edge_type": "COREQUISITE_OR_SERIES",
                        "is_mandatory": False,
                        "same_instructor": False,
                        "evidence": "手動テストエッジ",
                        "reason": "系列科目",
                        "source_origin": "manual",
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    mock_session = MagicMock()
    loader = Neo4jCurriculumLoader(driver=MagicMock())
    summary = loader.load_curriculum_groups(mock_session, tree_path=tree_path)

    assert summary["course_edges_loaded"] == 3
    executed_queries = [call.args[0] for call in mock_session.run.call_args_list]
    assert INGEST_COURSE_EDGE_QUERIES["REQUIRES_PREREQUISITE"] in executed_queries
    assert INGEST_COURSE_EDGE_QUERIES["RECOMMENDS_PREREQUISITE"] in executed_queries
    assert INGEST_COURSE_EDGE_QUERIES["COREQUISITE_OR_SERIES"] in executed_queries
