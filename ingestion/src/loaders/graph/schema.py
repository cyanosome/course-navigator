"""
Neo4j schema definitions, constraints, and Cypher queries for Curriculum & Course Ingestion.
University-agnostic schema using RFC 9562 UUIDv7 surrogate keys + composite natural keys.
"""

# Constraints ensuring uniqueness and fast lookups
CONSTRAINTS = [
    "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Course) REQUIRE c.course_key IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Course) REQUIRE c.course_uuid IS UNIQUE",
    "CREATE INDEX IF NOT EXISTS FOR (c:Course) ON (c.syllabus_id)",
    "CREATE INDEX IF NOT EXISTS FOR (c:Course) ON (c.course_code)",
    "CREATE INDEX IF NOT EXISTS FOR (c:Course) ON (c.timetable_code)",
    "CREATE INDEX IF NOT EXISTS FOR (c:Course) ON (c.university_code)",
    "CREATE INDEX IF NOT EXISTS FOR (c:Course) ON (c.academic_year)",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (s:Subject) REQUIRE s.subject_key IS UNIQUE",
    "CREATE INDEX IF NOT EXISTS FOR (s:Subject) ON (s.name)",
    "CREATE INDEX IF NOT EXISTS FOR (s:Subject) ON (s.university_code)",
    "CREATE INDEX IF NOT EXISTS FOR (s:Subject) ON (s.academic_year)",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (sem:Seminar) REQUIRE sem.seminar_key IS UNIQUE",
    "CREATE INDEX IF NOT EXISTS FOR (sem:Seminar) ON (sem.name)",
    "CREATE INDEX IF NOT EXISTS FOR (sem:Seminar) ON (sem.instructor_name)",
    "CREATE INDEX IF NOT EXISTS FOR (sem:Seminar) ON (sem.university_code)",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (g:CourseGroup) REQUIRE g.group_id IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (p:Professor) REQUIRE p.name IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (d:Department) REQUIRE d.code IS UNIQUE",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (f:Faculty) REQUIRE f.name IS UNIQUE",
]

# --- Curriculum Group Queries ---

INGEST_COURSE_GROUPS_QUERY = """
UNWIND $groups AS g
MERGE (cg:CourseGroup {group_id: g.group_id})
SET cg.label = g.label,
    cg.academic_year = g.academic_year,
    cg.semester = g.semester,
    cg.university_code = $university_code,
    cg.university = $university,
    cg.faculty = $faculty,
    cg.department = $department
"""

INGEST_GROUP_PREREQUISITES_QUERY = """
UNWIND $edges AS e
MATCH (src:CourseGroup {group_id: e.source_group_id})
MATCH (tgt:CourseGroup {group_id: e.target_group_id})
MERGE (src)-[r:PREREQUISITE_FOR]->(tgt)
SET r.edge_type = e.edge_type,
    r.is_major = e.is_major_connection
"""

INGEST_COURSE_MEMBERSHIPS_QUERY = """
UNWIND $memberships AS m
MATCH (cg:CourseGroup {group_id: m.group_id})
MERGE (c:Course {course_key: m.course_key})
ON CREATE SET c.course_uuid = m.course_uuid,
              c.syllabus_id = m.syllabus_id,
              c.university_code = m.university_code,
              c.academic_year = m.academic_year,
              c.name = m.subject_name
MERGE (c)-[:BELONGS_TO_GROUP]->(cg)
"""

# --- Detailed Course Queries (RDB Projection) ---

INGEST_COURSES_QUERY = """
UNWIND $batch AS row
MERGE (c:Course {course_key: row.course_key})
ON CREATE SET c.course_uuid = row.course_uuid
SET c.syllabus_id = row.syllabus_id,
    c.university_code = row.university_code,
    c.course_code = row.course_code,
    c.timetable_code = row.timetable_code,
    c.name = row.subject_name,
    c.title = row.subject_name,
    c.subtitle = row.subtitle,
    c.credits = row.credits,
    c.academic_year = row.academic_year,
    c.year_range = row.year_range,
    c.class_name = row.class_name,
    c.semester = row.semester,
    c.term_schedule = row.term_schedule,
    c.language = row.language,
    c.teaching_type = row.teaching_type,
    c.delivery_mode = row.delivery_mode,
    c.registration_method = row.registration_method,
    c.detail_url = row.detail_url,
    c.description = row.description,
    c.objectives = row.objectives
"""

INGEST_COURSE_PROFESSORS_QUERY = """
UNWIND $batch AS row
MATCH (c:Course {course_key: row.course_key})
UNWIND row.instructors AS inst
WITH c, inst WHERE inst.name IS NOT NULL AND inst.name <> ''
MERGE (p:Professor {name: inst.name})
ON CREATE SET p.code = inst.code
MERGE (c)-[r:TAUGHT_BY]->(p)
SET r.is_primary = inst.is_primary
"""

INGEST_COURSE_DEPARTMENTS_QUERY = """
UNWIND $batch AS row
MATCH (c:Course {course_key: row.course_key})
UNWIND row.department_codes AS dcode
WITH c, dcode WHERE dcode IS NOT NULL AND dcode <> ''
MERGE (d:Department {code: dcode})
MERGE (c)-[:BELONGS_TO]->(d)
"""

INGEST_COURSE_FACULTIES_QUERY = """
UNWIND $batch AS row
MATCH (c:Course {course_key: row.course_key})
UNWIND row.faculties AS fname
WITH c, fname WHERE fname IS NOT NULL AND fname <> ''
MERGE (f:Faculty {name: fname})
MERGE (c)-[:OFFERED_BY]->(f)
"""

# --- Logical Subject & Course-to-Course Edge Queries (University-agnostic) ---

INGEST_SUBJECTS_QUERY = """
UNWIND $subjects AS s
MERGE (sub:Subject {subject_key: s.subject_key})
SET sub.name = s.name,
    sub.normalized_name = s.normalized_name,
    sub.university_code = s.university_code,
    sub.academic_year = s.academic_year,
    sub.credits = s.credits,
    sub.req_type = s.req_type
"""

INGEST_COURSE_SUBJECT_LINKS_QUERY = """
UNWIND $links AS lk
MATCH (c:Course {course_key: lk.course_key})
MATCH (sub:Subject {subject_key: lk.subject_key})
MERGE (c)-[:INSTANCE_OF]->(sub)
"""


def _build_course_edge_query(rel_type: str) -> str:
    return f"""
UNWIND $edges AS e
MATCH (src:Subject) WHERE src.name = e.source_name
  AND ($university_code IS NULL OR src.university_code = $university_code)
MATCH (tgt:Subject) WHERE tgt.name = e.target_name
  AND ($university_code IS NULL OR tgt.university_code = $university_code)
MERGE (src)-[rel:{rel_type}]->(tgt)
SET rel.is_mandatory = coalesce(e.is_mandatory, false),
    rel.same_instructor = coalesce(e.same_instructor, false),
    rel.evidence = coalesce(e.evidence, ''),
    rel.reason = coalesce(e.reason, ''),
    rel.source_origin = coalesce(e.source_origin, 'curriculum')
"""


INGEST_COURSE_EDGE_QUERIES = {
    "REQUIRES_PREREQUISITE": _build_course_edge_query("REQUIRES_PREREQUISITE"),
    "RECOMMENDS_PREREQUISITE": _build_course_edge_query("RECOMMENDS_PREREQUISITE"),
    "COREQUISITE_OR_SERIES": _build_course_edge_query("COREQUISITE_OR_SERIES"),
    "INCOMPATIBLE_WITH": _build_course_edge_query("INCOMPATIBLE_WITH"),
}

# --- Instructor Seminar / Lab Longitudinal Group Queries ---

INGEST_SEMINARS_QUERY = """
UNWIND $seminars AS sem
MERGE (sn:Seminar {seminar_key: sem.seminar_key})
SET sn.name = sem.name,
    sn.instructor_name = sem.instructor_name,
    sn.university_code = sem.university_code,
    sn.academic_year = sem.academic_year,
    sn.stages = sem.stages
WITH sn, sem
WHERE sem.instructor_name IS NOT NULL AND sem.instructor_name <> ''
MERGE (p:Professor {name: sem.instructor_name})
MERGE (sn)-[:LED_BY]->(p)
"""

INGEST_COURSE_SEMINAR_LINKS_QUERY = """
UNWIND $links AS lk
MATCH (c:Course {course_key: lk.course_key})
MATCH (sn:Seminar {seminar_key: lk.seminar_key})
MERGE (c)-[r:PART_OF_SEMINAR]->(sn)
SET r.stage = lk.stage
"""
