"""関西大学 1,029 科目の統一 Embedding 生成および両実験 DB 同期投入 CLI。

cn-eval-pgvector の courses テーブルからシラバス本文を読み取り、
gemini-embedding-001（768 次元、L2 正規化）で一括生成した完全に同一のベクトルを
cn-eval-pgvector（HNSW）および cn-eval-neo4j（Vector Index + SIMILAR_TO + Fulltext）へ投入する。
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import time
from pathlib import Path
from typing import Any

import asyncpg
from neo4j import AsyncGraphDatabase

from eval.embeddings import l2_normalize, vector_literal
from eval.kansai_corpus import (
    EXPECTED_COURSE_COUNT,
    build_course_embedding_text,
    canonical_sha256,
    load_eval_db_config,
    verify_corpus_parity,
)
from services.embedding import DEFAULT_DIMENSION, DEFAULT_EMBEDDING_MODEL, EmbeddingService

RESULTS_DIR = Path(__file__).resolve().parent / "results"
DEFAULT_MANIFEST = RESULTS_DIR / "kansai_embeddings_manifest.json"
DEFAULT_PARITY = RESULTS_DIR / "corpus_id_parity.json"

EMBEDDING_TABLE_DDL = f"""
CREATE TABLE IF NOT EXISTS eval_kansai_embeddings (
    syllabus_id VARCHAR(20) PRIMARY KEY REFERENCES courses(syllabus_id) ON DELETE CASCADE,
    course_code VARCHAR(20) NOT NULL,
    subject_name VARCHAR(255) NOT NULL,
    text_sha256 TEXT NOT NULL,
    model TEXT NOT NULL,
    dims INTEGER NOT NULL,
    raw_norm DOUBLE PRECISION NOT NULL,
    embedding vector({DEFAULT_DIMENSION}) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
"""

HNSW_INDEX_DDL = """
CREATE INDEX IF NOT EXISTS idx_eval_kansai_embeddings_hnsw
ON eval_kansai_embeddings
USING hnsw (embedding vector_cosine_ops)
WITH (m = 16, ef_construction = 64);
"""

QUERY_EMBEDDING_TABLE_DDL = f"""
CREATE TABLE IF NOT EXISTS eval_kansai_query_embeddings (
    question_id TEXT PRIMARY KEY,
    text_sha256 TEXT NOT NULL,
    model TEXT NOT NULL,
    dims INTEGER NOT NULL,
    raw_norm DOUBLE PRECISION NOT NULL,
    latency_ms INTEGER NOT NULL,
    embedding vector({DEFAULT_DIMENSION}) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
"""

NEO4J_VECTOR_INDEX_CYPHER = f"""
CREATE VECTOR INDEX course_embedding_index IF NOT EXISTS
FOR (c:Course) ON (c.embedding)
OPTIONS {{
  indexConfig: {{
    `vector.dimensions`: {DEFAULT_DIMENSION},
    `vector.similarity_function`: 'cosine'
  }}
}}
"""

NEO4J_FULLTEXT_INDEX_CYPHER = """
CREATE FULLTEXT INDEX eval_kansai_fulltext IF NOT EXISTS
FOR (n:Course|CourseGroup) ON EACH [n.title, n.name, n.label]
OPTIONS {
  indexConfig: {
    `fulltext.analyzer`: 'cjk'
  }
}
"""


def _vec_sha256(vec: list[float]) -> str:
    return hashlib.sha256(json.dumps(vec, separators=(",", ":")).encode("utf-8")).hexdigest()


async def _compute_similar_pairs_via_pg(
    pg: asyncpg.Connection,
    *,
    threshold: float = 0.70,
    top_k: int = 5,
    model_name: str = DEFAULT_EMBEDDING_MODEL,
) -> list[dict[str, Any]]:
    async with pg.transaction():
        await pg.execute("SET LOCAL enable_indexscan = off;")
        rows = await pg.fetch(
            """
            SELECT a.syllabus_id AS source_id,
                   sub.target_id,
                   sub.score
            FROM eval_kansai_embeddings a
            CROSS JOIN LATERAL (
                SELECT b.syllabus_id AS target_id,
                       round((1 - (a.embedding <=> b.embedding))::numeric, 4)::float8 AS score
                FROM eval_kansai_embeddings b
                WHERE b.syllabus_id <> a.syllabus_id
                ORDER BY a.embedding <=> b.embedding ASC
                LIMIT $1
            ) sub
            WHERE sub.score >= $2
            """,
            top_k,
            threshold,
        )
    return [
        {
            "source_id": str(r["source_id"]),
            "target_id": str(r["target_id"]),
            "score": float(r["score"]),
            "model": model_name,
        }
        for r in rows
    ]


async def _wait_for_neo4j_indexes(driver: Any, index_names: tuple[str, ...]) -> None:
    async with driver.session() as session:
        for _ in range(30):
            res = await session.run(
                "SHOW INDEXES YIELD name, state WHERE name IN $names RETURN name, state",
                names=list(index_names),
            )
            rows = await res.data()
            states = {r["name"]: r["state"] for r in rows}
            if all(states.get(name) == "ONLINE" for name in index_names):
                return
            await asyncio.sleep(0.5)
    raise RuntimeError(f"Neo4j インデックスが ONLINE になりません: {index_names}")


async def run_load(batch_size: int = 50, force_regenerate: bool = False) -> None:
    cfg = load_eval_db_config()
    pg = await asyncpg.connect(
        host=cfg.pg_host,
        port=cfg.pg_port,
        user=cfg.pg_user,
        password=cfg.pg_password,
        database=cfg.pg_name,
    )
    neo = AsyncGraphDatabase.driver(cfg.neo4j_uri, auth=(cfg.neo4j_user, cfg.neo4j_password))

    try:
        # 1. 母集団一致検証
        parity = await verify_corpus_parity(pg, neo)
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        DEFAULT_PARITY.write_text(json.dumps(parity, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if not parity["is_valid"]:
            raise RuntimeError(f"母集団整合性エラー: {parity}")
        print(f"[OK] 母集団一致検証: pg={parity['pg_count']}, neo={parity['neo_count']}, jaccard={parity['jaccard']}")

        # 2. コース本文取得
        rows = await pg.fetch(
            """
            SELECT syllabus_id, course_code, subject_name, subtitle, description, objectives, schedule_sessions
            FROM courses
            ORDER BY syllabus_id ASC
            """
        )
        if len(rows) != EXPECTED_COURSE_COUNT:
            raise RuntimeError(f"Expected {EXPECTED_COURSE_COUNT} courses, got {len(rows)}")

        await pg.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        await pg.execute(EMBEDDING_TABLE_DDL)
        await pg.execute(QUERY_EMBEDDING_TABLE_DDL)

        existing_cnt = await pg.fetchval("SELECT count(*) FROM eval_kansai_embeddings")
        if existing_cnt == EXPECTED_COURSE_COUNT and not force_regenerate:
            print("[INFO] eval_kansai_embeddings は既に 1,029 件存在します。既存ベクトルを再利用して Neo4j と同期します。")
            existing_rows = await pg.fetch(
                "SELECT syllabus_id, course_code, subject_name, text_sha256, raw_norm, embedding::text AS vec_text "
                "FROM eval_kansai_embeddings ORDER BY syllabus_id ASC"
            )
            items = [
                {
                    "syllabus_id": str(r["syllabus_id"]),
                    "course_code": str(r["course_code"]),
                    "subject_name": str(r["subject_name"]),
                    "text_sha256": str(r["text_sha256"]),
                    "raw_norm": float(r["raw_norm"]),
                    "embedding": json.loads(r["vec_text"]),
                }
                for r in existing_rows
            ]
        else:
            print(f"[INFO] {DEFAULT_EMBEDDING_MODEL} ({DEFAULT_DIMENSION}d) で {len(rows)} 件の Embedding を生成中...")
            service = EmbeddingService(model=DEFAULT_EMBEDDING_MODEL, dimension=DEFAULT_DIMENSION)
            items = []
            t0 = time.perf_counter()
            for start in range(0, len(rows), batch_size):
                chunk = rows[start : start + batch_size]
                texts = [build_course_embedding_text(dict(r)) for r in chunk]
                raw_vecs = await service.get_embeddings(texts)
                for row, text, raw_vec in zip(chunk, texts, raw_vecs, strict=True):
                    norm_vec, raw_norm = l2_normalize(raw_vec)
                    items.append(
                        {
                            "syllabus_id": str(row["syllabus_id"]),
                            "course_code": str(row["course_code"]),
                            "subject_name": str(row["subject_name"]),
                            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                            "raw_norm": raw_norm,
                            "embedding": norm_vec,
                        }
                    )
                print(f"  Generated {len(items)} / {len(rows)}")
            print(f"[OK] Embedding 生成完了 ({time.perf_counter() - t0:.2f}s)")

            # PostgreSQL へ投入
            async with pg.transaction():
                await pg.execute("TRUNCATE TABLE eval_kansai_embeddings;")
                records = [
                    (
                        item["syllabus_id"],
                        item["course_code"],
                        item["subject_name"],
                        item["text_sha256"],
                        DEFAULT_EMBEDDING_MODEL,
                        DEFAULT_DIMENSION,
                        item["raw_norm"],
                        vector_literal(item["embedding"]),
                    )
                    for item in items
                ]
                await pg.executemany(
                    """
                    INSERT INTO eval_kansai_embeddings
                        (syllabus_id, course_code, subject_name, text_sha256, model, dims, raw_norm, embedding)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8::vector)
                    """,
                    records,
                )

        # HNSW インデックス構築
        await pg.execute(HNSW_INDEX_DDL)
        await pg.execute("ANALYZE eval_kansai_embeddings;")
        print("[OK] cn-eval-pgvector: eval_kansai_embeddings & HNSW index 構築完了")

        # Neo4j へ完全同一ベクトル投入 & インデックス・SIMILAR_TO 構築
        async with neo.session() as session:
            for start in range(0, len(items), 300):
                batch = [
                    {"syllabus_id": it["syllabus_id"], "embedding": it["embedding"]}
                    for it in items[start : start + 300]
                ]
                res = await session.run(
                    """
                    UNWIND $batch AS item
                    MATCH (c:Course {syllabus_id: item.syllabus_id})
                    SET c.embedding = item.embedding
                    RETURN count(c) AS updated
                    """,
                    batch=batch,
                )
                await res.consume()

            # SIMILAR_TO を統一ベクトル基準で再構築
            await (await session.run("MATCH ()-[r:SIMILAR_TO]->() DELETE r")).consume()
            pairs = await _compute_similar_pairs_via_pg(
                pg, threshold=0.70, top_k=5, model_name=DEFAULT_EMBEDDING_MODEL
            )
            for start in range(0, len(pairs), 500):
                await (
                    await session.run(
                        """
                        UNWIND $pairs AS p
                        MATCH (a:Course {syllabus_id: p.source_id})
                        MATCH (b:Course {syllabus_id: p.target_id})
                        MERGE (a)-[r:SIMILAR_TO]->(b)
                        SET r.score = p.score, r.model = p.model
                        """,
                        pairs=pairs[start : start + 500],
                    )
                ).consume()

            await (await session.run(NEO4J_VECTOR_INDEX_CYPHER)).consume()
            await (await session.run(NEO4J_FULLTEXT_INDEX_CYPHER)).consume()

        await _wait_for_neo4j_indexes(neo, ("course_embedding_index", "eval_kansai_fulltext"))
        print(f"[OK] cn-eval-neo4j: Course.embedding (1029), SIMILAR_TO ({len(pairs)} edges), Vector & Fulltext index ONLINE")

        # 同期マニフェスト出力（PG と Neo4j のベクトル SHA-256 完全一致確認）
        async with neo.session() as session:
            neo_vecs = await (
                await session.run("MATCH (c:Course) RETURN c.syllabus_id AS id, c.embedding AS emb ORDER BY id")
            ).data()
        neo_sha_map = {str(r["id"]): _vec_sha256([float(x) for x in r["emb"]]) for r in neo_vecs}
        pg_sha_map = {it["syllabus_id"]: _vec_sha256([float(x) for x in it["embedding"]]) for it in items}
        mismatches = [k for k in pg_sha_map if pg_sha_map[k] != neo_sha_map.get(k)]
        if mismatches:
            raise RuntimeError(f"PG と Neo4j で埋め込みベクトル不一致: {mismatches[:5]}")

        manifest = {
            "model": DEFAULT_EMBEDDING_MODEL,
            "dimensions": DEFAULT_DIMENSION,
            "count": len(items),
            "similar_to_edges": len(pairs),
            "hnsw_params": {"m": 16, "ef_construction": 64},
            "pg_neo4j_vector_mismatches": 0,
            "corpus_vectors_sha256": canonical_sha256(pg_sha_map),
            "raw_norm_min": min(it["raw_norm"] for it in items),
            "raw_norm_max": max(it["raw_norm"] for it in items),
        }
        DEFAULT_MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[OK] マニフェスト保存: {DEFAULT_MANIFEST} (SHA-256={manifest['corpus_vectors_sha256'][:16]}...)")
    finally:
        await pg.close()
        await neo.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Load unified Kansai embeddings to eval DBs.")
    parser.add_argument("--batch-size", type=int, default=50)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    asyncio.run(run_load(batch_size=args.batch_size, force_regenerate=args.force))


if __name__ == "__main__":
    main()
