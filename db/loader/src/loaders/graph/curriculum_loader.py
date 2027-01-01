"""
Neo4j Curriculum & Course Graph Loader.

Ingests the Curriculum Tree DAG (CourseGroups, DiplomaPolicies, prerequisite relationships)
and detailed Course nodes with instructor/department/faculty relationships into Neo4j.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Optional

from neo4j import GraphDatabase, Driver, Session

from src.loaders.graph.schema import (
    CONSTRAINTS,
    INGEST_COURSE_GROUPS_QUERY,
    INGEST_GROUP_PREREQUISITES_QUERY,
    INGEST_COURSE_MEMBERSHIPS_QUERY,
    INGEST_COURSES_QUERY,
    INGEST_COURSE_PROFESSORS_QUERY,
    INGEST_COURSE_DEPARTMENTS_QUERY,
    INGEST_COURSE_FACULTIES_QUERY,
    INGEST_SUBJECTS_QUERY,
    INGEST_COURSE_SUBJECT_LINKS_QUERY,
    INGEST_COURSE_EDGE_QUERIES,
    INGEST_SEMINARS_QUERY,
    INGEST_COURSE_SEMINAR_LINKS_QUERY,
)
from src.schema.canonical_graph import (
    CanonicalCurriculumGraph,
    build_course_key,
    build_seminar_key,
    build_subject_key,
    generate_uuidv7,
    infer_university_code,
)

logger = logging.getLogger(__name__)

# Base directory paths (points to ingestion/)
BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_TREE_FILE = (
    BASE_DIR
    / "data"
    / "parsed"
    / "university"
    / "kansai"
    / "2026"
    / "curriculum_group_graph.json"
)
DEFAULT_COURSES_FILE = (
    BASE_DIR
    / "data"
    / "parsed"
    / "university"
    / "kansai"
    / "2026"
    / "courses_detail.json"
)


@dataclass
class GraphLoadReport:
    """Detailed summary of the Neo4j graph loading process."""
    courses_total: int = 0
    courses_loaded: int = 0
    groups_loaded: int = 0
    dp_loaded: int = 0
    prerequisites_loaded: int = 0
    dp_contributions_loaded: int = 0
    memberships_loaded: int = 0
    subjects_loaded: int = 0
    seminars_loaded: int = 0
    course_edges_loaded: int = 0
    elapsed_seconds: float = 0.0
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "courses_total": self.courses_total,
            "courses_loaded": self.courses_loaded,
            "groups_loaded": self.groups_loaded,
            "dp_loaded": self.dp_loaded,
            "prerequisites_loaded": self.prerequisites_loaded,
            "dp_contributions_loaded": self.dp_contributions_loaded,
            "memberships_loaded": self.memberships_loaded,
            "subjects_loaded": self.subjects_loaded,
            "seminars_loaded": self.seminars_loaded,
            "course_edges_loaded": self.course_edges_loaded,
            "elapsed_seconds": round(self.elapsed_seconds, 2),
            "errors": self.errors,
        }


class Neo4jCurriculumLoader:
    """Loader for Curriculum Tree DAG and Course Nodes in Neo4j."""

    def __init__(
        self,
        driver: Optional[Driver] = None,
        uri: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
    ) -> None:
        if driver is not None:
            self._driver = driver
            self._owns_driver = False
        else:
            from src.loaders.graph.db import get_neo4j_config, get_neo4j_driver

            cfg = get_neo4j_config(uri=uri, user=user, password=password)
            self._uri = cfg["uri"]
            self._user = cfg["user"]
            self._password = cfg["password"]
            self._driver = get_neo4j_driver(
                uri=self._uri, user=self._user, password=self._password
            )
            self._owns_driver = True

    def close(self) -> None:
        """Close driver connection if created internally."""
        if self._owns_driver and self._driver is not None:
            self._driver.close()

    def __enter__(self) -> Neo4jCurriculumLoader:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def ensure_constraints(self, session: Session) -> None:
        """Ensure all required uniqueness constraints and indexes exist in Neo4j."""
        logger.info("Applying Neo4j schema constraints and indexes...")
        for query in CONSTRAINTS:
            logger.debug("Executing constraint: %s", query)
            session.run(query).consume()
        logger.info("Schema constraints successfully verified/applied.")

    def clear_curriculum_graph(
        self,
        session: Session,
        faculty: Optional[str] = None,
        department: Optional[str] = None,
        university_code: Optional[str] = None,
    ) -> Dict[str, int]:
        """Delete CourseGroup nodes for a specific university/faculty/department."""
        logger.warning(
            "Clearing CourseGroup data for university_code='%s', faculty='%s', department='%s'...",
            university_code,
            faculty,
            department,
        )
        delete_groups_query = """
        MATCH (cg:CourseGroup)
        WHERE ($university_code IS NULL OR cg.university_code = $university_code)
          AND ($faculty IS NULL OR cg.faculty = $faculty)
          AND ($department IS NULL OR cg.department = $department)
        DETACH DELETE cg
        """
        res_groups = session.run(
            delete_groups_query,
            university_code=university_code,
            faculty=faculty,
            department=department,
        ).consume()
        return {"groups_deleted": res_groups.counters.nodes_deleted}

    def clear_kansai_graph(
        self,
        session: Session,
        faculty: str = "環境都市工学部",
        department: str = "エネルギー環境・化学工学科",
    ) -> Dict[str, int]:
        """Backward-compatible wrapper for clear_curriculum_graph."""
        return self.clear_curriculum_graph(session, faculty=faculty, department=department)

    def load_courses(
        self,
        session: Session,
        courses_path: Path,
        batch_size: int = 500,
        university_code: Optional[str] = None,
    ) -> Dict[str, int]:
        """Load detailed course records from JSON into Neo4j in batches."""
        if not courses_path.exists():
            raise FileNotFoundError(f"Courses JSON file not found: {courses_path}")

        logger.info("Reading courses JSON from %s", courses_path)
        with open(courses_path, "r", encoding="utf-8") as f:
            raw_courses: List[Dict[str, Any]] = json.load(f)

        inferred_univ = university_code or infer_university_code(
            (raw_courses[0].get("university_code") if raw_courses else None)
            or (
                courses_path.parts[courses_path.parts.index("university") + 1]
                if "university" in courses_path.parts
                and courses_path.parts.index("university") + 1 < len(courses_path.parts)
                else ("komazawa" if "komazawa" in str(courses_path).lower() else None)
            )
        )
        courses_data: List[Dict[str, Any]] = []
        for row in raw_courses:
            item = dict(row)
            ucode = item.get("university_code") or inferred_univ
            ay = int(item.get("academic_year") or 2026)
            sid = str(item.get("syllabus_id", "")).strip()
            item["university_code"] = ucode
            item["academic_year"] = ay
            item["course_key"] = item.get("course_key") or build_course_key(ucode, ay, sid)
            item["course_uuid"] = item.get("course_uuid") or str(generate_uuidv7())
            item.setdefault("delivery_mode", None)
            item.setdefault("registration_method", None)
            courses_data.append(item)

        total_courses = len(courses_data)
        logger.info(
            "Ingesting %d courses in batches of %d...", total_courses, batch_size
        )

        loaded_courses = 0
        for i in range(0, total_courses, batch_size):
            batch = courses_data[i : i + batch_size]
            # 1. Upsert course core nodes
            session.run(INGEST_COURSES_QUERY, batch=batch).consume()
            # 2. Link instructors
            session.run(INGEST_COURSE_PROFESSORS_QUERY, batch=batch).consume()
            # 3. Link departments
            session.run(INGEST_COURSE_DEPARTMENTS_QUERY, batch=batch).consume()
            # 4. Link faculties
            session.run(INGEST_COURSE_FACULTIES_QUERY, batch=batch).consume()

            loaded_courses += len(batch)
            logger.info("Loaded courses batch: %d / %d", loaded_courses, total_courses)

        return {"courses_total": total_courses, "courses_loaded": loaded_courses}

    def load_curriculum_groups(
        self,
        session: Session,
        tree_path: Path,
        faculty: Optional[str] = None,
        department: Optional[str] = None,
        university_code: Optional[str] = None,
    ) -> Dict[str, int]:
        """Load curriculum DAG (groups, edges, memberships, course_edges) from JSON into Neo4j."""
        if not tree_path.exists():
            raise FileNotFoundError(f"Curriculum tree JSON not found: {tree_path}")

        logger.info("Reading curriculum group graph JSON from %s", tree_path)
        with open(tree_path, "r", encoding="utf-8") as f:
            tree_data: Dict[str, Any] = json.load(f)

        CanonicalCurriculumGraph.model_validate(tree_data)

        univ_name = tree_data.get("university", "関西大学")
        univ_code = university_code or tree_data.get("university_code") or infer_university_code(univ_name)
        univ_faculty = faculty or tree_data.get("faculty", "")
        univ_dept = department or tree_data.get("department", "")
        academic_year = int(tree_data.get("academic_year") or 2026)

        raw_groups = tree_data.get("groups", [])
        raw_edges = tree_data.get("edges", [])

        course_groups: List[Dict[str, Any]] = []
        memberships: List[Dict[str, Any]] = []

        for g in raw_groups:
            gid = g.get("group_id", "")
            # DiplomaPolicy nodes are deprecated and safely skipped for backward compatibility
            if gid.startswith("DP"):
                continue
            course_groups.append(
                {
                    "group_id": gid,
                    "label": g.get("label", ""),
                    "academic_year": g.get("academic_year", 0),
                    "semester": g.get("semester"),
                }
            )
            for member in g.get("member_courses", []):
                sid = member.get("syllabus_id")
                if sid:
                    sid_str = str(sid).strip()
                    memberships.append(
                        {
                            "group_id": gid,
                            "syllabus_id": sid_str,
                            "university_code": univ_code,
                            "academic_year": academic_year,
                            "course_key": member.get("course_key") or build_course_key(univ_code, academic_year, sid_str),
                            "course_uuid": str(generate_uuidv7()),
                            "course_code": member.get("course_code"),
                            "subject_name": member.get("normalized_name") or member.get("raw_name"),
                        }
                    )

        prereq_edges: List[Dict[str, Any]] = []
        for e in raw_edges:
            target_id = e.get("target_group_id", "")
            edge_type = e.get("edge_type", "")
            if target_id.startswith("DP") or edge_type == "dp_contribution":
                continue
            prereq_edges.append(
                {
                    "source_group_id": e.get("source_group_id"),
                    "target_group_id": target_id,
                    "edge_type": edge_type or "prerequisite",
                    "is_major_connection": bool(e.get("is_major_connection", True)),
                }
            )

        logger.info(
            "Ingesting %d CourseGroups, %d Prerequisite edges, and %d Memberships (university_code=%s)...",
            len(course_groups),
            len(prereq_edges),
            len(memberships),
            univ_code,
        )

        # 1. Upsert CourseGroups
        session.run(
            INGEST_COURSE_GROUPS_QUERY,
            groups=course_groups,
            university_code=univ_code,
            university=univ_name,
            faculty=univ_faculty,
            department=univ_dept,
        ).consume()

        # 2. Create PREREQUISITE_FOR edges between groups
        session.run(
            INGEST_GROUP_PREREQUISITES_QUERY,
            edges=prereq_edges,
        ).consume()

        # 3. Create BELONGS_TO_GROUP edges between courses and groups
        session.run(
            INGEST_COURSE_MEMBERSHIPS_QUERY,
            memberships=memberships,
        ).consume()

        # 3.5. Upsert logical :Subject nodes and (:Course)-[:INSTANCE_OF]->(:Subject) links
        raw_subjects = tree_data.get("subjects", [])
        subjects_batch: List[Dict[str, Any]] = []
        subject_links: List[Dict[str, Any]] = []
        if raw_subjects:
            for s in raw_subjects:
                skey = s.get("subject_key") or build_subject_key(univ_code, academic_year, s.get("normalized_name") or s["name"])
                subjects_batch.append(
                    {
                        "subject_key": skey,
                        "name": s["name"],
                        "normalized_name": s.get("normalized_name") or s["name"],
                        "university_code": s.get("university_code") or univ_code,
                        "academic_year": int(s.get("academic_year") or academic_year),
                        "credits": s.get("credits"),
                        "req_type": s.get("req_type"),
                    }
                )
                for sid in s.get("syllabus_ids", []):
                    subject_links.append(
                        {
                            "course_key": build_course_key(univ_code, academic_year, str(sid).strip()),
                            "subject_key": skey,
                        }
                    )
        else:
            seen_subj: Dict[str, Dict[str, Any]] = {}
            for m in memberships:
                sname = str(m.get("subject_name") or "").strip()
                if not sname:
                    continue
                skey = build_subject_key(univ_code, academic_year, sname)
                if skey not in seen_subj:
                    seen_subj[skey] = {
                        "subject_key": skey,
                        "name": sname,
                        "normalized_name": sname,
                        "university_code": univ_code,
                        "academic_year": academic_year,
                        "credits": None,
                        "req_type": None,
                    }
                subject_links.append({"course_key": m["course_key"], "subject_key": skey})
            subjects_batch = list(seen_subj.values())

        if subjects_batch:
            session.run(INGEST_SUBJECTS_QUERY, subjects=subjects_batch).consume()
        if subject_links:
            session.run(INGEST_COURSE_SUBJECT_LINKS_QUERY, links=subject_links).consume()

        # 3.6. Upsert :Seminar nodes and (:Course)-[:PART_OF_SEMINAR]->(:Seminar) links
        raw_seminars = tree_data.get("seminars", [])
        seminars_batch: List[Dict[str, Any]] = []
        seminar_links: List[Dict[str, Any]] = []
        for sem in raw_seminars:
            inst_name = str(sem.get("instructor_name") or "").strip()
            sem_key = sem.get("seminar_key") or build_seminar_key(univ_code, academic_year, inst_name)
            seminars_batch.append(
                {
                    "seminar_key": sem_key,
                    "name": sem.get("name") or f"{inst_name}ゼミ",
                    "instructor_name": inst_name,
                    "university_code": sem.get("university_code") or univ_code,
                    "academic_year": int(sem.get("academic_year") or academic_year),
                    "stages": list(sem.get("stages") or []),
                }
            )
            for c_item in sem.get("courses", []):
                sid = str(c_item.get("syllabus_id") or "").strip()
                if not sid:
                    continue
                seminar_links.append(
                    {
                        "course_key": c_item.get("course_key") or build_course_key(univ_code, academic_year, sid),
                        "seminar_key": sem_key,
                        "stage": str(c_item.get("stage") or ""),
                    }
                )
        if seminars_batch:
            session.run(INGEST_SEMINARS_QUERY, seminars=seminars_batch).consume()
        if seminar_links:
            session.run(INGEST_COURSE_SEMINAR_LINKS_QUERY, links=seminar_links).consume()

        # 4. Create university-agnostic subject-to-subject edges if present
        raw_course_edges = tree_data.get("course_edges", [])
        course_edges_loaded = 0
        if raw_course_edges:
            edges_by_type: Dict[str, List[Dict[str, Any]]] = {}
            for ce in raw_course_edges:
                etype = ce.get("edge_type", "REQUIRES_PREREQUISITE")
                if etype in INGEST_COURSE_EDGE_QUERIES:
                    edges_by_type.setdefault(etype, []).append(ce)
            for etype, batch_edges in edges_by_type.items():
                session.run(
                    INGEST_COURSE_EDGE_QUERIES[etype],
                    edges=batch_edges,
                    university_code=univ_code,
                ).consume()
                course_edges_loaded += len(batch_edges)

        return {
            "groups_loaded": len(course_groups),
            "dp_loaded": 0,
            "prerequisites_loaded": len(prereq_edges),
            "dp_contributions_loaded": 0,
            "memberships_loaded": len(memberships),
            "subjects_loaded": len(subjects_batch),
            "seminars_loaded": len(seminars_batch),
            "course_edges_loaded": course_edges_loaded,
        }

    def load_all(
        self,
        tree_path: Path,
        courses_path: Path,
        batch_size: int = 500,
        clear_first: bool = False,
        faculty: Optional[str] = None,
        department: Optional[str] = None,
        university_code: Optional[str] = None,
    ) -> GraphLoadReport:
        """Run the full ingestion pipeline: constraints, courses, and curriculum groups."""
        start_time = time.time()
        report = GraphLoadReport()

        with self._driver.session() as session:
            # Step 1: Ensure constraints
            self.ensure_constraints(session)

            # Step 2: Clear if requested
            if clear_first:
                self.clear_curriculum_graph(
                    session,
                    faculty=faculty,
                    department=department,
                    university_code=university_code,
                )

            # Step 3: Load courses first so course nodes exist
            courses_summary = self.load_courses(
                session,
                courses_path=courses_path,
                batch_size=batch_size,
                university_code=university_code,
            )
            report.courses_total = courses_summary["courses_total"]
            report.courses_loaded = courses_summary["courses_loaded"]

            # Step 4: Load curriculum groups, edges, and memberships
            groups_summary = self.load_curriculum_groups(
                session,
                tree_path=tree_path,
                faculty=faculty,
                department=department,
                university_code=university_code,
            )
            report.groups_loaded = groups_summary["groups_loaded"]
            report.dp_loaded = groups_summary["dp_loaded"]
            report.prerequisites_loaded = groups_summary["prerequisites_loaded"]
            report.dp_contributions_loaded = groups_summary["dp_contributions_loaded"]
            report.memberships_loaded = groups_summary["memberships_loaded"]
            report.subjects_loaded = groups_summary.get("subjects_loaded", 0)
            report.seminars_loaded = groups_summary.get("seminars_loaded", 0)
            report.course_edges_loaded = groups_summary.get("course_edges_loaded", 0)

        report.elapsed_seconds = time.time() - start_time
        logger.info("Neo4j graph ingestion completed successfully: %s", report.to_dict())
        return report


def main() -> None:
    """CLI entry point for loading Kansai University curriculum & courses into Neo4j."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    parser = argparse.ArgumentParser(
        description="Load Kansai University curriculum tree DAG and courses into Neo4j."
    )
    parser.add_argument(
        "--tree",
        type=Path,
        default=DEFAULT_TREE_FILE,
        help=f"Path to curriculum_group_graph.json (default: {DEFAULT_TREE_FILE})",
    )
    parser.add_argument(
        "--courses",
        type=Path,
        default=DEFAULT_COURSES_FILE,
        help=f"Path to courses_detail.json (default: {DEFAULT_COURSES_FILE})",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=500,
        help="Batch size for course nodes ingestion (default: 500)",
    )
    parser.add_argument(
        "--clear-first",
        action="store_true",
        help="Clear existing department curriculum graph before loading",
    )
    parser.add_argument(
        "--faculty",
        type=str,
        default="環境都市工学部",
        help="Target faculty name (default: 環境都市工学部)",
    )
    parser.add_argument(
        "--department",
        type=str,
        default="エネルギー環境・化学工学科",
        help="Target department name (default: エネルギー環境・化学工学科)",
    )

    args = parser.parse_args()

    with Neo4jCurriculumLoader() as loader:
        report = loader.load_all(
            tree_path=args.tree,
            courses_path=args.courses,
            batch_size=args.batch_size,
            clear_first=args.clear_first,
            faculty=args.faculty,
            department=args.department,
        )
        print("\n=== Neo4j Curriculum & Course Ingestion Summary ===")
        print(f"Courses Loaded:          {report.courses_loaded} / {report.courses_total}")
        print(f"Course Groups Loaded:    {report.groups_loaded}")
        print(f"Diploma Policies Loaded: {report.dp_loaded}")
        print(f"Prerequisite Edges:      {report.prerequisites_loaded}")
        print(f"DP Contribution Edges:   {report.dp_contributions_loaded}")
        print(f"Course Memberships:      {report.memberships_loaded}")
        print(f"Elapsed Time:            {report.elapsed_seconds:.2f}s")


if __name__ == "__main__":
    main()
