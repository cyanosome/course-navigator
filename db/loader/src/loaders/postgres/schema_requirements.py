"""
PostgreSQL Schema Definitions for Graduation Requirements and Course Classifications.
"""

import psycopg


def create_departments_table(conn: psycopg.Connection) -> None:
    """Create the departments master table if it does not exist (no FK dependency on courses)."""
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS departments (
                id VARCHAR(64) PRIMARY KEY,
                university_code VARCHAR(32) NOT NULL CHECK (university_code ~ '^[a-z0-9_]+$'),
                university VARCHAR(100) NOT NULL,
                faculty VARCHAR(100) NOT NULL,
                name VARCHAR(100) NOT NULL,
                syllabus_year INTEGER NOT NULL,
                data_version VARCHAR(64) NOT NULL,
                pg_academic_year INTEGER NOT NULL,
                pg_faculty_code VARCHAR(20) NOT NULL,
                pg_department_code VARCHAR(20) NOT NULL,
                neo4j_faculty VARCHAR(100) NOT NULL,
                neo4j_department VARCHAR(100) NOT NULL,
                created_at TIMESTAMPTZ DEFAULT NOW(),
                updated_at TIMESTAMPTZ DEFAULT NOW(),
                UNIQUE (university_code, pg_academic_year, pg_faculty_code, pg_department_code)
            );
            """
        )
    conn.commit()


def create_requirements_tables(conn: psycopg.Connection) -> None:
    """Create departments, graduation_requirements, and course_requirements tables if not exist."""
    create_departments_table(conn)
    with conn.cursor() as cur:
        # 1. Graduation Requirements Master Table
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS graduation_requirements (
                requirement_id VARCHAR(50) PRIMARY KEY,
                university_code VARCHAR(32) NOT NULL CHECK (university_code ~ '^[a-z0-9_]+$'),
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
                rules_notes TEXT[] DEFAULT '{}',
                annual_credit_cap INTEGER,
                online_credit_cap INTEGER,
                wide_elective_credits NUMERIC(4,1) DEFAULT 0.0,
                elective_required_groups_json JSONB DEFAULT '{}'::jsonb,
                created_at TIMESTAMPTZ DEFAULT NOW(),
                UNIQUE (university_code, academic_year, faculty_code, department_code)
            );
            """
        )

        # 2. Course Requirement Classification Table
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS course_requirements (
                university_code VARCHAR(32) NOT NULL CHECK (university_code ~ '^[a-z0-9_]+$'),
                academic_year INTEGER NOT NULL,
                syllabus_id VARCHAR(20) NOT NULL,
                department_code VARCHAR(20) NOT NULL,
                department_name VARCHAR(50) NOT NULL,
                subject_name_bulletin VARCHAR(255) NOT NULL,
                requirement_type VARCHAR(30) NOT NULL, -- 'required', 'elective_required', 'elective'
                credits NUMERIC(3,1) NOT NULL,
                assigned_year INTEGER,
                bulletin_code VARCHAR(50),
                field_category VARCHAR(50),
                elective_required_group VARCHAR(16),
                created_at TIMESTAMPTZ DEFAULT NOW(),
                PRIMARY KEY (university_code, academic_year, syllabus_id, department_code),
                FOREIGN KEY (university_code, academic_year, syllabus_id)
                    REFERENCES courses (university_code, academic_year, syllabus_id)
                    ON DELETE CASCADE
            );
            """
        )

        # Create helpful indexes
        cur.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_course_req_type ON course_requirements(requirement_type);
            CREATE INDEX IF NOT EXISTS idx_course_req_dept ON course_requirements(department_code);
            CREATE INDEX IF NOT EXISTS idx_course_req_year ON course_requirements(assigned_year);
            CREATE INDEX IF NOT EXISTS idx_course_req_scope ON course_requirements(university_code, academic_year, department_code);
            """
        )

    conn.commit()


def drop_requirements_tables(conn: psycopg.Connection) -> None:
    """Drop graduation_requirements and course_requirements tables."""
    with conn.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS course_requirements CASCADE;")
        cur.execute("DROP TABLE IF EXISTS graduation_requirements CASCADE;")
    conn.commit()
