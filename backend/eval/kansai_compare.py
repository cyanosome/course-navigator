"""第2弾実験（関西大学 1,029 科目）再現検証ハーネス: query 埋め込み・HNSW 検証・5手法×24問×5反復実行。"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import asyncpg
from google import genai
from google.genai import types
from neo4j import AsyncGraphDatabase

from eval.kansai_corpus import (
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL,
    EVAL_QUERY_EMBEDDING_TABLE,
    l2_normalize,
    vector_literal,
)
from eval.kansai_metrics import (
    CONDITIONS,
    KansaiQuerySpec,
    KansaiScore,
    csr_at_k,
    forbidden_at_k,
    mean_defined,
    ndcg_at_k,
    ppc_at_k,
    pvr_at_k,
    recall_at_k,
)
from eval.kansai_retrievers import (
    RETRIEVER_REGISTRY,
    KansaiBackends,
    QueryCounter,
    retrieve_c1_pg_pure_vector,
)
from eval.load_kansai_eval_db import _eval_neo4j_cfg, _eval_pg_dsn

EVAL_DIR = Path(__file__).resolve().parent
DEFAULT_SPECS = EVAL_DIR / "specs" / "kansai_query_specs.json"
RESULTS_DIR = EVAL_DIR / "results"
ENV_HOST_PATH = Path("/backend_app/.env.host")


def _load_gemini_key() -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip().strip("'\"")
    if key and key != "gemini":
        return key
    if ENV_HOST_PATH.exists():
        for line in ENV_HOST_PATH.read_text("utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line.startswith("GEMINI_API_KEY="):
                val = line.split("=", 1)[1].strip().strip("'\"")
                if val:
                    return val
    raise RuntimeError("GEMINI_API_KEY not found in env or /backend_app/.env.host")


def load_specs(path: Path = DEFAULT_SPECS) -> list[KansaiQuerySpec]:
    return [KansaiQuerySpec.model_validate(item) for item in json.loads(path.read_text("utf-8"))]


async def embed_queries(specs: list[KansaiQuerySpec]) -> dict[str, Any]:
    conn = await asyncpg.connect(_eval_pg_dsn())
    try:
        existing = await conn.fetch(
            f"SELECT question_id, text_sha256, embedding::text AS vec FROM {EVAL_QUERY_EMBEDDING_TABLE}"
        )
        by_qid = {r["question_id"]: r for r in existing}
        to_embed: list[KansaiQuerySpec] = []
        for sp in specs:
            t_sha = hashlib.sha256(sp.question.encode("utf-8")).hexdigest()
            row = by_qid.get(sp.question_id)
            if row is None or row["text_sha256"] != t_sha:
                to_embed.append(sp)

        if to_embed:
            client = genai.Client(api_key=_load_gemini_key())
            texts = [sp.question for sp in to_embed]
            contents = [types.Content(parts=[types.Part.from_text(text=t)]) for t in texts]
            cfg = types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMENSIONS)
            res = client.models.embed_content(model=EMBEDDING_MODEL, contents=contents, config=cfg)
            if not res.embeddings or len(res.embeddings) != len(to_embed):
                raise RuntimeError("Unexpected Gemini embedding response length")
            for sp, emb in zip(to_embed, res.embeddings):
                normed = l2_normalize(emb.values)
                t_sha = hashlib.sha256(sp.question.encode("utf-8")).hexdigest()
                await conn.execute(
                    f"""
                    INSERT INTO {EVAL_QUERY_EMBEDDING_TABLE} (question_id, text_sha256, model, dims, embedding)
                    VALUES ($1, $2, $3, $4, $5::vector)
                    ON CONFLICT (question_id) DO UPDATE SET
                        text_sha256 = EXCLUDED.text_sha256,
                        model = EXCLUDED.model,
                        dims = EXCLUDED.dims,
                        embedding = EXCLUDED.embedding
                    """,
                    sp.question_id,
                    t_sha,
                    EMBEDDING_MODEL,
                    EMBEDDING_DIMENSIONS,
                    vector_literal(normed),
                )
        return {"total": len(specs), "newly_embedded": len(to_embed), "cached": len(specs) - len(to_embed)}
    finally:
        await conn.close()


async def _load_query_vectors(pg_pool: asyncpg.Pool) -> dict[str, list[float]]:
    async with pg_pool.acquire() as conn:
        rows = await conn.fetch(
            f"SELECT question_id, embedding::text AS vec FROM {EVAL_QUERY_EMBEDDING_TABLE} ORDER BY question_id"
        )
    return {r["question_id"]: json.loads(r["vec"]) for r in rows}


async def _load_graph_context(driver: Any, pg_pool: asyncpg.Pool) -> dict[str, Any]:
    async with pg_pool.acquire() as conn:
        meta_rows = await conn.fetch(
            "SELECT DISTINCT ON (course_code) course_code, subject_name, year_range, semester FROM courses ORDER BY course_code, syllabus_id"
        )
    meta_by_code = {
        r["course_code"]: {
            "subject_name": r["subject_name"],
            "year_range": r["year_range"],
            "semester": r["semester"],
        }
        for r in meta_rows
    }
    async with driver.session() as session:
        gp_res = await session.run(
            "MATCH (p:CourseGroup)-[:PREREQUISITE_FOR]->(t:CourseGroup) RETURN t.group_id AS tgt, collect(DISTINCT p.group_id) AS parents"
        )
        group_prereq_groups = {r["tgt"]: r["parents"] for r in await gp_res.data()}

        gm_res = await session.run(
            "MATCH (c:Course)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN g.group_id AS gid, collect(DISTINCT c.course_code) AS codes"
        )
        group_members = {r["gid"]: r["codes"] for r in await gm_res.data()}

        cg_res = await session.run(
            "MATCH (c:Course)-[:BELONGS_TO_GROUP]->(g:CourseGroup) RETURN c.course_code AS code, collect(DISTINCT g.group_id) AS gids"
        )
        course_groups = {r["code"]: r["gids"] for r in await cg_res.data()}

        dp_res = await session.run(
            "MATCH (c:Course)-[:REQUIRES_PREREQUISITE]->(p:Course) RETURN c.course_code AS code, collect(DISTINCT p.course_code) AS prereqs"
        )
        direct_prereqs = {r["code"]: r["prereqs"] for r in await dp_res.data()}

    return {
        "meta_by_code": meta_by_code,
        "group_prereq_groups": group_prereq_groups,
        "group_members": group_members,
        "course_groups": course_groups,
        "direct_prereqs": direct_prereqs,
    }


async def _init_pg_conn(conn: asyncpg.Connection) -> None:
    await conn.execute("SET hnsw.ef_search = 40;")


async def check_hnsw(specs: list[KansaiQuerySpec], out_path: Path) -> dict[str, Any]:
    pg_pool = await asyncpg.create_pool(_eval_pg_dsn(), min_size=1, max_size=2, init=_init_pg_conn)
    uri, user, pwd = _eval_neo4j_cfg()
    driver = AsyncGraphDatabase.driver(uri, auth=(user, pwd))
    try:
        qvecs = await _load_query_vectors(pg_pool)
        backends = KansaiBackends(pg_pool=pg_pool, neo4j_driver=driver, query_vectors=qvecs)

        # Verify EXPLAIN both default and forced-index (enable_seqscan = off)
        async with pg_pool.acquire() as conn:
            sample_lit = vector_literal(qvecs[specs[0].question_id])
            explain_rows = await conn.fetch(
                "EXPLAIN SELECT syllabus_id FROM eval_kansai_embeddings ORDER BY embedding <=> $1::vector ASC LIMIT 80",
                sample_lit,
            )
            explain_lines = [r[0] for r in explain_rows]
            async with conn.transaction():
                await conn.execute("SET LOCAL enable_seqscan = off;")
                forced_rows = await conn.fetch(
                    "EXPLAIN SELECT syllabus_id FROM eval_kansai_embeddings ORDER BY embedding <=> $1::vector ASC LIMIT 20",
                    sample_lit,
                )
                forced_lines = [r[0] for r in forced_rows]

        per_q = []
        parities = []
        forced_parities = []
        for sp in specs:
            c1 = QueryCounter()
            c2 = QueryCounter()
            hnsw_res = await retrieve_c1_pg_pure_vector(sp, 10, backends, c1, exact_scan=False)
            exact_res = await retrieve_c1_pg_pure_vector(sp, 10, backends, c2, exact_scan=True)
            async with pg_pool.acquire() as conn:
                async with conn.transaction():
                    await conn.execute("SET LOCAL enable_seqscan = off;")
                    q_lit = vector_literal(qvecs[sp.question_id])
                    f_rows = await conn.fetch(
                        """
                        WITH nn AS (
                            SELECT e.syllabus_id, (1 - (e.embedding <=> $1::vector)) AS sim
                            FROM eval_kansai_embeddings e
                            ORDER BY e.embedding <=> $1::vector ASC
                            LIMIT 80
                        )
                        SELECT c.course_code AS code, MAX(nn.sim) AS score
                        FROM nn JOIN courses c ON c.syllabus_id = nn.syllabus_id
                        WHERE ($2::text IS NULL OR c.course_code <> $2)
                        GROUP BY c.course_code
                        ORDER BY score DESC, code ASC
                        LIMIT 10
                        """,
                        q_lit,
                        sp.anchor_code,
                    )
            h_codes = [x.code for x in hnsw_res]
            e_codes = [x.code for x in exact_res]
            f_codes = [r["code"] for r in f_rows]
            overlap = len(set(h_codes) & set(e_codes)) / len(set(e_codes)) if e_codes else 1.0
            f_overlap = len(set(f_codes) & set(e_codes)) / len(set(e_codes)) if e_codes else 1.0
            parities.append(overlap)
            forced_parities.append(f_overlap)
            per_q.append(
                {
                    "question_id": sp.question_id,
                    "overlap_at_10_default": overlap,
                    "overlap_at_10_forced_hnsw": f_overlap,
                    "hnsw_top5": f_codes[:5],
                    "exact_top5": e_codes[:5],
                }
            )
        summary = {
            "default_planner_recall_at_10": statistics.fmean(parities),
            "forced_hnsw_recall_at_10_vs_exact": statistics.fmean(forced_parities),
            "explain_default_uses_hnsw": any("idx_eval_kansai_embeddings_hnsw" in line for line in explain_lines),
            "explain_forced_uses_hnsw": any("idx_eval_kansai_embeddings_hnsw" in line for line in forced_lines),
            "explain_forced_plan": forced_lines,
            "per_question": per_q,
        }
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", "utf-8")
        return summary
    finally:
        await pg_pool.close()
        await driver.close()


async def run_benchmark(specs: list[KansaiQuerySpec], repeats: int = 5) -> dict[str, Any]:
    pg_pool = await asyncpg.create_pool(_eval_pg_dsn(), min_size=1, max_size=2, init=_init_pg_conn)
    uri, user, pwd = _eval_neo4j_cfg()
    driver = AsyncGraphDatabase.driver(uri, auth=(user, pwd))
    try:
        qvecs = await _load_query_vectors(pg_pool)
        ctx = await _load_graph_context(driver, pg_pool)
        backends = KansaiBackends(pg_pool=pg_pool, neo4j_driver=driver, query_vectors=qvecs)

        runs_path = RESULTS_DIR / "kansai_eval_runs.jsonl"
        runs_path.parent.mkdir(parents=True, exist_ok=True)
        records: list[dict[str, Any]] = []

        for cond in CONDITIONS:
            fn = RETRIEVER_REGISTRY[cond]
            # Warmup Neo4j / PG once before timing loop
            _ = await fn(specs[0], 10, backends, QueryCounter())
            for sp in specs:
                # 1 per-pair warmup (matches Report §6: "コールドスタート除外のウォームアップ 1 回後、5 回反復実行")
                _ = await fn(sp, 10, backends, QueryCounter())

                latencies: list[float] = []
                ranked_runs: list[list[str]] = []
                first_items = []
                n_queries = 0
                for rep in range(repeats):
                    cnt = QueryCounter()
                    t0 = time.perf_counter()
                    items = await fn(sp, 10, backends, cnt)
                    dt_ms = (time.perf_counter() - t0) * 1000.0
                    latencies.append(round(dt_ms, 3))
                    ranked_runs.append([it.code for it in items])
                    if rep == 0:
                        first_items = items
                        n_queries = cnt.total

                identical = all(r == ranked_runs[0] for r in ranked_runs)
                codes = ranked_runs[0]

                def score_k(k: int) -> dict[str, Any]:
                    return KansaiScore(
                        k=k,
                        returned=len(codes[:k]),
                        recall=recall_at_k(codes, sp.relevance_grades, k),
                        ndcg=ndcg_at_k(codes, sp.relevance_grades, k),
                        pvr=pvr_at_k(
                            codes,
                            group_prereq_groups=ctx["group_prereq_groups"],
                            course_groups=ctx["course_groups"],
                            group_members=ctx["group_members"],
                            direct_prereqs=ctx["direct_prereqs"],
                            taken_codes=sp.completed_codes,
                            k=k,
                        ),
                        ppc=ppc_at_k(codes, sp.required_prereqs, k) if sp.required_prereqs else None,
                        csr=csr_at_k(codes, ctx["meta_by_code"], sp.target_year, sp.target_semester, k),
                        forbidden_count=forbidden_at_k(codes, sp.forbidden_codes, k),
                    ).model_dump()

                rec = {
                    "condition": cond,
                    "question_id": sp.question_id,
                    "category": sp.category,
                    "anchor_code": sp.anchor_code,
                    "identical_across_repeats": identical,
                    "latencies_ms": latencies,
                    "latency_ms_median": round(statistics.median(latencies), 3),
                    "n_query": n_queries,
                    "ranked": [it.model_dump() for it in first_items],
                    "score_5": score_k(5),
                    "score_10": score_k(10),
                }
                records.append(rec)

        with runs_path.open("w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

        # Aggregate by category and overall Pareto
        cats = ["cat1_semantic", "cat2_metadata", "cat3_prereq", "cat4_substitution"]
        by_cat: dict[str, dict[str, Any]] = {}
        for cat in cats:
            by_cat[cat] = {}
            for cond in CONDITIONS:
                rows = [r for r in records if r["category"] == cat and r["condition"] == cond]
                by_cat[cat][cond] = {
                    "recall_5": mean_defined([r["score_5"]["recall"] for r in rows]),
                    "ndcg_5": mean_defined([r["score_5"]["ndcg"] for r in rows]),
                    "recall_10": mean_defined([r["score_10"]["recall"] for r in rows]),
                    "ndcg_10": mean_defined([r["score_10"]["ndcg"] for r in rows]),
                    "pvr_10": mean_defined([r["score_10"]["pvr"] for r in rows]),
                    "ppc_10": mean_defined([r["score_10"]["ppc"] for r in rows]),
                    "csr_10": mean_defined([r["score_10"]["csr"] for r in rows]),
                    "forbidden_10": sum(r["score_10"]["forbidden_count"] for r in rows),
                    "l_med_ms": statistics.median([r["latency_ms_median"] for r in rows]),
                    "n_query": statistics.fmean([r["n_query"] for r in rows]),
                }

        pareto: dict[str, Any] = {}
        for cond in CONDITIONS:
            rows = [r for r in records if r["condition"] == cond]
            pvr_mean = mean_defined([r["score_10"]["pvr"] for r in rows]) or 0.0
            pareto[cond] = {
                "prereq_satisfaction": 1.0 - pvr_mean,
                "ndcg_10": mean_defined([r["score_10"]["ndcg"] for r in rows]),
                "l_med_ms": statistics.median([r["latency_ms_median"] for r in rows]),
                "deterministic_all": all(r["identical_across_repeats"] for r in rows),
            }

        # Case checks for Q01, Q07, Q12, Q13, Q19
        def get_row(qid: str, cond: str) -> dict[str, Any]:
            return next(r for r in records if r["question_id"] == qid and r["condition"] == cond)

        cases = {
            "Q01": {cond: {"top10": [(x["code"], x["title"]) for x in get_row("Q01", cond)["ranked"]], "l_med_ms": get_row("Q01", cond)["latency_ms_median"], "ndcg5": get_row("Q01", cond)["score_5"]["ndcg"]} for cond in ("C1_pg_pure_vector", "C4_neo4j_vector_only", "C5_neo4j_hybrid_graphrag")},
            "Q13": {cond: {"top10": [(x["code"], x["title"]) for x in get_row("Q13", cond)["ranked"]], "pvr10": get_row("Q13", cond)["score_10"]["pvr"], "ndcg10": get_row("Q13", cond)["score_10"]["ndcg"], "ppc10": get_row("Q13", cond)["score_10"]["ppc"]} for cond in CONDITIONS},
            "Q19": {cond: {"top10": [(x["code"], x["title"]) for x in get_row("Q19", cond)["ranked"]], "forb10": get_row("Q19", cond)["score_10"]["forbidden_count"]} for cond in ("C1_pg_pure_vector", "C4_neo4j_vector_only", "C5_neo4j_hybrid_graphrag")},
        }

        summary = {
            "executed_at_utc": datetime.now(UTC).isoformat(),
            "total_pairs": len(records),
            "repeats": repeats,
            "all_deterministic": all(r["identical_across_repeats"] for r in records),
            "by_category": by_cat,
            "pareto": pareto,
            "spot_cases": cases,
        }
        (RESULTS_DIR / "kansai_eval_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", "utf-8"
        )
        return summary
    finally:
        await pg_pool.close()
        await driver.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["embed-queries", "check-hnsw", "retrieve", "all"])
    parser.add_argument("--specs", type=Path, default=DEFAULT_SPECS)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()

    specs = load_specs(args.specs)
    if args.action in ("embed-queries", "all"):
        res = asyncio.run(embed_queries(specs))
        print("embed-queries:", json.dumps(res, ensure_ascii=False))
    if args.action in ("check-hnsw", "all"):
        res = asyncio.run(check_hnsw(specs, RESULTS_DIR / "kansai_hnsw_validation.json"))
        print("check-hnsw:", json.dumps({
            "default_recall": res["default_planner_recall_at_10"],
            "forced_hnsw_recall": res["forced_hnsw_recall_at_10_vs_exact"],
            "default_uses_hnsw": res["explain_default_uses_hnsw"],
            "forced_uses_hnsw": res["explain_forced_uses_hnsw"],
        }, ensure_ascii=False))
    if args.action in ("retrieve", "all"):
        res = asyncio.run(run_benchmark(specs, repeats=args.repeats))
        print("retrieve done: total_pairs=", res["total_pairs"], "deterministic=", res["all_deterministic"])


if __name__ == "__main__":
    main()
