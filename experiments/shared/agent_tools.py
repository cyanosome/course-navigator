"""実験 A（Option 1: Neo4j 統一）の 4 条件直交比較用 Agent Tool 群・条件別プロンプト。"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import Any, Literal

from google.genai import types
from pydantic import BaseModel, Field

from agent import courses_tools, deps
from agent.mcp_agent import build_mcp_agent
from agent.schemas import PlanAnswerPayload
from experiments.shared.corpus import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    EVAL_QUERY_EMBEDDING_TABLE,
    FULLTEXT_INDEX,
    VECTOR_INDEX,
    l2_normalize,
    vector_literal,
)
from experiments.shared.env import make_genai_client
from experiments.shared.retrievers import _semester_candidates, _year_candidates

ExpACondition = Literal[
    "A1_pure_graph_mcp",
    "A2_pure_vector_tool",
    "A3_vector_metadata_tool",
    "A4_hybrid_graphrag_mcp",
]

EXP_A_CONDITIONS: tuple[ExpACondition, ...] = (
    "A1_pure_graph_mcp",
    "A2_pure_vector_tool",
    "A3_vector_metadata_tool",
    "A4_hybrid_graphrag_mcp",
)

CONDITION_ALIASES: dict[str, ExpACondition] = {
    "A1": "A1_pure_graph_mcp",
    "A1_pure_graph_mcp": "A1_pure_graph_mcp",
    "A2": "A2_pure_vector_tool",
    "A2_pure_vector_tool": "A2_pure_vector_tool",
    "A3": "A3_vector_metadata_tool",
    "A3_vector_metadata_tool": "A3_vector_metadata_tool",
    "A4": "A4_hybrid_graphrag_mcp",
    "A4_hybrid_graphrag_mcp": "A4_hybrid_graphrag_mcp",
}


class VectorHit(BaseModel):
    syllabus_id: str
    course_code: str
    title: str
    class_name: str | None = None
    year_range: str | None = None
    semester: str | None = None
    term_schedule: str | None = None
    credits: float | None = None
    delivery_mode: str | None = None
    registration_method: str | None = None
    score: float
    groups: list[str] = Field(default_factory=list)
    prereq_groups: list[str] = Field(default_factory=list)
    direct_prereqs: list[str] = Field(default_factory=list)
    course_relations: list[dict[str, Any]] = Field(default_factory=list)
    seminars: list[str] = Field(default_factory=list)
    description_preview: str = ""


class SearchToolResult(BaseModel):
    method: str
    hits: list[VectorHit] = Field(default_factory=list)
    error: str | None = None


_VECTOR_CACHE: dict[str, list[float]] = {}
_GENAI_CLIENT: Any = None


async def _embed_query_cached(query: str) -> list[float]:
    """クエリ文字列の 768 次元正規化ベクトルをキャッシュ（メモリ → Postgres）付きで取得する。"""
    normalized_q = " ".join(query.strip().split())
    sha = hashlib.sha256(normalized_q.encode("utf-8")).hexdigest()
    if sha in _VECTOR_CACHE:
        return _VECTOR_CACHE[sha]

    pool = deps.db_pool()
    if pool is not None:
        try:
            async with pool.acquire() as conn:
                row = await conn.fetchrow(
                    f"SELECT embedding::text AS vec FROM {EVAL_QUERY_EMBEDDING_TABLE} WHERE text_sha256 = $1 LIMIT 1",
                    sha,
                )
                if row and row["vec"]:
                    vec = [float(x) for x in json.loads(row["vec"])]
                    _VECTOR_CACHE[sha] = vec
                    return vec
        except Exception:
            pass

    global _GENAI_CLIENT
    if _GENAI_CLIENT is None:
        _GENAI_CLIENT = make_genai_client()
    res = _GENAI_CLIENT.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=[types.Content(parts=[types.Part.from_text(text=normalized_q)])],
        config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMENSIONS),
    )
    vec = l2_normalize(res.embeddings[0].values)
    _VECTOR_CACHE[sha] = vec

    if pool is not None:
        qid = f"adhoc_{sha[:16]}"
        try:
            async with pool.acquire() as conn:
                await conn.execute(
                    f"""
                    INSERT INTO {EVAL_QUERY_EMBEDDING_TABLE} (question_id, text_sha256, model, dims, embedding)
                    VALUES ($1, $2, $3, $4, $5::vector)
                    ON CONFLICT (question_id) DO UPDATE SET
                        text_sha256 = EXCLUDED.text_sha256,
                        embedding = EXCLUDED.embedding
                    """,
                    qid,
                    sha,
                    EMBEDDING_MODEL,
                    EMBEDDING_DIMENSIONS,
                    vector_literal(vec),
                )
        except Exception:
            pass
    return vec


def _rows_to_hits(rows: list[dict[str, Any]], *, limit: int) -> list[VectorHit]:
    hits: list[VectorHit] = []
    for r in rows[:limit]:
        desc = " ".join(str(r.get("description") or "").split())[:160]
        hits.append(
            VectorHit(
                syllabus_id=str(r["syllabus_id"]),
                course_code=str(r.get("course_code") or ""),
                title=str(r.get("title") or ""),
                class_name=r.get("class_name"),
                year_range=r.get("year_range"),
                semester=r.get("semester"),
                term_schedule=r.get("term_schedule"),
                credits=float(r["credits"]) if r.get("credits") is not None else None,
                delivery_mode=r.get("delivery_mode"),
                registration_method=r.get("registration_method"),
                score=round(float(r.get("score") or 0.0), 4),
                groups=list(r.get("groups") or []),
                prereq_groups=list(r.get("prereq_groups") or []),
                direct_prereqs=list(r.get("direct_prereqs") or []),
                course_relations=[rel for rel in (r.get("course_relations") or []) if rel and rel.get("target")],
                seminars=list(r.get("seminars") or []),
                description_preview=desc,
            )
        )
    return hits


async def search_vector(query: str, top_k: int = 15) -> dict[str, Any]:
    """Neo4j 上のコース意味ベクトルインデックス (course_embedding_index) のみを用いて類似科目を検索する。"""
    driver = deps.neo4j_driver()
    if driver is None:
        return SearchToolResult(method="vector_only", error="Neo4j driver not configured").model_dump()
    qvec = await _embed_query_cached(query)
    safe_k = max(1, min(int(top_k), 30))
    cypher = f"""
    CALL db.index.vector.queryNodes('{VECTOR_INDEX}', $cand_k, $qvec) YIELD node AS c, score
    RETURN c.syllabus_id AS syllabus_id, c.course_code AS course_code, c.name AS title,
           c.class_name AS class_name, c.year_range AS year_range, c.semester AS semester,
           c.term_schedule AS term_schedule, c.credits AS credits, c.description AS description,
           score
    ORDER BY score DESC, syllabus_id ASC
    LIMIT $limit
    """
    async with driver.session() as session:
        res = await session.run(cypher, cand_k=max(safe_k * 2, 40), qvec=qvec, limit=safe_k)
        rows = await res.data()
    return SearchToolResult(method="vector_only", hits=_rows_to_hits(rows, limit=safe_k)).model_dump()


async def search_vector_meta(
    query: str,
    target_year: str | None = None,
    target_semester: str | None = None,
    term_schedule_contains: str | None = None,
    faculty_name: str | None = None,
    top_k: int = 15,
) -> dict[str, Any]:
    """Neo4j ベクトル検索に加えて開講年次・学期・曜限・学部のメタデータ条件で厳密絞り込みを行う。"""
    driver = deps.neo4j_driver()
    if driver is None:
        return SearchToolResult(method="vector_metadata", error="Neo4j driver not configured").model_dump()
    qvec = await _embed_query_cached(query)
    safe_k = max(1, min(int(top_k), 30))
    years = _year_candidates(target_year)
    sems = _semester_candidates(target_semester)
    sched_filter = (term_schedule_contains or "").strip()
    fac_filter = (faculty_name or "").strip()

    cypher = f"""
    CALL db.index.vector.queryNodes('{VECTOR_INDEX}', 300, $qvec) YIELD node AS c, score
    WHERE (size($years) = 0 OR c.year_range IN $years)
      AND (size($sems) = 0 OR c.semester IN $sems)
      AND ($sched = '' OR coalesce(c.term_schedule, '') CONTAINS $sched)
      AND ($fac = '' OR exists {{ MATCH (c)-[:OFFERED_BY]->(f:Faculty) WHERE f.name CONTAINS $fac }})
    RETURN c.syllabus_id AS syllabus_id, c.course_code AS course_code, c.name AS title,
           c.class_name AS class_name, c.year_range AS year_range, c.semester AS semester,
           c.term_schedule AS term_schedule, c.credits AS credits, c.description AS description,
           score
    ORDER BY score DESC, syllabus_id ASC
    LIMIT $limit
    """
    async with driver.session() as session:
        res = await session.run(
            cypher,
            qvec=qvec,
            years=years,
            sems=sems,
            sched=sched_filter,
            fac=fac_filter,
            limit=safe_k,
        )
        rows = await res.data()
    return SearchToolResult(method="vector_metadata", hits=_rows_to_hits(rows, limit=safe_k)).model_dump()


async def search_hybrid(
    query: str,
    target_year: str | None = None,
    target_semester: str | None = None,
    term_schedule_contains: str | None = None,
    anchor_course_name: str | None = None,
    top_k: int = 15,
) -> dict[str, Any]:
    """Neo4j 上で Vector + CJK Fulltext + 系統図 DAG (CourseGroup / PREREQUISITE_FOR / SIMILAR_TO) を RRF 統合検索する。"""
    driver = deps.neo4j_driver()
    if driver is None:
        return SearchToolResult(method="hybrid_graphrag", error="Neo4j driver not configured").model_dump()
    qvec = await _embed_query_cached(query)
    safe_k = max(1, min(int(top_k), 30))
    years = _year_candidates(target_year)
    sems = _semester_candidates(target_semester)
    sched_filter = (term_schedule_contains or "").strip()
    ft_term = " ".join(w for w in query.strip().split() if w)[:80]

    # 1) Vector top candidates
    vec_cypher = f"""
    CALL db.index.vector.queryNodes('{VECTOR_INDEX}', 150, $qvec) YIELD node AS c, score
    WHERE (size($years) = 0 OR c.year_range IN $years)
      AND (size($sems) = 0 OR c.semester IN $sems)
      AND ($sched = '' OR coalesce(c.term_schedule, '') CONTAINS $sched)
    OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup)
    OPTIONAL MATCH (pg:CourseGroup)-[:PREREQUISITE_FOR*1..2]->(g)
    OPTIONAL MATCH (c)-[:INSTANCE_OF]->(sub:Subject)-[rp:REQUIRES_PREREQUISITE|RECOMMENDS_PREREQUISITE|COREQUISITE_OR_SERIES|INCOMPATIBLE_WITH]->(psub:Subject)
    OPTIONAL MATCH (c)-[rp_dir:REQUIRES_PREREQUISITE]->(pc:Course)
    OPTIONAL MATCH (c)-[:PART_OF_SEMINAR]->(sem:Seminar)
    RETURN c.syllabus_id AS syllabus_id, c.course_code AS course_code, c.name AS title,
           c.class_name AS class_name, c.year_range AS year_range, c.semester AS semester,
           c.term_schedule AS term_schedule, c.credits AS credits, c.description AS description,
           c.delivery_mode AS delivery_mode, c.registration_method AS registration_method,
           collect(DISTINCT g.label) AS groups,
           collect(DISTINCT pg.label) AS prereq_groups,
           collect(DISTINCT CASE WHEN type(rp) = 'REQUIRES_PREREQUISITE' THEN psub.name WHEN rp_dir IS NOT NULL THEN pc.name ELSE null END) AS direct_prereqs,
           collect(DISTINCT CASE WHEN psub IS NOT NULL THEN {{type: type(rp), target: psub.name, evidence: coalesce(rp.evidence, ''), reason: coalesce(rp.reason, '')}} WHEN pc IS NOT NULL THEN {{type: type(rp_dir), target: pc.name, evidence: coalesce(rp_dir.rule, ''), reason: ''}} ELSE null END) AS course_relations,
           collect(DISTINCT sem.name) AS seminars,
           score
    ORDER BY score DESC, syllabus_id ASC
    LIMIT 25
    """

    # 2) Fulltext + Graph neighbors
    ft_cypher = f"""
    CALL db.index.fulltext.queryNodes('{FULLTEXT_INDEX}', $ft) YIELD node AS c, score
    WHERE (size($years) = 0 OR c.year_range IN $years)
      AND (size($sems) = 0 OR c.semester IN $sems)
      AND ($sched = '' OR coalesce(c.term_schedule, '') CONTAINS $sched)
    OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup)
    OPTIONAL MATCH (pg:CourseGroup)-[:PREREQUISITE_FOR*1..2]->(g)
    OPTIONAL MATCH (c)-[:INSTANCE_OF]->(sub:Subject)-[rp:REQUIRES_PREREQUISITE|RECOMMENDS_PREREQUISITE|COREQUISITE_OR_SERIES|INCOMPATIBLE_WITH]->(psub:Subject)
    OPTIONAL MATCH (c)-[rp_dir:REQUIRES_PREREQUISITE]->(pc:Course)
    OPTIONAL MATCH (c)-[:PART_OF_SEMINAR]->(sem:Seminar)
    RETURN c.syllabus_id AS syllabus_id, c.course_code AS course_code, c.name AS title,
           c.class_name AS class_name, c.year_range AS year_range, c.semester AS semester,
           c.term_schedule AS term_schedule, c.credits AS credits, c.description AS description,
           c.delivery_mode AS delivery_mode, c.registration_method AS registration_method,
           collect(DISTINCT g.label) AS groups,
           collect(DISTINCT pg.label) AS prereq_groups,
           collect(DISTINCT CASE WHEN type(rp) = 'REQUIRES_PREREQUISITE' THEN psub.name WHEN rp_dir IS NOT NULL THEN pc.name ELSE null END) AS direct_prereqs,
           collect(DISTINCT CASE WHEN psub IS NOT NULL THEN {{type: type(rp), target: psub.name, evidence: coalesce(rp.evidence, ''), reason: coalesce(rp.reason, '')}} WHEN pc IS NOT NULL THEN {{type: type(rp_dir), target: pc.name, evidence: coalesce(rp_dir.rule, ''), reason: ''}} ELSE null END) AS course_relations,
           collect(DISTINCT sem.name) AS seminars,
           score
    ORDER BY score DESC, syllabus_id ASC
    LIMIT 20
    """

    rrf_scores: dict[str, float] = defaultdict(float)
    row_by_sid: dict[str, dict[str, Any]] = {}

    async with driver.session() as session:
        vres = await session.run(vec_cypher, qvec=qvec, years=years, sems=sems, sched=sched_filter)
        vrows = await vres.data()
        for rank, r in enumerate(vrows, start=1):
            sid = str(r["syllabus_id"])
            rrf_scores[sid] += 1.0 / (60 + rank)
            row_by_sid.setdefault(sid, r)

        if ft_term:
            try:
                fres = await session.run(ft_cypher, ft=ft_term, years=years, sems=sems, sched=sched_filter)
                frows = await fres.data()
                for rank, r in enumerate(frows, start=1):
                    sid = str(r["syllabus_id"])
                    rrf_scores[sid] += 1.0 / (60 + rank)
                    row_by_sid.setdefault(sid, r)
            except Exception:
                pass

        # Anchor or top vector seed Graph expansion (SIMILAR_TO & CourseGroup PREREQUISITE_FOR / siblings)
        seed_sids = [str(r["syllabus_id"]) for r in vrows[:5]]
        graph_cypher = """
        UNWIND $seed_sids AS sid
        MATCH (s:Course {syllabus_id: sid})
        OPTIONAL MATCH (s)-[:SIMILAR_TO]->(sim:Course)
        OPTIONAL MATCH (s)-[:BELONGS_TO_GROUP]->(sg:CourseGroup)
        OPTIONAL MATCH (sg)<-[:BELONGS_TO_GROUP]-(sib:Course)
        OPTIONAL MATCH (pg:CourseGroup)-[:PREREQUISITE_FOR*1..2]->(sg)<-[:BELONGS_TO_GROUP]-(_)
        OPTIONAL MATCH (pg)<-[:BELONGS_TO_GROUP]-(pre:Course)
        OPTIONAL MATCH (s)-[:INSTANCE_OF]->(:Subject)-[:REQUIRES_PREREQUISITE]->(:Subject)<-[:INSTANCE_OF]-(dp:Course)
        OPTIONAL MATCH (s)-[:REQUIRES_PREREQUISITE]->(dp_dir:Course)
        OPTIONAL MATCH (s)-[:PART_OF_SEMINAR]->(:Seminar)<-[:PART_OF_SEMINAR]-(sem_sib:Course)
        WITH collect(DISTINCT sim) + collect(DISTINCT sib) + collect(DISTINCT pre) + collect(DISTINCT dp) + collect(DISTINCT dp_dir) + collect(DISTINCT sem_sib) AS cands
        UNWIND cands AS c
        WITH DISTINCT c WHERE c IS NOT NULL
          AND (size($years) = 0 OR c.year_range IN $years)
          AND (size($sems) = 0 OR c.semester IN $sems)
          AND ($sched = '' OR coalesce(c.term_schedule, '') CONTAINS $sched)
        OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup)
        OPTIONAL MATCH (c)-[:INSTANCE_OF]->(sub:Subject)-[rp:REQUIRES_PREREQUISITE|RECOMMENDS_PREREQUISITE|COREQUISITE_OR_SERIES|INCOMPATIBLE_WITH]->(psub:Subject)
        OPTIONAL MATCH (c)-[rp_dir:REQUIRES_PREREQUISITE]->(pc:Course)
        OPTIONAL MATCH (c)-[:PART_OF_SEMINAR]->(sem:Seminar)
        RETURN c.syllabus_id AS syllabus_id, c.course_code AS course_code, c.name AS title,
               c.class_name AS class_name, c.year_range AS year_range, c.semester AS semester,
               c.term_schedule AS term_schedule, c.credits AS credits, c.description AS description,
               c.delivery_mode AS delivery_mode, c.registration_method AS registration_method,
               collect(DISTINCT g.label) AS groups,
               [] AS prereq_groups,
               collect(DISTINCT CASE WHEN type(rp) = 'REQUIRES_PREREQUISITE' THEN psub.name WHEN rp_dir IS NOT NULL THEN pc.name ELSE null END) AS direct_prereqs,
               collect(DISTINCT CASE WHEN psub IS NOT NULL THEN {type: type(rp), target: psub.name, evidence: coalesce(rp.evidence, ''), reason: coalesce(rp.reason, '')} WHEN pc IS NOT NULL THEN {type: type(rp_dir), target: pc.name, evidence: coalesce(rp_dir.rule, ''), reason: ''} ELSE null END) AS course_relations,
               collect(DISTINCT sem.name) AS seminars
        LIMIT 30
        """
        if seed_sids:
            gres = await session.run(graph_cypher, seed_sids=seed_sids, years=years, sems=sems, sched=sched_filter)
            for rank, r in enumerate(await gres.data(), start=1):
                sid = str(r["syllabus_id"])
                rrf_scores[sid] += 0.8 / (60 + rank)
                row_by_sid.setdefault(sid, r)

        if anchor_course_name:
            acypher = """
            MATCH (a:Course) WHERE a.name CONTAINS $aname
            OPTIONAL MATCH (a)-[:REQUIRES_PREREQUISITE*1..2]->(dp:Course)
            OPTIONAL MATCH (a)-[:BELONGS_TO_GROUP]->(ag:CourseGroup)<-[:PREREQUISITE_FOR*1..2]-(pg:CourseGroup)<-[:BELONGS_TO_GROUP]-(gp:Course)
            WITH collect(DISTINCT dp) + collect(DISTINCT gp) AS cands
            UNWIND cands AS c
            WITH DISTINCT c WHERE c IS NOT NULL
            OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup)
            RETURN c.syllabus_id AS syllabus_id, c.course_code AS course_code, c.name AS title,
                   c.class_name AS class_name, c.year_range AS year_range, c.semester AS semester,
                   c.term_schedule AS term_schedule, c.credits AS credits, c.description AS description,
                   collect(DISTINCT g.label) AS groups,
                   [] AS prereq_groups,
                   [] AS direct_prereqs
            LIMIT 25
            """
            ares = await session.run(acypher, aname=anchor_course_name.strip())
            for rank, r in enumerate(await ares.data(), start=1):
                sid = str(r["syllabus_id"])
                rrf_scores[sid] += 1.2 / (60 + rank)
                row_by_sid.setdefault(sid, r)

    ranked_sids = sorted(rrf_scores, key=lambda s: (-rrf_scores[s], s))[:safe_k]
    merged_rows = [{**row_by_sid[sid], "score": rrf_scores[sid]} for sid in ranked_sids]
    return SearchToolResult(method="hybrid_graphrag", hits=_rows_to_hits(merged_rows, limit=safe_k)).model_dump()


_COMMON_CORE_PROMPT = """\
あなたは大学の履修選択を支援する「履修アドバイザーAI（Course Navigator）」です。
対象は関西大学（主に環境都市工学部 2026 年度、1,029 科目）のシラバス・履修系統図です。

## 回答・出典ルール
1. **ハルシネーション厳禁**: ツールで実際に確認できた科目 (`syllabus_id`) と関係性だけを書くこと。
2. **詳細確認**: 回答に挙げる候補科目は、最終的に `get_course_details(syllabus_ids=[...])` で確定情報（担当教員名・学期・曜限・単位数・概要）を確認すること（職位は付けない）。
3. **引用コード**: 回答文では `科目名 [syllabus_id]`（例: `物理化学１ [162246]`）形式で挙げ、言及した全ての `syllabus_id` を漏れなく `cited_codes` に含めること。`course_code` や `group_id` は入れないこと。
4. **未提供情報**: 卒業要件・必修判定のデータはこの設定では参照せず、主観的評判（「楽単」等）も述べないこと。
5. **プランの微修正**: 「## 今のプラン」が無い場合は `add` と `remove` を空にすること。
6. **選抜制ゼミ科目の扱い**: `基礎セミナー`・`入門演習`・`応用演習`・`卒業研究`（`:Seminar` 紐付き科目）は選抜・配属制の特殊科目であるため、学生から明示的にゼミ・卒業研究について尋ねられた場合を除き、通常の興味・分野別の講義相談では一般講義を優先推薦しゼミ科目は推薦候補に含めないこと。
"""

_GRAPH_SCHEMA_PROMPT = """\
## 利用可能な検索手順（Neo4j 公式 MCP: Pure Graph）
- `read-cypher` / `get-schema` を使って Neo4j を探索してください（ベクトル検索ツールはありません）。
- 主なノードとプロパティ（Cypher の波括弧ではなく各ノードのプロパティとして参照）:
  - `:Course`（開講クラス単位）: `course_uuid`, `course_key`, `syllabus_id`, `university_code`, `academic_year`, `course_code`, `name`, `title`, `subtitle`, `description`, `objectives`, `credits`, `year_range`, `class_name`, `semester`, `term_schedule`, `delivery_mode`, `registration_method`, `teaching_type`
  - `:Subject`（論理科目マスタ単位）: `subject_key`, `name`, `normalized_name`, `university_code`, `academic_year`, `credits`, `req_type`
  - `:Seminar`（教員ごとのゼミ・研究室縦断グループ単位）: `seminar_key`, `name`（例: `小林 透ゼミ`）, `instructor_name`, `university_code`, `academic_year`, `stages`
  - `:CourseGroup`: `group_id`, `label`, `academic_year`
  - `:Faculty`: `name` / `:Department`: `code` / `:Professor`: `name`
- 主なエッジ: `(:Course)-[:INSTANCE_OF]->(:Subject)`, `(:Subject)-[:REQUIRES_PREREQUISITE|RECOMMENDS_PREREQUISITE|COREQUISITE_OR_SERIES|INCOMPATIBLE_WITH]->(:Subject)`（`rel.evidence` がシラバス/要項の一次原文、`rel.reason` が解釈理由）, `(:Course)-[:PART_OF_SEMINAR]->(:Seminar)`（`r.stage` で演習段階を保持）, `(:Seminar)-[:LED_BY]->(:Professor)`, `(:Course)-[:BELONGS_TO_GROUP]->(:CourseGroup)`, `(:CourseGroup)-[:PREREQUISITE_FOR]->(:CourseGroup)`, `(:Course)-[:OFFERED_BY]->(:Faculty)`, `(:Course)-[:TAUGHT_BY]->(:Professor)`。
- キーワードや属性で候補クラス `:Course` を絞り込み、前提関係は `(:Course)-[:INSTANCE_OF]->(:Subject)-[...]->(:Subject)` で辿り、別クラス（曜限変更）は `(s:Subject)<-[:INSTANCE_OF]-(alt:Course)` で取得してください。「〇〇ゼミ」の1〜4年次横断検索には `(:Seminar {name: ...})<-[:PART_OF_SEMINAR]-(c:Course)` または `(:Seminar)-[:LED_BY]->(:Professor)` を参照してください。回答の根拠には `rel.evidence`（一次原文）を優先引用してください。
"""

_VECTOR_ONLY_PROMPT = """\
## 利用可能な検索手順（Pure Vector 検索）
- `search_vector(query=..., top_k=15)` を用いて意味類似検索を行ってください（Cypher クエリツールはありません）。
- 得られた `syllabus_id` を `get_course_details` で確認し、学生の条件（年次・学期・曜限・既修得除外）に合うものを厳選して回答してください。
"""

_VECTOR_META_PROMPT = """\
## 利用可能な検索手順（Vector + Metadata 検索）
- `search_vector_meta(query=..., target_year=..., target_semester=..., term_schedule_contains=..., faculty_name=..., top_k=15)` を用いて検索してください。
- 質問中に年次（例: `２年次`）、学期（`春` / `秋`）、曜限（`火1` / `水2` 等）、学部指定がある場合は必ず引数へ渡して絞り込んでください。
"""

_HYBRID_GRAPHRAG_PROMPT = """\
## 利用可能な検索手順（Hybrid GraphRAG MCP: Hybrid Tool + 公式 read-cypher）
- まず `search_hybrid(query=..., target_year=..., target_semester=..., term_schedule_contains=..., anchor_course_name=..., top_k=15)` で意味・キーワード・系統図統合候補を取得してください。
- さらに正確な前提チェーン（`PREREQUISITE_FOR*1..3`, `REQUIRES_PREREQUISITE`）や同一科目名・別クラスの全容確認が必要な場合は、公式 MCP の `read-cypher` を使ってグラフを直接追跡・裏取りしてください。
"""


def build_exp_a_agent(
    condition: ExpACondition,
    *,
    model: str,
    temperature: float,
    mcp_toolset: Any | None = None,
    core_prompt: str | None = None,
) -> Any:
    """実験 A の 4 条件それぞれに対応する LlmAgent を直交構築する。"""
    base_core = core_prompt if core_prompt is not None else _COMMON_CORE_PROMPT
    if condition == "A1_pure_graph_mcp":
        return build_mcp_agent(
            model=model,
            temperature=temperature,
            instruction=base_core + "\n" + _GRAPH_SCHEMA_PROMPT,
            enable_mcp=True,
            toolset=mcp_toolset,
            extra_tools=[courses_tools.get_course_details],
            output_schema=PlanAnswerPayload,
        )
    if condition == "A2_pure_vector_tool":
        return build_mcp_agent(
            model=model,
            temperature=temperature,
            instruction=base_core + "\n" + _VECTOR_ONLY_PROMPT,
            enable_mcp=False,
            extra_tools=[search_vector, courses_tools.get_course_details],
            output_schema=PlanAnswerPayload,
        )
    if condition == "A3_vector_metadata_tool":
        return build_mcp_agent(
            model=model,
            temperature=temperature,
            instruction=base_core + "\n" + _VECTOR_META_PROMPT,
            enable_mcp=False,
            extra_tools=[search_vector_meta, courses_tools.get_course_details],
            output_schema=PlanAnswerPayload,
        )
    if condition == "A4_hybrid_graphrag_mcp":
        return build_mcp_agent(
            model=model,
            temperature=temperature,
            instruction=base_core + "\n" + _HYBRID_GRAPHRAG_PROMPT,
            enable_mcp=True,
            toolset=mcp_toolset,
            extra_tools=[search_hybrid, courses_tools.get_course_details],
            output_schema=PlanAnswerPayload,
        )
    raise ValueError(f"Unknown Exp A condition: {condition}")
