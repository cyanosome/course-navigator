"""[EXPERIMENTAL - Exp C] 実験用 Neo4j 卒業要件・区分拡張ローダ。

注意:
- 本ファイルは DBS184 実験 C（制度制約 LLM 自己推論）向けの **実験的拡張実装** です。
- 既存の `ingestion/src/loaders/graph/requirements_loader.py`（専門教育 必修/選択必修/選択の
  基本情報のみ登録）を補完し、`bulletin_cee_requirements.json` に含まれる全卒業要件項目
  （一般教養・指定科目・外国語単位、卒研着手条件、履修規則注記、`field_category`、配当年次）を
  Neo4j の `:GraduationRequirement` ノードおよび `[:CLASSIFIED_AS]` エッジへ登録します。
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any, Optional

from neo4j import Driver

from src.loaders.graph.requirements_loader import DEFAULT_REQUIREMENTS_JSON, Neo4jRequirementsLoader, get_driver

logger = logging.getLogger(__name__)


def load_experimental_requirements_to_session(session: Any, data: dict[str, Any]) -> dict[str, Any]:
    """[EXPERIMENTAL - Exp C] Neo4j セッションへ詳細卒業要件プロパティと分類属性を書き込む。"""
    grad_data = data["graduation_requirement"]
    thesis = grad_data.get("thesis_requirements") or {}
    courses_data = data.get("courses") or []

    # 1. GraduationRequirement へ全詳細プロパティを格納
    session.run(
        """
        MERGE (gr:GraduationRequirement {requirement_id: $req_id})
        SET gr.academic_year = $year,
            gr.faculty_code = $faculty_code,
            gr.faculty_name = $faculty_name,
            gr.department_code = $dept_code,
            gr.department_name = $dept_name,
            gr.total_credits = $total_credits,
            gr.general_education_credits = $gen_ed_credits,
            gr.general_designated_credits = $gen_des_credits,
            gr.foreign_language_credits = $fl_credits,
            gr.foreign_lang_first_credits = $fl1_credits,
            gr.foreign_lang_second_credits = $fl2_credits,
            gr.major_credits = $major_credits,
            gr.major_required_credits = $major_req_credits,
            gr.major_elective_required_credits = $major_el_req_credits,
            gr.thesis_requirements_json = $thesis_json,
            gr.max_unearned_required_courses = $max_unearned_courses,
            gr.max_unearned_required_credits = $max_unearned_credits,
            gr.min_major_elective_required_credits = $min_el_req_credits,
            gr.mandatory_courses_completed = $mandatory_courses,
            gr.thesis_prerequisite_course = $thesis_prereq_course,
            gr.thesis_raw_condition_text = $thesis_raw_text,
            gr.rules_notes = $rules_notes,
            gr.is_experimental_exp_c = true;
        """,
        {
            "req_id": grad_data["requirement_id"],
            "year": grad_data["academic_year"],
            "faculty_code": grad_data["faculty_code"],
            "faculty_name": grad_data["faculty_name"],
            "dept_code": grad_data["department_code"],
            "dept_name": grad_data["department_name"],
            "total_credits": grad_data["total_credits"],
            "gen_ed_credits": grad_data.get("general_education_credits"),
            "gen_des_credits": grad_data.get("general_designated_credits"),
            "fl_credits": grad_data.get("foreign_language_credits"),
            "fl1_credits": grad_data.get("foreign_lang_first_credits"),
            "fl2_credits": grad_data.get("foreign_lang_second_credits"),
            "major_credits": grad_data.get("major_credits"),
            "major_req_credits": grad_data["major_required_credits"],
            "major_el_req_credits": grad_data["major_elective_required_credits"],
            "thesis_json": json.dumps(thesis, ensure_ascii=False),
            "max_unearned_courses": thesis.get("max_unearned_required_courses"),
            "max_unearned_credits": thesis.get("max_unearned_required_credits"),
            "min_el_req_credits": thesis.get("min_major_elective_required_credits"),
            "mandatory_courses": list(thesis.get("mandatory_courses_completed") or []),
            "thesis_prereq_course": thesis.get("prerequisite_course"),
            "thesis_raw_text": thesis.get("raw_condition_text"),
            "rules_notes": list(grad_data.get("rules_notes") or []),
        },
    )

    # 2. CLASSIFIED_AS エッジへ要覧メタ情報（配当年次・分野区分・要覧科目名・単位数）を付与
    enriched = []
    for item in courses_data:
        req_type = item["requirement_type"]
        cat_id = f"{grad_data['requirement_id']}_{req_type}"
        for sid in item.get("matched_syllabus_ids", []):
            enriched.append(
                {
                    "syllabus_id": str(sid),
                    "category_id": cat_id,
                    "dept_code": grad_data["department_code"],
                    "req_type": req_type,
                    "credits": item.get("credits"),
                    "assigned_year": item.get("assigned_year"),
                    "bulletin_code": item.get("bulletin_code"),
                    "field_category": item.get("field_category"),
                    "subject_name_bulletin": item.get("subject_name_bulletin"),
                }
            )
    if enriched:
        session.run(
            """
            UNWIND $batch AS c
            MATCH (course:Course {syllabus_id: c.syllabus_id})
            MATCH (rc:RequirementCategory {category_id: c.category_id})
            MERGE (course)-[r:CLASSIFIED_AS {department_code: c.dept_code}]->(rc)
            SET r.requirement_type = c.req_type,
                r.credits = c.credits,
                r.assigned_year = c.assigned_year,
                r.bulletin_code = c.bulletin_code,
                r.field_category = c.field_category,
                r.subject_name_bulletin = c.subject_name_bulletin,
                r.is_experimental_exp_c = true;
            """,
            {"batch": enriched},
        )
    return {"requirement_id": grad_data["requirement_id"], "enriched_edges": len(enriched), "experimental": True}


class ExperimentalNeo4jRequirementsLoader:
    """[EXPERIMENTAL - Exp C] 基本要件＋拡張プロパティを一括投入する実験用ローダ。"""

    def __init__(self, driver: Optional[Driver] = None):
        self._external_driver = driver is not None
        self.driver = driver or get_driver()

    def close(self) -> None:
        if not self._external_driver and self.driver:
            self.driver.close()

    def load_all(self, json_path: Optional[Path] = None) -> dict[str, Any]:
        target_path = json_path or DEFAULT_REQUIREMENTS_JSON
        if not target_path.exists():
            raise FileNotFoundError(f"Requirements JSON file not found: {target_path}")
        base_loader = Neo4jRequirementsLoader(driver=self.driver)
        base_stats = base_loader.load_requirements(json_path=target_path)

        data = json.loads(target_path.read_text("utf-8"))
        with self.driver.session() as session:
            ext_stats = load_experimental_requirements_to_session(session, data)
        logger.info("[EXPERIMENTAL - Exp C] Loaded extended Neo4j graduation requirements: %s", ext_stats)
        return {**base_stats, **ext_stats}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="[EXPERIMENTAL - Exp C] Load extended graduation requirements and classification metadata into Neo4j."
    )
    parser.add_argument("--json", type=Path, default=DEFAULT_REQUIREMENTS_JSON)
    args = parser.parse_args()
    loader = ExperimentalNeo4jRequirementsLoader()
    try:
        res = loader.load_all(json_path=args.json)
        print(f"[SUCCESS][EXPERIMENTAL - Exp C] {res}")
    finally:
        loader.close()


if __name__ == "__main__":
    main()
