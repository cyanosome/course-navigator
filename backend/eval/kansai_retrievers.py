"""関西大学シラバス比較実験の 5 手法 Retriever 実装（prereg_kansai_eval.md §2 準拠）。

C1: pg_pure_vector (PostgreSQL 18 + pgvector HNSW / Exact)
C2: pg_vector_metadata (PostgreSQL 18 + pgvector + SQL WHERE)
C3: neo4j_pure_graph (Neo4j CJK Fulltext + 2層カリキュラム DAG)
C4: neo4j_vector_only (Neo4j Vector Index 単体 / 校正用対照群)
C5: neo4j_hybrid_graphrag (Neo4j Vector Index + 2層 DAG + SIMILAR_TO + RRF)
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import asyncpg
from neo4j import AsyncDriver
from pydantic import BaseModel, Field

from eval.embeddings import vector_literal
from eval.kansai_corpus import YEAR_TO_FULLWIDTH

__all__ = [
    "CONDITION_IDS",
    "DEFAULT_EF_SEARCH",
    "FULLTEXT_INDEX",
    "HYBRID_SEED_M",
    "REGISTRY",
    "RRF_K",
    "KansaiBackends",
    "KansaiRankedItem",
    "QueryCounter",
]

CONDITION_IDS = (
    "C1_pg_pure_vector",
    "C2_pg_vector_metadata",
    "C3_neo4j_pure_graph",
    "C4_neo4j_vector_only",
    "C5_neo4j_hybrid_graphrag",
)

DEFAULT_EF_SEARCH = 40
HYBRID_SEED_M = 5
RRF_K = 60
FULLTEXT_INDEX = "eval_kansai_fulltext"
VECTOR_INDEX = "course_embedding_index"

_LUCENE_SPECIAL = re.compile(r'([+\-&|!(){}\[\]^"~*?:\\/])')


class KansaiRankedItem(BaseModel):
    course_code: str
    syllabus_id: str
    title: str
    score: float
    evidence: list[str] = Field(default_factory=list)


class QueryCounter:
    """1 回の retrieve で発行した物理 DB クエリ数を記録する。"""

    def __init__(self) -> None:
        self.sql = 0
        self.cypher = 0

    @property
    def total(self) -> int:
        return self.sql + self.cypher


class _CountingPgConn:
    def __init__(self, conn: asyncpg.Connection, counter: QueryCounter) -> None:
        self._conn = conn
        self._counter = counter

    async def execute(self, query: str, *args: Any) -> str:
        return await self._conn.execute(query, *args)

    async def fetch(self, query: str, *args: Any) -> list[asyncpg.Record]:
        self._counter.sql += 1
        return await self._conn.fetch(query, *args)


class _CountingNeoSession:
    def __init__(self, session: Any, counter: QueryCounter) -> None:
        self._session = session
        self._counter = counter

    async def run(self, query: str, parameters: Mapping[str, Any] | None = None, **kwargs: Any) -> Any:
        self._counter.cypher += 1
        return await self._session.run(query, parameters, **kwargs)


@dataclass
class KansaiBackends:
    pg_pool: asyncpg.Pool
    neo_driver: AsyncDriver
    query_vectors: Mapping[str, Sequence[float]]
    use_exact_pg: bool = False
    ef_search: int = DEFAULT_EF_SEARCH


Retriever = Callable[[Mapping[str, Any], int, KansaiBackends, QueryCounter], Awaitable[list[KansaiRankedItem]]]
REGISTRY: dict[str, Retriever] = {}


def register(name: str) -> Callable[[Retriever], Retriever]:
    def decorator(func: Retriever) -> Retriever:
        REGISTRY[name] = func
        return func

    return decorator


def _dedup_by_course_code(
    items: Sequence[KansaiRankedItem],
    *,
    anchor_code: str | None,
    limit: int,
) -> list[KansaiRankedItem]:
    seen: set[str] = set()
    out: list[KansaiRankedItem] = []
    for it in items:
        if anchor_code and it.course_code == anchor_code:
            continue
        if it.course_code in seen:
            continue
        seen.add(it.course_code)
        out.append(it)
        if len(out) >= limit:
            break
    return out


def _pg_constraint_sql(constraints: Mapping[str, Any] | None, first_param: int) -> tuple[str, list[Any]]:
    if not constraints:
        return "", []
    clauses: list[str] = []
    params: list[Any] = []
    year = constraints.get("year")
    if year is not None:
        yr_str = YEAR_TO_FULLWIDTH.get(int(year))
        if yr_str:
            clauses.append(f"c.year_range = ${first_param + len(params)}")
            params.append(yr_str)
    term = constraints.get("term")
    if term:
        prefix = "春" if str(term).startswith("春") else ("秋" if str(term).startswith("秋") else str(term))
        clauses.append(
            f"(c.semester LIKE ${first_param + len(params)} || '%' OR c.semester = '通年')"
        )
        params.append(prefix)
    if not clauses:
        return "", []
    return "WHERE " + " AND ".join(clauses), params


def _cypher_constraint_clause(constraints: Mapping[str, Any] | None, alias: str = "c") -> tuple[str, dict[str, Any]]:
    if not constraints:
        return "", {}
    parts: list[str] = []
    params: dict[str, Any] = {}
    year = constraints.get("year")
    if year is not None:
        yr_str = YEAR_TO_FULLWIDTH.get(int(year))
        if yr_str:
            parts.append(f"{alias}.year_range = $c_year")
            params["c_year"] = yr_str
    term = constraints.get("term")
    if term:
        prefix = "春" if str(term).startswith("春") else ("秋" if str(term).startswith("秋") else str(term))
        parts.append(f"({alias}.semester STARTS WITH $c_term OR {alias}.semester = '通年')")
        params["c_term"] = prefix
    if not parts:
        return "", {}
    return " AND ".join(parts), params


def _sanitize_fulltext_query(raw: str) -> str:
    """Lucene 構文の誤動作を防ぎつつ、既存の OR キーワード結合は維持する。"""
    tokens = [tok.strip() for tok in raw.split() if tok.strip()]
    escaped: list[str] = []
    for tok in tokens:
        if tok == "OR":
            escaped.append("OR")
        else:
            escaped.append(_LUCENE_SPECIAL.sub(r"\\\1", tok))
    return " ".join(escaped) or "*"


async def _run_pg_vector(
    spec: Mapping[str, Any],
    limit: int,
    backends: KansaiBackends,
    counter: QueryCounter,
    *,
    apply_metadata: bool,
) -> list[KansaiRankedItem]:
    qvec = vector_literal(backends.query_vectors[spec["question_id"]])
    constraints = spec["query_spec"].get("constraints") if apply_metadata else None
    where_sql, extra_params = _pg_constraint_sql(constraints, first_param=2)
    fetch_limit = max(limit * 6, 60)

    sql = f"""
    SELECT e.syllabus_id, e.course_code, e.subject_name,
           1 - (e.embedding <=> $1::vector) AS score
    FROM eval_kansai_embeddings e
    JOIN courses c ON c.syllabus_id = e.syllabus_id
    {where_sql}
    ORDER BY e.embedding <=> $1::vector ASC, e.syllabus_id ASC
    LIMIT ${2 + len(extra_params)}
    """
    async with backends.pg_pool.acquire() as raw_conn:
        async with raw_conn.transaction():
            conn = _CountingPgConn(raw_conn, counter)
            if backends.use_exact_pg:
                await conn.execute("SET LOCAL enable_indexscan = off;")
            else:
                await conn.execute(f"SET LOCAL hnsw.ef_search = {int(backends.ef_search)};")
            rows = await conn.fetch(sql, qvec, *extra_params, fetch_limit)

    items = [
        KansaiRankedItem(
            course_code=str(r["course_code"]),
            syllabus_id=str(r["syllabus_id"]),
            title=str(r["subject_name"]),
            score=float(r["score"]),
            evidence=["pgvector_exact" if backends.use_exact_pg else "pgvector_hnsw"],
        )
        for r in rows
    ]
    return _dedup_by_course_code(items, anchor_code=spec["query_spec"].get("anchor_code"), limit=limit)


@register("C1_pg_pure_vector")
async def retrieve_c1(
    spec: Mapping[str, Any], limit: int, backends: KansaiBackends, counter: QueryCounter
) -> list[KansaiRankedItem]:
    return await _run_pg_vector(spec, limit, backends, counter, apply_metadata=False)


@register("C2_pg_vector_metadata")
async def retrieve_c2(
    spec: Mapping[str, Any], limit: int, backends: KansaiBackends, counter: QueryCounter
) -> list[KansaiRankedItem]:
    return await _run_pg_vector(spec, limit, backends, counter, apply_metadata=True)


@register("C3_neo4j_pure_graph")
async def retrieve_c3(
    spec: Mapping[str, Any], limit: int, backends: KansaiBackends, counter: QueryCounter
) -> list[KansaiRankedItem]:
    qspec = spec["query_spec"]
    mode = qspec["mode"]
    anchor_code = qspec.get("anchor_code")
    taken_codes = set(spec["persona"].get("taken_course_codes", []))
    fetch_limit = max(limit * 6, 60)

    async with backends.neo_driver.session() as raw_session:
        session = _CountingNeoSession(raw_session, counter)

        if mode == "prereq" and anchor_code:
            # 2層前提トポロジー探索: 科目間直接前提 + CourseGroup 系統前提
            cypher = """
            MATCH (target:Course {course_code: $anchor_code})
            OPTIONAL MATCH p1 = (target)-[:REQUIRES_PREREQUISITE*1..3]->(d1:Course)
            WITH target, collect(DISTINCT {c: d1, hop: length(p1), kind: 'direct'}) AS direct_hits
            OPTIONAL MATCH (target)-[:BELONGS_TO_GROUP]->(tg:CourseGroup)<-[p2:PREREQUISITE_FOR*1..3]-(pg:CourseGroup)<-[:BELONGS_TO_GROUP]-(d2:Course)
            WITH direct_hits, collect(DISTINCT {c: d2, hop: length(p2), kind: 'group'}) AS group_hits
            UNWIND (direct_hits + group_hits) AS hit
            WITH hit.c AS c, min(hit.hop) AS min_hop, collect(DISTINCT hit.kind) AS kinds
            WHERE c IS NOT NULL AND NOT c.course_code IN $taken_codes
            RETURN c.course_code AS course_code,
                   c.syllabus_id AS syllabus_id,
                   coalesce(c.title, c.name) AS title,
                   1.0 / min_hop AS score,
                   kinds AS evidence
            ORDER BY min_hop ASC, course_code ASC
            LIMIT $limit
            """
            res = await session.run(
                cypher,
                {"anchor_code": anchor_code, "taken_codes": list(taken_codes), "limit": fetch_limit},
            )
            rows = await res.data()
        elif mode == "similar" and anchor_code:
            # Pure Graph (ベクトル不使用): 同一 CourseGroup 内メンバー + タイトル全文検索
            ft_q = _sanitize_fulltext_query(qspec.get("fulltext_query") or spec["question"])
            cypher = """
            MATCH (target:Course {course_code: $anchor_code})
            OPTIONAL MATCH (target)-[:BELONGS_TO_GROUP]->(:CourseGroup)<-[:BELONGS_TO_GROUP]-(g_other:Course)
            WITH collect(DISTINCT {c: g_other, s: 1.0, src: 'same_group'}) AS grp_items
            CALL {
                WITH $ft_q AS q
                CALL db.index.fulltext.queryNodes($ft_idx, q) YIELD node, score
                WITH node, score,
                     CASE WHEN node:Course THEN [node]
                          ELSE [(m:Course)-[:BELONGS_TO_GROUP]->(node) | m] END AS cs
                UNWIND cs AS c
                RETURN collect({c: c, s: score * 0.1, src: 'fulltext'}) AS ft_items
            }
            UNWIND (grp_items + ft_items) AS item
            WITH item.c AS c, max(item.s) AS score, collect(DISTINCT item.src) AS evidence
            WHERE c IS NOT NULL
            RETURN c.course_code AS course_code,
                   c.syllabus_id AS syllabus_id,
                   coalesce(c.title, c.name) AS title,
                   score,
                   evidence
            ORDER BY score DESC, course_code ASC
            LIMIT $limit
            """
            res = await session.run(
                cypher,
                {"anchor_code": anchor_code, "ft_q": ft_q, "ft_idx": FULLTEXT_INDEX, "limit": fetch_limit},
            )
            rows = await res.data()
        else:
            # Topic / Metadata: CJK 全文検索のみ（語彙非対称性の限界を検証）
            ft_q = _sanitize_fulltext_query(qspec.get("fulltext_query") or spec["question"])
            where_clause, c_params = _cypher_constraint_clause(qspec.get("constraints"), alias="c")
            where_sql = f"AND {where_clause}" if where_clause else ""
            cypher = f"""
            CALL db.index.fulltext.queryNodes($ft_idx, $ft_q) YIELD node, score
            WITH node, score,
                 CASE WHEN node:Course THEN [node]
                      ELSE [(m:Course)-[:BELONGS_TO_GROUP]->(node) | m] END AS cs
            UNWIND cs AS c
            WITH c, max(score) AS best_score
            WHERE c IS NOT NULL {where_sql}
            RETURN c.course_code AS course_code,
                   c.syllabus_id AS syllabus_id,
                   coalesce(c.title, c.name) AS title,
                   best_score AS score,
                   ['fulltext'] AS evidence
            ORDER BY best_score DESC, course_code ASC
            LIMIT $limit
            """
            res = await session.run(
                cypher,
                {"ft_idx": FULLTEXT_INDEX, "ft_q": ft_q, "limit": fetch_limit, **c_params},
            )
            rows = await res.data()

    items = [
        KansaiRankedItem(
            course_code=str(r["course_code"]),
            syllabus_id=str(r["syllabus_id"]),
            title=str(r["title"]),
            score=float(r["score"]),
            evidence=[str(x) for x in (r.get("evidence") or [])],
        )
        for r in rows
        if r.get("course_code")
    ]
    return _dedup_by_course_code(items, anchor_code=anchor_code, limit=limit)


@register("C4_neo4j_vector_only")
async def retrieve_c4(
    spec: Mapping[str, Any], limit: int, backends: KansaiBackends, counter: QueryCounter
) -> list[KansaiRankedItem]:
    qvec = [float(x) for x in backends.query_vectors[spec["question_id"]]]
    fetch_limit = max(limit * 6, 60)

    cypher = """
    CALL db.index.vector.queryNodes($vec_idx, $cand_limit, $qvec) YIELD node AS c, score
    RETURN c.course_code AS course_code,
           c.syllabus_id AS syllabus_id,
           coalesce(c.title, c.name) AS title,
           score,
           ['neo4j_vector'] AS evidence
    ORDER BY score DESC, c.syllabus_id ASC
    """
    async with backends.neo_driver.session() as raw_session:
        session = _CountingNeoSession(raw_session, counter)
        res = await session.run(
            cypher,
            {"vec_idx": VECTOR_INDEX, "cand_limit": fetch_limit, "qvec": qvec},
        )
        rows = await res.data()

    items = [
        KansaiRankedItem(
            course_code=str(r["course_code"]),
            syllabus_id=str(r["syllabus_id"]),
            title=str(r["title"]),
            score=float(r["score"]),
            evidence=["neo4j_vector"],
        )
        for r in rows
        if r.get("course_code")
    ]
    return _dedup_by_course_code(items, anchor_code=spec["query_spec"].get("anchor_code"), limit=limit)


@register("C5_neo4j_hybrid_graphrag")
async def retrieve_c5(
    spec: Mapping[str, Any], limit: int, backends: KansaiBackends, counter: QueryCounter
) -> list[KansaiRankedItem]:
    qspec = spec["query_spec"]
    mode = qspec["mode"]
    anchor_code = qspec.get("anchor_code")
    taken_codes = set(spec["persona"].get("taken_course_codes", []))
    qvec = [float(x) for x in backends.query_vectors[spec["question_id"]]]
    constraints = qspec.get("constraints")
    fetch_limit = max(limit * 6, 60)

    async with backends.neo_driver.session() as raw_session:
        session = _CountingNeoSession(raw_session, counter)

        if mode == "prereq" and anchor_code:
            # 2層前提トポロジー探索 + Vector 類似度による関連順調整 + 既修得除外
            cypher = """
            MATCH (target:Course {course_code: $anchor_code})
            OPTIONAL MATCH p1 = (target)-[:REQUIRES_PREREQUISITE*1..3]->(d1:Course)
            WITH target, collect(DISTINCT {c: d1, hop: length(p1), kind: 'direct'}) AS direct_hits
            OPTIONAL MATCH (target)-[:BELONGS_TO_GROUP]->(tg:CourseGroup)<-[p2:PREREQUISITE_FOR*1..3]-(pg:CourseGroup)<-[:BELONGS_TO_GROUP]-(d2:Course)
            WITH direct_hits, collect(DISTINCT {c: d2, hop: length(p2), kind: 'group'}) AS group_hits
            UNWIND (direct_hits + group_hits) AS hit
            WITH hit.c AS c, min(hit.hop) AS min_hop, collect(DISTINCT hit.kind) AS kinds
            WHERE c IS NOT NULL AND NOT c.course_code IN $taken_codes
            WITH c, min_hop, kinds,
                 CASE WHEN c.embedding IS NOT NULL
                      THEN vector.similarity.cosine(c.embedding, $qvec)
                      ELSE 0.0 END AS vec_sim
            RETURN c.course_code AS course_code,
                   c.syllabus_id AS syllabus_id,
                   coalesce(c.title, c.name) AS title,
                   (1.0 / min_hop) + 0.5 * vec_sim AS score,
                   kinds + ['hybrid_prereq'] AS evidence
            ORDER BY min_hop ASC, vec_sim DESC, course_code ASC
            LIMIT $limit
            """
            res = await session.run(
                cypher,
                {
                    "anchor_code": anchor_code,
                    "taken_codes": list(taken_codes),
                    "qvec": qvec,
                    "limit": fetch_limit,
                },
            )
            rows = await res.data()
            items = [
                KansaiRankedItem(
                    course_code=str(r["course_code"]),
                    syllabus_id=str(r["syllabus_id"]),
                    title=str(r["title"]),
                    score=float(r["score"]),
                    evidence=[str(x) for x in (r.get("evidence") or [])],
                )
                for r in rows
                if r.get("course_code")
            ]
            return _dedup_by_course_code(items, anchor_code=anchor_code, limit=limit)

        if mode == "similar" and anchor_code:
            # カリキュラム補完: 同一/隣接 CourseGroup トポロジー + SIMILAR_TO + Vector 類似度 RRF 統合
            cypher = """
            MATCH (target:Course {course_code: $anchor_code})
            OPTIONAL MATCH (target)-[:BELONGS_TO_GROUP]->(tg:CourseGroup)
            OPTIONAL MATCH (tg)<-[:BELONGS_TO_GROUP]-(same_grp:Course)
            OPTIONAL MATCH (target)-[sim:SIMILAR_TO]-(sim_c:Course)
            OPTIONAL MATCH (sim_c)-[:BELONGS_TO_GROUP]->(sg:CourseGroup)
            WITH target,
                 collect(DISTINCT {c: same_grp, bonus: 0.4, src: 'same_group'}) AS g_cands,
                 collect(DISTINCT {c: sim_c, bonus: CASE WHEN sg IS NOT NULL THEN 0.3 ELSE 0.05 END + coalesce(sim.score, 0) * 0.3, src: 'similar_to'}) AS s_cands
            CALL {
                WITH $qvec AS qv
                CALL db.index.vector.queryNodes($vec_idx, 30, qv) YIELD node AS vc, score AS vs
                OPTIONAL MATCH (vc)-[:BELONGS_TO_GROUP]->(vg:CourseGroup)
                RETURN collect({c: vc, bonus: CASE WHEN vg IS NOT NULL THEN 0.25 ELSE 0.0 END + vs * 0.4, src: 'vec_cand'}) AS v_cands
            }
            UNWIND (g_cands + s_cands + v_cands) AS cand
            WITH cand.c AS c, sum(cand.bonus) AS total_score, collect(DISTINCT cand.src) AS evidence
            WHERE c IS NOT NULL AND c.course_code <> $anchor_code
            WITH c, total_score, evidence,
                 CASE WHEN c.embedding IS NOT NULL
                      THEN vector.similarity.cosine(c.embedding, $qvec)
                      ELSE 0.0 END AS q_sim
            RETURN c.course_code AS course_code,
                   c.syllabus_id AS syllabus_id,
                   coalesce(c.title, c.name) AS title,
                   total_score + 0.5 * q_sim AS score,
                   evidence + ['hybrid_sub'] AS evidence
            ORDER BY score DESC, course_code ASC
            LIMIT $limit
            """
            res = await session.run(
                cypher,
                {
                    "anchor_code": anchor_code,
                    "qvec": qvec,
                    "vec_idx": VECTOR_INDEX,
                    "limit": fetch_limit,
                },
            )
            rows = await res.data()
            items = [
                KansaiRankedItem(
                    course_code=str(r["course_code"]),
                    syllabus_id=str(r["syllabus_id"]),
                    title=str(r["title"]),
                    score=float(r["score"]),
                    evidence=[str(x) for x in (r.get("evidence") or [])],
                )
                for r in rows
                if r.get("course_code")
            ]
            return _dedup_by_course_code(items, anchor_code=anchor_code, limit=limit)

        if constraints:
            # Cat 2: Vector Index 候補 + Cypher 属性フィルタ + 要件区分展開
            where_clause, c_params = _cypher_constraint_clause(constraints, alias="c")
            cypher = f"""
            CALL db.index.vector.queryNodes($vec_idx, 200, $qvec) YIELD node AS c, score
            WHERE {where_clause}
            OPTIONAL MATCH (c)-[:CLASSIFIED_AS]->(req:RequirementCategory)
            RETURN c.course_code AS course_code,
                   c.syllabus_id AS syllabus_id,
                   coalesce(c.title, c.name) AS title,
                   score,
                   ['hybrid_filtered', coalesce(req.name, '')] AS evidence
            ORDER BY score DESC, c.syllabus_id ASC
            LIMIT $limit
            """
            res = await session.run(
                cypher,
                {"vec_idx": VECTOR_INDEX, "qvec": qvec, "limit": fetch_limit, **c_params},
            )
            rows = await res.data()
            items = [
                KansaiRankedItem(
                    course_code=str(r["course_code"]),
                    syllabus_id=str(r["syllabus_id"]),
                    title=str(r["title"]),
                    score=float(r["score"]),
                    evidence=[str(x) for x in (r.get("evidence") or []) if x],
                )
                for r in rows
                if r.get("course_code")
            ]
            return _dedup_by_course_code(items, anchor_code=anchor_code, limit=limit)

        # Cat 1: Vector 起点 + SIMILAR_TO + CourseGroup 展開を RRF 統合（1クエリ）
        cypher = """
        CALL db.index.vector.queryNodes($vec_idx, $cand_limit, $qvec) YIELD node AS seed, score
        WITH collect({c: seed, s: score, rank_src: 'vec'}) AS vec_list,
             collect(seed)[0..$seed_m] AS top_seeds
        UNWIND top_seeds AS snode
        OPTIONAL MATCH (snode)-[sim:SIMILAR_TO]->(nbr:Course)
        OPTIONAL MATCH (snode)-[:BELONGS_TO_GROUP]->(:CourseGroup)<-[:BELONGS_TO_GROUP]-(grp_nbr:Course)
        WITH vec_list,
             collect(DISTINCT {c: nbr, s: coalesce(sim.score, 0.0), rank_src: 'sim'}) AS sim_list,
             collect(DISTINCT {c: grp_nbr, s: 0.5, rank_src: 'grp'}) AS grp_list
        RETURN vec_list, sim_list, grp_list
        """
        res = await session.run(
            cypher,
            {"vec_idx": VECTOR_INDEX, "cand_limit": fetch_limit, "qvec": qvec, "seed_m": HYBRID_SEED_M},
        )
        rec = await res.single()
        vec_list = rec["vec_list"] if rec else []
        sim_list = rec["sim_list"] if rec else []
        grp_list = rec["grp_list"] if rec else []

    # RRF (k=60) 統合（course_code 単位）
    rrf_scores: dict[str, float] = {}
    meta_map: dict[str, tuple[str, str, set[str]]] = {}

    def _add_rank_list(entries: Sequence[Mapping[str, Any]], weight: float, src_name: str) -> None:
        seen_local: set[str] = set()
        rank_idx = 0
        # スコア降順ソート
        valid = [e for e in entries if e.get("c") is not None]
        valid.sort(key=lambda e: float(e.get("s") or 0.0), reverse=True)
        for e in valid:
            node = e["c"]
            cc = str(node.get("course_code") or "")
            sid = str(node.get("syllabus_id") or "")
            title = str(node.get("title") or node.get("name") or "")
            if not cc or cc in seen_local:
                continue
            seen_local.add(cc)
            rank_idx += 1
            rrf_scores[cc] = rrf_scores.get(cc, 0.0) + weight * (1.0 / (RRF_K + rank_idx))
            if cc not in meta_map:
                meta_map[cc] = (sid, title, set())
            meta_map[cc][2].add(src_name)

    _add_rank_list(vec_list, weight=1.5, src_name="vec")
    _add_rank_list(sim_list, weight=0.6, src_name="sim_edge")
    _add_rank_list(grp_list, weight=0.6, src_name="grp_edge")

    ranked_codes = sorted(rrf_scores.keys(), key=lambda cc: (-rrf_scores[cc], cc))
    items = [
        KansaiRankedItem(
            course_code=cc,
            syllabus_id=meta_map[cc][0],
            title=meta_map[cc][1],
            score=rrf_scores[cc],
            evidence=sorted(meta_map[cc][2]),
        )
        for cc in ranked_codes
    ]
    return _dedup_by_course_code(items, anchor_code=anchor_code, limit=limit)
