"""関西大学 1,029 科目を隔離評価 DB (cn-eval-pgvector / cn-eval-neo4j) へ投入し、Phase 1 パリティ監査を行う。"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Any

import asyncpg
from neo4j import AsyncGraphDatabase

from experiments.shared.corpus import (
    DIRECT_PREREQ_RULES,
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    EVAL_EMBEDDING_TABLE,
    EVAL_QUERY_EMBEDDING_TABLE,
    FULLTEXT_INDEX,
    VECTOR_INDEX,
    canonical_sha256,
    compute_similarity_pairs,
    default_data_dir,
    l2_normalize,
    load_kansai_bundle,
    vector_literal,
)

RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"

CREATE_SCHEMA_SQL = f"""
CREATE EXTENSION IF NOT EXISTS vector;

DROP TABLE IF EXISTS {EVAL_EMBEDDING_TABLE} CASCADE;
DROP TABLE IF EXISTS {EVAL_QUERY_EMBEDDING_TABLE} CASCADE;
DROP TABLE IF EXISTS courses CASCADE;

CREATE TABLE courses (
    syllabus_id VARCHAR(20) PRIMARY KEY,
    academic_year INTEGER NOT NULL,
    course_code VARCHAR(20) NOT NULL,
    timetable_code VARCHAR(20),
    subject_name VARCHAR(255) NOT NULL,
    subtitle TEXT,
    credits NUMERIC(3, 1),
    credits_raw VARCHAR(20),
    year_range VARCHAR(50),
    class_name VARCHAR(50),
    semester VARCHAR(50),
    term_schedule VARCHAR(50),
    faculties TEXT[] DEFAULT '{{}}',
    department_codes TEXT[] DEFAULT '{{}}',
    subject_type_code VARCHAR(20),
    category_code VARCHAR(20),
    language VARCHAR(50),
    teaching_type VARCHAR(100),
    teaching_methods TEXT[] DEFAULT '{{}}',
    instructors JSONB DEFAULT '[]'::jsonb,
    instructors_tantou_raw TEXT[] DEFAULT '{{}}',
    instructors_tannin_raw TEXT[] DEFAULT '{{}}',
    instructor_codes TEXT[] DEFAULT '{{}}',
    contact_method TEXT,
    description TEXT,
    objectives TEXT,
    schedule_raw TEXT,
    schedule_sessions JSONB DEFAULT '[]'::jsonb,
    work_outside_class TEXT,
    grading_policy TEXT,
    evaluation_criteria TEXT,
    feedback_method TEXT,
    textbooks TEXT[] DEFAULT '{{}}',
    textbook_notes TEXT,
    "references" TEXT[] DEFAULT '{{}}',
    reference_notes TEXT,
    notes TEXT,
    detail_url TEXT,
    relative_ref_path TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_courses_course_code ON courses (course_code);
CREATE INDEX idx_courses_subject_name ON courses (subject_name);
CREATE INDEX idx_courses_semester ON courses (semester);
CREATE INDEX idx_courses_year_range ON courses (year_range);

CREATE TABLE {EVAL_EMBEDDING_TABLE} (
    syllabus_id VARCHAR(20) PRIMARY KEY REFERENCES courses(syllabus_id) ON DELETE CASCADE,
    embedding vector({EMBEDDING_DIMENSIONS}) NOT NULL
);

CREATE INDEX idx_eval_kansai_embeddings_hnsw
    ON {EVAL_EMBEDDING_TABLE}
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE TABLE {EVAL_QUERY_EMBEDDING_TABLE} (
    question_id TEXT PRIMARY KEY,
    text_sha256 TEXT NOT NULL,
    model TEXT NOT NULL,
    dims INTEGER NOT NULL,
    embedding vector({EMBEDDING_DIMENSIONS}) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- [EXPERIMENTAL - Exp C] Postgres 卒業要件テーブル（ingestion/src/loaders/postgres/schema_requirements.py 準拠）
DROP TABLE IF EXISTS course_requirements CASCADE;
DROP TABLE IF EXISTS graduation_requirements CASCADE;

CREATE TABLE graduation_requirements (
    requirement_id VARCHAR(50) PRIMARY KEY,
    academic_year INTEGER NOT NULL,
    faculty_code VARCHAR(20) NOT NULL,
    faculty_name VARCHAR(50) NOT NULL,
    department_code VARCHAR(20) NOT NULL,
    department_name VARCHAR(50) NOT NULL,
    total_credits NUMERIC(4,1) NOT NULL,
    general_education_credits NUMERIC(4,1) NOT NULL,
    general_designated_credits NUMERIC(4,1) NOT NULL,
    foreign_language_credits NUMERIC(4,1) NOT NULL,
    foreign_lang_first_credits NUMERIC(4,1) NOT NULL,
    foreign_lang_second_credits NUMERIC(4,1) NOT NULL,
    major_credits NUMERIC(4,1) NOT NULL,
    major_required_credits NUMERIC(4,1) NOT NULL,
    major_elective_required_credits NUMERIC(4,1) NOT NULL,
    thesis_requirements JSONB NOT NULL,
    rules_notes TEXT[] DEFAULT '{{}}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE course_requirements (
    syllabus_id VARCHAR(20) NOT NULL REFERENCES courses(syllabus_id) ON DELETE CASCADE,
    department_code VARCHAR(20) NOT NULL,
    department_name VARCHAR(50) NOT NULL,
    subject_name_bulletin VARCHAR(255) NOT NULL,
    requirement_type VARCHAR(30) NOT NULL,
    credits NUMERIC(3,1) NOT NULL,
    assigned_year INTEGER,
    bulletin_code VARCHAR(50),
    field_category VARCHAR(50),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (syllabus_id, department_code)
);

CREATE INDEX idx_course_req_type ON course_requirements(requirement_type);
CREATE INDEX idx_course_req_dept ON course_requirements(department_code);
CREATE INDEX idx_course_req_year ON course_requirements(assigned_year);
"""

UPSERT_COURSE_SQL = """
INSERT INTO courses (
    syllabus_id, academic_year, course_code, timetable_code, subject_name,
    subtitle, credits, credits_raw, year_range, class_name, semester, term_schedule,
    faculties, department_codes, subject_type_code, category_code, language,
    teaching_type, teaching_methods, instructors, instructors_tantou_raw,
    instructors_tannin_raw, instructor_codes, contact_method, description,
    objectives, schedule_raw, schedule_sessions, work_outside_class,
    grading_policy, evaluation_criteria, feedback_method, textbooks, textbook_notes,
    "references", reference_notes, notes, detail_url, relative_ref_path
) VALUES (
    $1, $2, $3, $4, $5,
    $6, $7, $8, $9, $10, $11, $12,
    $13, $14, $15, $16, $17,
    $18, $19, $20::jsonb, $21,
    $22, $23, $24, $25,
    $26, $27, $28::jsonb, $29,
    $30, $31, $32, $33, $34,
    $35, $36, $37, $38, $39
);
"""


def _eval_pg_dsn() -> str:
    host = os.getenv("EVAL_DB_HOST", "cn-eval-pgvector")
    port = os.getenv("EVAL_DB_PORT", "5432")
    name = os.getenv("EVAL_DB_NAME", "coursenavigator_eval")
    user = os.getenv("EVAL_DB_USER", "eval")
    password = os.getenv("EVAL_DB_PASSWORD", "eval_password_only")
    return f"postgresql://{user}:{password}@{host}:{port}/{name}"


def _eval_neo4j_cfg() -> tuple[str, str, str]:
    uri = os.getenv("EVAL_NEO4J_URI", "bolt://cn-eval-neo4j:7687")
    user = os.getenv("EVAL_NEO4J_USER", "neo4j")
    password = os.getenv("EVAL_NEO4J_PASSWORD", "eval_password_only")
    return uri, user, password


async def load_postgres(conn: asyncpg.Connection, data_dir: Path) -> None:
    bundle = load_kansai_bundle(data_dir)
    await conn.execute(CREATE_SCHEMA_SQL)

    course_rows = [
        (
            str(c["syllabus_id"]),
            int(c.get("academic_year") or 2026),
            str(c.get("course_code") or ""),
            c.get("timetable_code"),
            str(c.get("subject_name") or ""),
            c.get("subtitle"),
            c.get("credits"),
            c.get("credits_raw"),
            c.get("year_range"),
            c.get("class_name"),
            c.get("semester"),
            c.get("term_schedule"),
            list(c.get("faculties") or []),
            list(c.get("department_codes") or []),
            c.get("subject_type_code"),
            c.get("category_code"),
            c.get("language"),
            c.get("teaching_type"),
            list(c.get("teaching_methods") or []),
            json.dumps(c.get("instructors") or [], ensure_ascii=False),
            list(c.get("instructors_tantou_raw") or []),
            list(c.get("instructors_tannin_raw") or []),
            list(c.get("instructor_codes") or []),
            c.get("contact_method"),
            c.get("description"),
            c.get("objectives"),
            c.get("schedule_raw"),
            json.dumps(c.get("schedule_sessions") or [], ensure_ascii=False),
            c.get("work_outside_class"),
            c.get("grading_policy"),
            c.get("evaluation_criteria"),
            c.get("feedback_method"),
            list(c.get("textbooks") or []),
            c.get("textbook_notes"),
            list(c.get("references") or []),
            c.get("reference_notes"),
            c.get("notes"),
            c.get("detail_url"),
            c.get("relative_ref_path"),
        )
        for c in bundle.courses
    ]
    await conn.executemany(UPSERT_COURSE_SQL, course_rows)

    emb_rows = [
        (sid, vector_literal(l2_normalize(item["embedding"])))
        for sid, item in sorted(bundle.embeddings_by_sid.items())
    ]
    await conn.executemany(
        f"INSERT INTO {EVAL_EMBEDDING_TABLE} (syllabus_id, embedding) VALUES ($1, $2::vector);",
        emb_rows,
    )

    # [EXPERIMENTAL - Exp C] Postgres 卒業要件・科目区分マスター投入
    grad = bundle.bulletin_requirements["graduation_requirement"]
    await conn.execute(
        """
        INSERT INTO graduation_requirements (
            requirement_id, academic_year, faculty_code, faculty_name,
            department_code, department_name, total_credits,
            general_education_credits, general_designated_credits,
            foreign_language_credits, foreign_lang_first_credits, foreign_lang_second_credits,
            major_credits, major_required_credits, major_elective_required_credits,
            thesis_requirements, rules_notes
        ) VALUES (
            $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16::jsonb, $17
        )
        """,
        grad["requirement_id"],
        int(grad["academic_year"]),
        grad["faculty_code"],
        grad["faculty_name"],
        grad["department_code"],
        grad["department_name"],
        grad["total_credits"],
        grad["general_education_credits"],
        grad["general_designated_credits"],
        grad["foreign_language_credits"],
        grad["foreign_lang_first_credits"],
        grad["foreign_lang_second_credits"],
        grad["major_credits"],
        grad["major_required_credits"],
        grad["major_elective_required_credits"],
        json.dumps(grad.get("thesis_requirements") or {}, ensure_ascii=False),
        list(grad.get("rules_notes") or []),
    )
    valid_sids = {str(c["syllabus_id"]) for c in bundle.courses}
    cr_rows = []
    for item in bundle.bulletin_requirements.get("courses", []):
        for sid in item.get("matched_syllabus_ids") or []:
            s_str = str(sid)
            if s_str in valid_sids:
                cr_rows.append(
                    (
                        s_str,
                        grad["department_code"],
                        grad["department_name"],
                        item["subject_name_bulletin"],
                        item["requirement_type"],
                        item["credits"],
                        item.get("assigned_year"),
                        item.get("bulletin_code"),
                        item.get("field_category"),
                    )
                )
    if cr_rows:
        await conn.executemany(
            """
            INSERT INTO course_requirements (
                syllabus_id, department_code, department_name, subject_name_bulletin,
                requirement_type, credits, assigned_year, bulletin_code, field_category
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            ON CONFLICT (syllabus_id, department_code) DO UPDATE SET
                requirement_type = EXCLUDED.requirement_type,
                credits = EXCLUDED.credits,
                assigned_year = EXCLUDED.assigned_year,
                bulletin_code = EXCLUDED.bulletin_code,
                field_category = EXCLUDED.field_category
            """,
            cr_rows,
        )

    await conn.execute(f"ANALYZE courses; ANALYZE {EVAL_EMBEDDING_TABLE}; ANALYZE graduation_requirements; ANALYZE course_requirements;")


async def load_neo4j(driver: Any, data_dir: Path) -> None:
    bundle = load_kansai_bundle(data_dir)
    async with driver.session() as session:
        await session.run("MATCH (n) DETACH DELETE n;")

        constraints = [
            "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Course) REQUIRE c.syllabus_id IS UNIQUE",
            "CREATE INDEX IF NOT EXISTS FOR (c:Course) ON (c.course_code)",
            "CREATE INDEX IF NOT EXISTS FOR (c:Course) ON (c.timetable_code)",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (g:CourseGroup) REQUIRE g.group_id IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (dp:DiplomaPolicy) REQUIRE dp.code IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (p:Professor) REQUIRE p.name IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (d:Department) REQUIRE d.code IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (f:Faculty) REQUIRE f.name IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (gr:GraduationRequirement) REQUIRE gr.requirement_id IS UNIQUE",
            "CREATE CONSTRAINT IF NOT EXISTS FOR (rc:RequirementCategory) REQUIRE rc.category_id IS UNIQUE",
        ]
        for q in constraints:
            await session.run(q)

        # 1. Courses + Professors + Departments + Faculties
        for i in range(0, len(bundle.courses), 500):
            batch = bundle.courses[i : i + 500]
            await session.run(
                """
                UNWIND $batch AS row
                MERGE (c:Course {syllabus_id: row.syllabus_id})
                SET c.course_code = row.course_code,
                    c.timetable_code = row.timetable_code,
                    c.name = row.subject_name,
                    c.title = row.subject_name,
                    c.subtitle = row.subtitle,
                    c.description = row.description,
                    c.objectives = row.objectives,
                    c.credits = row.credits,
                    c.academic_year = row.academic_year,
                    c.year_range = row.year_range,
                    c.class_name = row.class_name,
                    c.semester = row.semester,
                    c.term_schedule = row.term_schedule,
                    c.language = row.language,
                    c.teaching_type = row.teaching_type,
                    c.detail_url = row.detail_url
                """,
                batch=batch,
            )
            await session.run(
                """
                UNWIND $batch AS row
                MATCH (c:Course {syllabus_id: row.syllabus_id})
                UNWIND row.instructors AS inst
                WITH c, inst WHERE inst.name IS NOT NULL AND inst.name <> ''
                MERGE (p:Professor {name: inst.name})
                ON CREATE SET p.code = inst.code
                MERGE (c)-[r:TAUGHT_BY]->(p)
                SET r.is_primary = inst.is_primary
                """,
                batch=batch,
            )
            await session.run(
                """
                UNWIND $batch AS row
                MATCH (c:Course {syllabus_id: row.syllabus_id})
                UNWIND row.department_codes AS dcode
                WITH c, dcode WHERE dcode IS NOT NULL AND dcode <> ''
                MERGE (d:Department {code: dcode})
                MERGE (c)-[:BELONGS_TO]->(d)
                """,
                batch=batch,
            )
            await session.run(
                """
                UNWIND $batch AS row
                MATCH (c:Course {syllabus_id: row.syllabus_id})
                UNWIND row.faculties AS fname
                WITH c, fname WHERE fname IS NOT NULL AND fname <> ''
                MERGE (f:Faculty {name: fname})
                MERGE (c)-[:OFFERED_BY]->(f)
                """,
                batch=batch,
            )

        # 2. Curriculum groups & edges
        gdata = bundle.curriculum_graph
        faculty = gdata.get("faculty", "環境都市工学部")
        dept = gdata.get("department", "エネルギー環境・化学工学科")
        course_groups = []
        dps = []
        memberships = []
        for g in gdata.get("groups", []):
            gid = g["group_id"]
            if gid.startswith("DP"):
                dps.append({"code": gid, "name": g.get("label", gid)})
            else:
                course_groups.append(
                    {
                        "group_id": gid,
                        "label": g.get("label", ""),
                        "academic_year": g.get("academic_year", 0),
                        "semester": g.get("semester"),
                    }
                )
                for m in g.get("member_courses", []):
                    if m.get("syllabus_id"):
                        memberships.append(
                            {
                                "group_id": gid,
                                "syllabus_id": str(m["syllabus_id"]),
                                "subject_name": m.get("normalized_name") or m.get("raw_name"),
                            }
                        )
        prereq_edges = []
        dp_edges = []
        for e in gdata.get("edges", []):
            tgt = e.get("target_group_id", "")
            etype = e.get("edge_type", "")
            if tgt.startswith("DP") or etype == "dp_contribution":
                dp_edges.append(
                    {
                        "source_group_id": e["source_group_id"],
                        "target_group_id": tgt,
                        "edge_type": etype or "dp_contribution",
                    }
                )
            else:
                prereq_edges.append(
                    {
                        "source_group_id": e["source_group_id"],
                        "target_group_id": tgt,
                        "edge_type": etype or "prerequisite",
                        "is_major_connection": bool(e.get("is_major_connection", True)),
                    }
                )

        await session.run(
            """
            UNWIND $groups AS g
            MERGE (cg:CourseGroup {group_id: g.group_id})
            SET cg.label = g.label, cg.academic_year = g.academic_year, cg.semester = g.semester,
                cg.faculty = $faculty, cg.department = $department
            """,
            groups=course_groups,
            faculty=faculty,
            department=dept,
        )
        await session.run(
            """
            UNWIND $dps AS dp
            MERGE (d:DiplomaPolicy {code: dp.code})
            SET d.name = dp.name, d.faculty = $faculty, d.department = $department
            """,
            dps=dps,
            faculty=faculty,
            department=dept,
        )
        await session.run(
            """
            UNWIND $edges AS e
            MATCH (src:CourseGroup {group_id: e.source_group_id})
            MATCH (tgt:CourseGroup {group_id: e.target_group_id})
            MERGE (src)-[r:PREREQUISITE_FOR]->(tgt)
            SET r.edge_type = e.edge_type, r.is_major = e.is_major_connection
            """,
            edges=prereq_edges,
        )
        await session.run(
            """
            UNWIND $dp_edges AS de
            MATCH (src:CourseGroup {group_id: de.source_group_id})
            MATCH (dp:DiplomaPolicy {code: de.target_group_id})
            MERGE (src)-[r:CONTRIBUTES_TO]->(dp)
            SET r.edge_type = de.edge_type
            """,
            dp_edges=dp_edges,
        )
        await session.run(
            """
            UNWIND $memberships AS m
            MATCH (cg:CourseGroup {group_id: m.group_id})
            MATCH (c:Course {syllabus_id: m.syllabus_id})
            MERGE (c)-[:BELONGS_TO_GROUP]->(cg)
            """,
            memberships=memberships,
        )

        # 3. Bulletin CEE requirements & direct prerequisites
        grad = bundle.bulletin_requirements["graduation_requirement"]
        thesis = grad.get("thesis_requirements") or {}
        # [EXPERIMENTAL - Exp C] ingestion/src/loaders/graph/experimental_requirements_loader.py 準拠の拡張プロパティ
        await session.run(
            """
            MERGE (gr:GraduationRequirement {requirement_id: $req_id})
            SET gr.academic_year = $year, gr.faculty_code = $fc, gr.faculty_name = $fn,
                gr.department_code = $dc, gr.department_name = $dn,
                gr.total_credits = $tc, gr.major_required_credits = $mrc,
                gr.major_elective_required_credits = $merc,
                gr.general_education_credits = $gec,
                gr.general_designated_credits = $gdc,
                gr.foreign_language_credits = $flc,
                gr.foreign_lang_first_credits = $fl1,
                gr.foreign_lang_second_credits = $fl2,
                gr.major_credits = $mc,
                gr.thesis_requirements_json = $tjson,
                gr.max_unearned_required_courses = $muxc,
                gr.max_unearned_required_credits = $muxcr,
                gr.min_major_elective_required_credits = $minerc,
                gr.mandatory_courses_completed = $mand,
                gr.thesis_prerequisite_course = $tpre,
                gr.thesis_raw_condition_text = $traw,
                gr.rules_notes = $rnotes,
                gr.is_experimental_exp_c = true
            """,
            req_id=grad["requirement_id"],
            year=grad["academic_year"],
            fc=grad["faculty_code"],
            fn=grad["faculty_name"],
            dc=grad["department_code"],
            dn=grad["department_name"],
            tc=grad["total_credits"],
            mrc=grad["major_required_credits"],
            merc=grad["major_elective_required_credits"],
            gec=grad.get("general_education_credits"),
            gdc=grad.get("general_designated_credits"),
            flc=grad.get("foreign_language_credits"),
            fl1=grad.get("foreign_lang_first_credits"),
            fl2=grad.get("foreign_lang_second_credits"),
            mc=grad.get("major_credits"),
            tjson=json.dumps(thesis, ensure_ascii=False),
            muxc=thesis.get("max_unearned_required_courses"),
            muxcr=thesis.get("max_unearned_required_credits"),
            minerc=thesis.get("min_major_elective_required_credits"),
            mand=list(thesis.get("mandatory_courses_completed") or []),
            tpre=thesis.get("prerequisite_course"),
            traw=thesis.get("raw_condition_text"),
            rnotes=list(grad.get("rules_notes") or []),
        )
        cats = [
            {
                "category_id": f"{grad['requirement_id']}_required",
                "name": "専門教育_必修",
                "type": "required",
                "required_credits": grad["major_required_credits"],
            },
            {
                "category_id": f"{grad['requirement_id']}_elective_required",
                "name": "専門教育_選択必修",
                "type": "elective_required",
                "required_credits": grad["major_elective_required_credits"],
            },
            {
                "category_id": f"{grad['requirement_id']}_elective",
                "name": "専門教育_選択",
                "type": "elective",
                "required_credits": 0.0,
            },
        ]
        await session.run(
            """
            UNWIND $categories AS cat
            MERGE (rc:RequirementCategory {category_id: cat.category_id})
            SET rc.name = cat.name, rc.requirement_type = cat.type, rc.required_credits = cat.required_credits
            WITH rc
            MATCH (gr:GraduationRequirement {requirement_id: $req_id})
            MERGE (gr)-[:HAS_CATEGORY]->(rc)
            """,
            categories=cats,
            req_id=grad["requirement_id"],
        )
        classifications = []
        for item in bundle.bulletin_requirements["courses"]:
            req_type = item["requirement_type"]
            cat_id = f"{grad['requirement_id']}_{req_type}"
            for sid in item.get("matched_syllabus_ids", []):
                classifications.append(
                    {
                        "syllabus_id": str(sid),
                        "category_id": cat_id,
                        "req_type": req_type,
                        "dept_code": grad["department_code"],
                        "credits": item.get("credits"),
                        "assigned_year": item.get("assigned_year"),
                        "bulletin_code": item.get("bulletin_code"),
                        "field_category": item.get("field_category"),
                        "subject_name_bulletin": item.get("subject_name_bulletin"),
                    }
                )
        await session.run(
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
                r.is_experimental_exp_c = true
            """,
            batch=classifications,
        )
        await session.run(
            """
            UNWIND $rules AS r
            MATCH (target:Course) WHERE target.name STARTS WITH r.target_name
            MATCH (prereq:Course) WHERE prereq.name STARTS WITH r.prereq_name
            MERGE (target)-[rel:REQUIRES_PREREQUISITE]->(prereq)
            SET rel.rule = r.rule, rel.is_mandatory = true
            """,
            rules=list(DIRECT_PREREQ_RULES),
        )

        # 4. Node embeddings & vector index & fulltext index
        emb_items = [
            {"syllabus_id": sid, "embedding": l2_normalize(v["embedding"])}
            for sid, v in sorted(bundle.embeddings_by_sid.items())
        ]
        for i in range(0, len(emb_items), 500):
            await session.run(
                """
                UNWIND $batch AS item
                MATCH (c:Course {syllabus_id: item.syllabus_id})
                SET c.embedding = item.embedding
                """,
                batch=emb_items[i : i + 500],
            )
        await session.run(
            f"""
            CREATE VECTOR INDEX {VECTOR_INDEX} IF NOT EXISTS
            FOR (c:Course) ON (c.embedding)
            OPTIONS {{
              indexConfig: {{
                `vector.dimensions`: {EMBEDDING_DIMENSIONS},
                `vector.similarity_function`: 'cosine'
              }}
            }}
            """
        )
        await session.run(
            f"""
            CREATE FULLTEXT INDEX {FULLTEXT_INDEX} IF NOT EXISTS
            FOR (c:Course) ON EACH [c.name, c.title, c.subtitle, c.description]
            OPTIONS {{indexConfig: {{`fulltext.analyzer`: 'cjk'}}}}
            """
        )

        # 5. SIMILAR_TO edges
        pairs = compute_similarity_pairs(bundle.embeddings_by_sid, threshold=0.70, top_k=5, model_name=EMBEDDING_MODEL)
        for i in range(0, len(pairs), 1000):
            await session.run(
                """
                UNWIND $batch AS rel
                MATCH (src:Course {syllabus_id: rel.source_id})
                MATCH (tgt:Course {syllabus_id: rel.target_id})
                MERGE (src)-[r:SIMILAR_TO]->(tgt)
                SET r.score = rel.score, r.model = rel.model
                """,
                batch=pairs[i : i + 1000],
            )

        # Wait for vector & fulltext indexes ONLINE
        for _ in range(60):
            res = await session.run("SHOW INDEXES YIELD name, type, state WHERE type IN ['VECTOR', 'FULLTEXT'] RETURN name, state;")
            rows = await res.data()
            if len(rows) >= 2 and all(r["state"] == "ONLINE" for r in rows):
                break
            await asyncio.sleep(1.0)


async def check_parity(conn: asyncpg.Connection, driver: Any) -> dict[str, Any]:
    pg_sids = [r["syllabus_id"] for r in await conn.fetch("SELECT syllabus_id FROM courses ORDER BY syllabus_id ASC")]
    pg_emb_rows = await conn.fetch(f"SELECT syllabus_id, embedding::text AS vec FROM {EVAL_EMBEDDING_TABLE} ORDER BY syllabus_id ASC")
    pg_emb_parsed = {r["syllabus_id"]: json.loads(r["vec"]) for r in pg_emb_rows}
    pg_id_set = set(pg_sids)

    async with driver.session() as session:
        neo_res = await session.run("MATCH (c:Course) RETURN c.syllabus_id AS sid, c.embedding AS emb ORDER BY sid ASC")
        neo_rows = await neo_res.data()
        counts_res = await session.run(
            """
            CALL { MATCH (c:Course) RETURN 'Course' AS k, count(c) AS v
            UNION ALL MATCH (g:CourseGroup) RETURN 'CourseGroup' AS k, count(g) AS v
            UNION ALL MATCH (d:DiplomaPolicy) RETURN 'DiplomaPolicy' AS k, count(d) AS v
            UNION ALL MATCH ()-[r:BELONGS_TO_GROUP]->() RETURN 'BELONGS_TO_GROUP' AS k, count(r) AS v
            UNION ALL MATCH ()-[r:PREREQUISITE_FOR]->() RETURN 'PREREQUISITE_FOR' AS k, count(r) AS v
            UNION ALL MATCH ()-[r:CLASSIFIED_AS]->() RETURN 'CLASSIFIED_AS' AS k, count(r) AS v
            UNION ALL MATCH ()-[r:REQUIRES_PREREQUISITE]->() RETURN 'REQUIRES_PREREQUISITE_EDGES' AS k, count(r) AS v
            UNION ALL MATCH ()-[r:SIMILAR_TO]->() RETURN 'SIMILAR_TO' AS k, count(r) AS v
            } RETURN k, v
            """
        )
        counts = {r["k"]: r["v"] for r in await counts_res.data()}
        prereq_rules_res = await session.run(
            "MATCH ()-[r:REQUIRES_PREREQUISITE]->() RETURN count(DISTINCT r.rule) AS rules_cnt"
        )
        counts["REQUIRES_PREREQUISITE_RULES"] = (await prereq_rules_res.single())["rules_cnt"]
        idx_res = await session.run("SHOW INDEXES YIELD name, type, state RETURN name, type, state")
        indexes = await idx_res.data()

    neo_sids = [r["sid"] for r in neo_rows]
    neo_id_set = set(neo_sids)
    jaccard = len(pg_id_set & neo_id_set) / len(pg_id_set | neo_id_set)

    vec_mismatches = 0
    for r in neo_rows:
        sid = r["sid"]
        nvec = r["emb"]
        pvec = pg_emb_parsed.get(sid)
        if not pvec or not nvec or len(pvec) != len(nvec):
            vec_mismatches += 1
            continue
        if max(abs(float(a) - float(b)) for a, b in zip(pvec, nvec)) > 1e-6:
            vec_mismatches += 1

    # Also test exact-vs-float32 SHA256 hashes of PG vectors and Neo4j vectors
    return {
        "pg_courses": len(pg_sids),
        "pg_embeddings": len(pg_emb_rows),
        "neo4j_courses": len(neo_sids),
        "jaccard": jaccard,
        "pg_ids_sha256": canonical_sha256(pg_sids),
        "neo_ids_sha256": canonical_sha256(neo_sids),
        "pg_text_vecs_sha256": canonical_sha256([pg_emb_parsed[k] for k in pg_sids]),
        "neo_vecs_sha256": canonical_sha256([r["emb"] for r in neo_rows]),
        "pg_vs_neo_maxdiff_gt_1e6": vec_mismatches,
        "graph_counts": counts,
        "neo4j_indexes": indexes,
    }


async def run_all(load: bool, parity: bool, data_dir: Path, out_path: Path | None) -> None:
    conn = await asyncpg.connect(_eval_pg_dsn())
    uri, user, pwd = _eval_neo4j_cfg()
    driver = AsyncGraphDatabase.driver(uri, auth=(user, pwd))
    try:
        if load:
            await load_postgres(conn, data_dir)
            await load_neo4j(driver, data_dir)
        if parity:
            res = await check_parity(conn, driver)
            text = json.dumps(res, ensure_ascii=False, indent=2)
            print(text)
            if out_path:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(text + "\n", "utf-8")
    finally:
        await conn.close()
        await driver.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--load", action="store_true")
    parser.add_argument("--check-parity", action="store_true")
    parser.add_argument("--data-dir", type=Path, default=default_data_dir())
    parser.add_argument("--out", type=Path, default=RESULTS_DIR / "kansai_corpus_id_parity.json")
    args = parser.parse_args()
    asyncio.run(run_all(args.load, args.check_parity, args.data_dir, args.out))


if __name__ == "__main__":
    main()
