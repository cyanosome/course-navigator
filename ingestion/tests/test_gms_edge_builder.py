"""Tests for 3-layer edge builder, Gemini/GUI classifier, and komazawa_loader replacement."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.loaders.graph.curriculum_loader import Neo4jCurriculumLoader
from src.loaders.graph.schema import INGEST_COURSE_EDGE_QUERIES
from src.transformers.komazawa.gms_edge_builder import (
    DEFAULT_DETAIL_JSON,
    DEFAULT_MASTER_JSON,
    build_edge_candidates,
)
from src.transformers.komazawa.gms_edge_llm_classifier import (
    classify_candidates,
    validate_judgments_payload,
)
from src.transformers.komazawa.gms_graph_builder import build_gms_graph_and_requirements


def test_edge_builder_3_layers_synthetic(tmp_path: Path) -> None:
    master_path = tmp_path / "master.json"
    detail_path = tmp_path / "detail.json"

    master_payload = {
        "nodes": [
            {
                "canonical_title": "Global English 1",
                "ineligible_old_courses": [],
                "offerings_2026": [{"rishu_code": "1001", "term": "前期"}],
            },
            {
                "canonical_title": "Global English 2",
                "ineligible_old_courses": [],
                "offerings_2026": [{"rishu_code": "1002", "term": "後期"}],
            },
            {
                "canonical_title": "Webデザイン基礎",
                "ineligible_old_courses": [],
                "offerings_2026": [{"rishu_code": "2001", "term": "前期"}],
            },
            {
                "canonical_title": "Webデザイン応用",
                "ineligible_old_courses": [],
                "offerings_2026": [{"rishu_code": "2002", "term": "後期"}],
            },
        ]
    }
    detail_payload = [
        {
            "syllabus_id": "1001",
            "subject_name": "Global English 1",
            "instructors": [{"name": "Teacher A"}],
            "description": "This spring course builds academic reading skills for media studies.",
            "objectives": "Students learn critical reading.",
            "notes": "",
        },
        {
            "syllabus_id": "1002",
            "subject_name": "Global English 2",
            "instructors": [{"name": "Teacher A"}],
            "description": "This fall course continues academic reading skills for media studies.",
            "objectives": "Students extend critical reading.",
            "notes": "",
        },
        {
            "syllabus_id": "2001",
            "subject_name": "Webデザイン基礎",
            "instructors": [{"name": "Teacher B"}],
            "description": "HTML and CSS basics.",
            "objectives": "",
            "notes": "",
        },
        {
            "syllabus_id": "2002",
            "subject_name": "Webデザイン応用",
            "instructors": [{"name": "Teacher B"}],
            "description": "Advanced web design.",
            "objectives": "",
            "notes": "受講に際してWebデザイン基礎を履修していることが望ましい。実習中心です。",
        },
    ]
    master_path.write_text(json.dumps(master_payload, ensure_ascii=False), encoding="utf-8")
    detail_path.write_text(json.dumps(detail_payload, ensure_ascii=False), encoding="utf-8")

    res = build_edge_candidates(master_path, detail_path)

    # Layer 1 must NOT contain mechanical title-number chaining like Global English 1->2
    l1_pairs = {(e["source_title"], e["target_title"]) for e in res["layer1_strict_edges"]}
    assert ("Global English 2", "Global English 1") not in l1_pairs
    assert ("Oral CommunicationⅡ", "Oral CommunicationⅠ") in l1_pairs

    # Layer 2 must capture Webデザイン応用 -> Webデザイン基礎 with surrounding context
    l2_pairs = {(c["source_title"], c["target_title"]): c for c in res["layer2_citation_candidates"]}
    assert ("Webデザイン応用", "Webデザイン基礎") in l2_pairs
    assert l2_pairs[("Webデザイン応用", "Webデザイン基礎")]["same_instructor"] is True

    # Layer 3 must capture same-instructor spring/fall pair Global English 1 -> Global English 2
    l3_pairs = {(c["spring_title"], c["fall_title"]): c for c in res["layer3_semester_overlap_candidates"]}
    assert ("Global English 1", "Global English 2") in l3_pairs
    assert l3_pairs[("Global English 1", "Global English 2")]["text_trigram_jaccard"] > 0.2


def test_llm_classifier_mock_and_gui_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    sample_candidates = {
        "layer2_citation_candidates": [
            {
                "candidate_id": "L2:Webデザイン応用->Webデザイン基礎",
                "layer": "layer2_syllabus_citation",
                "source_title": "Webデザイン応用",
                "target_title": "Webデザイン基礎",
                "same_instructor": True,
                "snippets": [
                    {
                        "rishu_code": "2002",
                        "source_field": "notes",
                        "matched_sentence": "Webデザイン基礎を履修していることが望ましい。",
                        "context_text": "Webデザイン基礎を履修していることが望ましい。",
                    }
                ],
            }
        ],
        "layer3_semester_overlap_candidates": [],
    }

    dry = classify_candidates(sample_candidates, dry_run=True)
    assert dry.model == "dry-run"
    assert len(dry.judgments) == 1

    monkeypatch.setattr(
        "src.transformers.komazawa.gms_edge_llm_classifier.call_gemini_classify",
        lambda prompt, **kw: {
            "edge_type": "RECOMMENDS_PREREQUISITE",
            "confidence": 0.95,
            "reason": "事前履修が望ましいと明記されているため",
        },
    )
    batch = classify_candidates(sample_candidates, api_key="dummy-key", model="gemini-2.5-flash")
    assert batch.judgments[0].edge_type == "RECOMMENDS_PREREQUISITE"

    validated = validate_judgments_payload(batch.model_dump())
    assert validated.judgments[0].confidence == 0.95


def test_generic_graph_loader_replaces_komazawa_loader(tmp_path: Path) -> None:
    """Verify Neo4jCurriculumLoader generically ingests `course_edges` without komazawa_loader.py."""
    raw_dir = tmp_path / "raw"
    parsed_dir = tmp_path / "parsed"
    manual_dir = tmp_path / "manual"
    raw_dir.mkdir()
    parsed_dir.mkdir()
    manual_dir.mkdir()

    # Minimal master + detail + LLM judgment + manual edge
    master = {
        "nodes": [
            {
                "canonical_title": "Oral CommunicationⅠ",
                "req_type": "required",
                "credits": 2.0,
                "term_type": "半期",
                "eligible_years": [1],
                "curriculum_recommended_year": 1,
                "curriculum_code": "2311000001",
                "dp_targets": ["1"],
                "is_twice_weekly": True,
                "offerings_2026": [{"rishu_code": "400101"}],
            },
            {
                "canonical_title": "Oral CommunicationⅡ",
                "req_type": "required",
                "credits": 2.0,
                "term_type": "半期",
                "eligible_years": [1],
                "curriculum_recommended_year": 1,
                "curriculum_code": "2311000002",
                "dp_targets": ["1"],
                "is_twice_weekly": True,
                "offerings_2026": [{"rishu_code": "400201"}],
            },
        ]
    }
    detail = [
        {"syllabus_id": "400101", "subject_name": "Oral Communication I", "year_range": "１年次"},
        {"syllabus_id": "400201", "subject_name": "Oral Communication II", "year_range": "１年次"},
    ]
    judgments = {
        "model": "gemini-2.5-flash",
        "judgments": [
            {
                "candidate_id": "L2:test",
                "layer": "layer2_syllabus_citation",
                "source_title": "Oral CommunicationⅡ",
                "target_title": "Oral CommunicationⅠ",
                "edge_type": "RECOMMENDS_PREREQUISITE",
                "confidence": 0.9,
                "reason": "LLM推奨判定",
                "same_instructor": True,
            }
        ],
    }
    manual = {
        "edges": [
            {
                "source_title": "Oral CommunicationⅡ",
                "target_title": "Oral CommunicationⅠ",
                "edge_type": "COREQUISITE_OR_SERIES",
                "evidence": "手動テストエッジ",
            }
        ]
    }
    (parsed_dir / "gms_specialized_courses_master.json").write_text(json.dumps(master, ensure_ascii=False), encoding="utf-8")
    (parsed_dir / "courses_detail.json").write_text(json.dumps(detail, ensure_ascii=False), encoding="utf-8")
    (parsed_dir / "gms_edge_llm_judgments.json").write_text(json.dumps(judgments, ensure_ascii=False), encoding="utf-8")
    (manual_dir / "gms_manual_edges.json").write_text(json.dumps(manual, ensure_ascii=False), encoding="utf-8")

    res = build_gms_graph_and_requirements(raw_dir=raw_dir, parsed_dir=parsed_dir, manual_dir=manual_dir)
    assert res["course_edges"] >= 11

    req_data = json.loads((parsed_dir / "bulletin_gms_requirements.json").read_text(encoding="utf-8"))
    assert req_data["graduation_requirement"]["total_credits"] == 132.0

    tree_path = parsed_dir / "curriculum_group_graph.json"
    mock_session = MagicMock()
    loader = Neo4jCurriculumLoader(driver=MagicMock())
    summary = loader.load_curriculum_groups(mock_session, tree_path=tree_path)

    assert summary["course_edges_loaded"] == res["course_edges"]
    executed_queries = [call.args[0] for call in mock_session.run.call_args_list]
    assert INGEST_COURSE_EDGE_QUERIES["REQUIRES_PREREQUISITE"] in executed_queries
    assert INGEST_COURSE_EDGE_QUERIES["RECOMMENDS_PREREQUISITE"] in executed_queries
    assert INGEST_COURSE_EDGE_QUERIES["COREQUISITE_OR_SERIES"] in executed_queries


@pytest.mark.skipif(
    not (DEFAULT_MASTER_JSON.exists() and DEFAULT_DETAIL_JSON.exists()),
    reason="Komazawa master/detail JSONs not present",
)
def test_real_komazawa_edge_candidates_and_dry_run() -> None:
    res = build_edge_candidates(DEFAULT_MASTER_JSON, DEFAULT_DETAIL_JSON)
    assert res["summary"]["layer1_strict_edges"] == 11
    assert res["summary"]["layer2_citation_pairs"] > 0
    assert res["summary"]["layer3_semester_overlap_pairs"] > 0

    seminar_names = {"新入生セミナー", "基礎セミナーa", "基礎セミナーb", "入門演習ａ", "入門演習ｂ", "応用演習ａ", "応用演習ｂ", "卒業研究"}
    for c in res["layer3_semester_overlap_candidates"]:
        assert not (c["spring_title"] in seminar_names and c["fall_title"] in seminar_names)

    dry = classify_candidates(res, limit=3, dry_run=True)
    assert len(dry.judgments) == 3
