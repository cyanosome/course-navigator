"""第2弾実験（関西大学 1,029 科目）比較用の 5 手法 Retriever 実装（報告書 §5・§10 準拠）。"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import asyncpg
from neo4j import AsyncDriver
from pydantic import BaseModel, Field

from experiments.shared.corpus import EVAL_EMBEDDING_TABLE, FULLTEXT_INDEX, VECTOR_INDEX, vector_literal
from experiments.shared.metrics_base import KansaiQuerySpec

RRF_K = 60


class RankedCourse(BaseModel):
    code: str
    title: str
    score: float
    source: str = ""


class QueryCounter:
    def __init__(self) -> None:
        self.sql = 0
        self.cypher = 0

    @property
    def total(self) -> int:
        return self.sql + self.cypher


@dataclass
class KansaiBackends:
    pg_pool: asyncpg.Pool
    neo4j_driver: AsyncDriver
    query_vectors: dict[str, list[float]]


def _year_candidates(target_year: str | None) -> list[str]:
    if not target_year:
        return []
    if target_year == "１年次":
        return ["１年次", "１〜２年次", "１〜４年次"]
    if target_year == "２年次":
        return ["２年次", "１〜２年次", "２〜３年次", "１〜４年次", "２〜４年次"]
    if target_year == "３年次":
        return ["３年次", "２〜３年次", "１〜４年次", "２〜４年次", "３・４年次"]
    if target_year == "４年次":
        return ["４年次", "１〜４年次", "２〜４年次", "３・４年次"]
    return [target_year]


def _semester_candidates(target_sem: str | None) -> list[str]:
    if not target_sem:
        return []
    if target_sem in ("春", "前期", "前期(春)", "前期（春）"):
        return ["前期(春)", "前期", "春", "通年", "春集", "春（隔・ク）"]
    if target_sem in ("秋", "後期", "後期(秋)", "後期（秋）"):
        return ["後期(秋)", "後期", "秋", "通年", "秋集", "秋（隔・ク）"]
    return [target_sem, "通年"]


async def retrieve_c1_pg_pure_vector(
    spec: KansaiQuerySpec,
    k: int,
    backends: KansaiBackends,
    counter: QueryCounter,
    exact_scan: bool = False,
) -> list[RankedCourse]:
    vec_lit = vector_literal(backends.query_vectors[spec.question_id])
    sql = f"""
    WITH nn AS (
        SELECT e.syllabus_id, (1 - (e.embedding <=> $1::vector)) AS sim
        FROM {EVAL_EMBEDDING_TABLE} e
        ORDER BY e.embedding <=> $1::vector ASC
        LIMIT $4
    )
    SELECT c.course_code AS code, MAX(c.subject_name) AS title, MAX(nn.sim) AS score
    FROM nn
    JOIN courses c ON c.syllabus_id = nn.syllabus_id
    WHERE ($2::text IS NULL OR c.course_code <> $2)
    GROUP BY c.course_code
    ORDER BY score DESC, code ASC
    LIMIT $3
    """
    cand_limit = 1029 if exact_scan else max(k * 8, 80)
    async with backends.pg_pool.acquire() as conn:
        if exact_scan:
            async with conn.transaction():
                await conn.execute("SET LOCAL enable_indexscan = off; SET LOCAL enable_bitmapscan = off;")
                counter.sql += 1
                rows = await conn.fetch(sql, vec_lit, spec.anchor_code, k, cand_limit)
        else:
            counter.sql += 1
            rows = await conn.fetch(sql, vec_lit, spec.anchor_code, k, cand_limit)
    return [
        RankedCourse(code=r["code"], title=r["title"], score=float(r["score"]), source="pgvector")
        for r in rows
    ]


async def retrieve_c2_pg_vector_metadata(
    spec: KansaiQuerySpec,
    k: int,
    backends: KansaiBackends,
    counter: QueryCounter,
) -> list[RankedCourse]:
    vec_lit = vector_literal(backends.query_vectors[spec.question_id])
    years = _year_candidates(spec.target_year)
    sems = _semester_candidates(spec.target_semester)
    sql = f"""
    WITH nn AS (
        SELECT e.syllabus_id, (1 - (e.embedding <=> $1::vector)) AS sim
        FROM {EVAL_EMBEDDING_TABLE} e
        ORDER BY e.embedding <=> $1::vector ASC
        LIMIT 1029
    )
    SELECT c.course_code AS code, MAX(c.subject_name) AS title, MAX(nn.sim) AS score
    FROM nn
    JOIN courses c ON c.syllabus_id = nn.syllabus_id
    WHERE ($2::text IS NULL OR c.course_code <> $2)
      AND (cardinality($4::text[]) = 0 OR c.year_range = ANY($4::text[]))
      AND (cardinality($5::text[]) = 0 OR c.semester = ANY($5::text[]))
    GROUP BY c.course_code
    ORDER BY score DESC, code ASC
    LIMIT $3
    """
    async with backends.pg_pool.acquire() as conn:
        counter.sql += 1
        rows = await conn.fetch(sql, vec_lit, spec.anchor_code, k, years, sems)
    return [
        RankedCourse(code=r["code"], title=r["title"], score=float(r["score"]), source="pgvector+meta")
        for r in rows
    ]


async def retrieve_c3_neo4j_pure_graph(
    spec: KansaiQuerySpec,
    k: int,
    backends: KansaiBackends,
    counter: QueryCounter,
) -> list[RankedCourse]:
    async with backends.neo4j_driver.session() as session:
        if spec.anchor_code and spec.category == "cat3_prereq":
            cypher = """
            MATCH (a:Course {course_code: $anchor})
            OPTIONAL MATCH (a)-[:REQUIRES_PREREQUISITE*1..2]->(dp:Course)
            OPTIONAL MATCH (a)-[:BELONGS_TO_GROUP]->(ag:CourseGroup)<-[gp_path:PREREQUISITE_FOR*1..2]-(pg:CourseGroup)<-[:BELONGS_TO_GROUP]-(gp:Course)
            WITH collect(DISTINCT {c: dp, d: 0.5}) + collect(DISTINCT {c: gp, d: size(gp_path)}) AS raw
            UNWIND raw AS item
            WITH item.c AS c, item.d AS d
            WHERE c IS NOT NULL AND c.course_code <> $anchor
            WITH c.course_code AS code, head(collect(c.name)) AS title, min(coalesce(d, 2)) AS min_d
            RETURN code, title, (1.0 / (1.0 + min_d)) AS score
            ORDER BY score DESC, code ASC
            LIMIT $limit
            """
            counter.cypher += 1
            res = await session.run(cypher, anchor=spec.anchor_code, limit=k)
            rows = await res.data()
        elif spec.anchor_code and spec.category == "cat4_substitution":
            cypher = """
            MATCH (a:Course {course_code: $anchor})-[:BELONGS_TO_GROUP]->(g:CourseGroup)<-[:BELONGS_TO_GROUP]-(sib:Course)
            WHERE sib.course_code <> $anchor
            WITH sib.course_code AS code, head(collect(sib.name)) AS title
            RETURN code, title, 1.0 AS score
            ORDER BY code ASC
            LIMIT $limit
            """
            counter.cypher += 1
            res = await session.run(cypher, anchor=spec.anchor_code, limit=k)
            rows = await res.data()
        else:
            cypher = f"""
            CALL db.index.fulltext.queryNodes('{FULLTEXT_INDEX}', $ft_query) YIELD node AS c, score
            WHERE ($anchor IS NULL OR c.course_code <> $anchor)
            WITH c.course_code AS code, head(collect(c.name)) AS title, max(score) AS score
            RETURN code, title, score
            ORDER BY score DESC, code ASC
            LIMIT $limit
            """
            counter.cypher += 1
            res = await session.run(cypher, ft_query=spec.fulltext_query, anchor=spec.anchor_code, limit=k)
            rows = await res.data()
    return [
        RankedCourse(code=r["code"], title=r["title"], score=float(r["score"]), source="neo4j_pure_graph")
        for r in rows
    ]


async def retrieve_c4_neo4j_vector_only(
    spec: KansaiQuerySpec,
    k: int,
    backends: KansaiBackends,
    counter: QueryCounter,
) -> list[RankedCourse]:
    qvec = backends.query_vectors[spec.question_id]
    cypher = f"""
    CALL db.index.vector.queryNodes('{VECTOR_INDEX}', $cand_limit, $qvec) YIELD node AS c, score
    WHERE ($anchor IS NULL OR c.course_code <> $anchor)
    WITH c.course_code AS code, head(collect(c.name)) AS title, max(score) AS score
    RETURN code, title, score
    ORDER BY score DESC, code ASC
    LIMIT $limit
    """
    async with backends.neo4j_driver.session() as session:
        counter.cypher += 1
        res = await session.run(cypher, cand_limit=max(k * 8, 80), qvec=qvec, anchor=spec.anchor_code, limit=k)
        rows = await res.data()
    return [
        RankedCourse(code=r["code"], title=r["title"], score=float(r["score"]), source="neo4j_vector")
        for r in rows
    ]


async def retrieve_c5_neo4j_hybrid_graphrag(
    spec: KansaiQuerySpec,
    k: int,
    backends: KansaiBackends,
    counter: QueryCounter,
) -> list[RankedCourse]:
    qvec = backends.query_vectors[spec.question_id]
    async with backends.neo4j_driver.session() as session:
        if spec.anchor_code and spec.category == "cat3_prereq":
            # 2-layer prerequisite DAG (direct REQUIRES_PREREQUISITE + CourseGroup PREREQUISITE_FOR*1..2)
            # reranked by vector cosine similarity with query_embedding (§10.1)
            cypher = """
            MATCH (a:Course {course_code: $anchor})
            OPTIONAL MATCH (a)-[:REQUIRES_PREREQUISITE*1..2]->(dp:Course)
            OPTIONAL MATCH (a)-[:BELONGS_TO_GROUP]->(ag:CourseGroup)<-[gp_path:PREREQUISITE_FOR*1..2]-(pg:CourseGroup)<-[:BELONGS_TO_GROUP]-(gp:Course)
            WITH collect(DISTINCT {c: dp, boost: 0.25}) + collect(DISTINCT {c: gp, boost: 0.15 / toFloat(coalesce(size(gp_path), 1))}) AS raw
            UNWIND raw AS item
            WITH item.c AS c, item.boost AS boost
            WHERE c IS NOT NULL AND c.course_code <> $anchor AND c.embedding IS NOT NULL
            WITH c.course_code AS code,
                 head(collect(c.name)) AS title,
                 max(vector.similarity.cosine(c.embedding, $qvec) + boost) AS score
            RETURN code, title, score
            ORDER BY score DESC, code ASC
            LIMIT $limit
            """
            counter.cypher += 1
            res = await session.run(cypher, anchor=spec.anchor_code, qvec=qvec, limit=k)
            rows = await res.data()
        elif spec.anchor_code and spec.category == "cat4_substitution":
            # Substitution Hybrid: combine CourseGroup siblings + SIMILAR_TO neighbors + vector,
            # filtering out higher capstone prerequisites (e.g., 特別研究１・２) when anchor is not 4Y capstone
            cypher = f"""
            CALL () {{
                MATCH (a:Course {{course_code: $anchor}})-[:BELONGS_TO_GROUP]->(:CourseGroup)<-[:BELONGS_TO_GROUP]-(c:Course)
                WHERE c.course_code <> $anchor
                RETURN c, 1.0 / (60 + 1) AS rrf
                UNION ALL
                MATCH (a:Course {{course_code: $anchor}})-[s:SIMILAR_TO]->(c:Course)
                WHERE c.course_code <> $anchor
                  AND NOT (exists((c)-[:REQUIRES_PREREQUISITE]->()) AND a.year_range <> '４年次')
                WITH c, max(s.score) AS sscore ORDER BY sscore DESC LIMIT 20
                RETURN c, 1.0 / (60 + 2) AS rrf
                UNION ALL
                CALL db.index.vector.queryNodes('{VECTOR_INDEX}', 30, $qvec) YIELD node AS c, score
                WHERE c.course_code <> $anchor
                  AND NOT (exists((c)-[:REQUIRES_PREREQUISITE]->()) AND c.year_range = '４年次')
                RETURN c, score * 0.02 AS rrf
            }}
            WITH c.course_code AS code, head(collect(c.name)) AS title, sum(rrf) AS score
            RETURN code, title, score
            ORDER BY score DESC, code ASC
            LIMIT $limit
            """
            counter.cypher += 1
            res = await session.run(cypher, anchor=spec.anchor_code, qvec=qvec, limit=k)
            rows = await res.data()
        else:
            # Cat 1 & Cat 2: Single-clause Vector seed + SIMILAR_TO + BELONGS_TO_GROUP expansion (§10.3)
            years = _year_candidates(spec.target_year)
            sems = _semester_candidates(spec.target_semester)
            if years or sems:
                # Cat 2: Metadata filter enforced in single Cypher query
                cypher = f"""
                CALL db.index.vector.queryNodes('{VECTOR_INDEX}', 200, $qvec) YIELD node AS seed, score
                WHERE (size($years) = 0 OR seed.year_range IN $years)
                  AND (size($sems) = 0 OR seed.semester IN $sems)
                WITH seed.course_code AS code, head(collect(seed.name)) AS title, max(score) AS score
                RETURN code, title, score
                ORDER BY score DESC, code ASC
                LIMIT $limit
                """
                counter.cypher += 1
                res = await session.run(cypher, qvec=qvec, years=years, sems=sems, limit=k)
                rows = await res.data()
            else:
                # Cat 1 exact §10.3 mechanism: two OPTIONAL MATCHes (SIMILAR_TO x BELONGS_TO_GROUP) in one clause
                cypher = f"""
                CALL db.index.vector.queryNodes('{VECTOR_INDEX}', 10, $qvec) YIELD node AS seed, score
                WITH seed, score ORDER BY score DESC
                OPTIONAL MATCH (seed)-[:SIMILAR_TO]->(sim_c:Course)
                OPTIONAL MATCH (seed)-[:BELONGS_TO_GROUP]->(:CourseGroup)<-[:BELONGS_TO_GROUP]-(grp_c:Course)
                WITH collect(DISTINCT {{c: seed, pts: 1.0 / 61.0}})
                   + collect(DISTINCT {{c: sim_c, pts: 1.0 / 65.0}})
                   + collect(DISTINCT {{c: grp_c, pts: 1.0 / 62.0}}) AS items
                UNWIND items AS it
                WITH it.c AS c, it.pts AS pts
                WHERE c IS NOT NULL
                WITH c.course_code AS code, head(collect(c.name)) AS title, sum(pts) AS score
                RETURN code, title, score
                ORDER BY score DESC, code ASC
                LIMIT $limit
                """
                counter.cypher += 1
                res = await session.run(cypher, qvec=qvec, limit=k)
                rows = await res.data()
    return [
        RankedCourse(code=r["code"], title=r["title"], score=float(r["score"]), source="neo4j_hybrid")
        for r in rows
    ]


RETRIEVER_REGISTRY = {
    "C1_pg_pure_vector": retrieve_c1_pg_pure_vector,
    "C2_pg_vector_metadata": retrieve_c2_pg_vector_metadata,
    "C3_neo4j_pure_graph": retrieve_c3_neo4j_pure_graph,
    "C4_neo4j_vector_only": retrieve_c4_neo4j_vector_only,
    "C5_neo4j_hybrid_graphrag": retrieve_c5_neo4j_hybrid_graphrag,
}
