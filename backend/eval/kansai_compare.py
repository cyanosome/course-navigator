"""関西大学シラバス知識グラフ 5 手法比較実験ハーネス（prereg_kansai_eval.md 実装）。

使い方（backend コンテナ内 /backend_app）:
  uv run --no-sync python -m eval.kansai_compare check-parity
  uv run --no-sync python -m eval.kansai_compare embed-queries
  uv run --no-sync python -m eval.kansai_compare check-hnsw
  uv run --no-sync python -m eval.kansai_compare retrieve --git-sha "$(git rev-parse HEAD)" --git-status "$(git status --porcelain)"
  uv run --no-sync python -m eval.kansai_compare summarize
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import statistics
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import asyncpg
from neo4j import AsyncGraphDatabase

from eval import provenance
from eval.embeddings import l2_normalize, vector_literal
from eval.kansai_corpus import (
    load_eval_db_config,
    verify_corpus_parity,
)
from eval.kansai_metrics import iqr_ms, score_query_run
from eval.kansai_retrievers import CONDITION_IDS, REGISTRY, KansaiBackends, QueryCounter
from services.embedding import DEFAULT_DIMENSION, DEFAULT_EMBEDDING_MODEL, EmbeddingService

EVAL_DIR = Path(__file__).resolve().parent
SPECS_PATH = EVAL_DIR / "specs" / "kansai_query_specs.json"
RESULTS_DIR = EVAL_DIR / "results"
RUNS_JSONL = RESULTS_DIR / "kansai_eval_runs.jsonl"
MANIFEST_JSON = RESULTS_DIR / "kansai_eval_manifest.json"
HNSW_REPORT_JSON = RESULTS_DIR / "hnsw_validation.json"
SUMMARY_MD = RESULTS_DIR / "kansai_eval_summary.md"

REPEATS = 5
KS = (5, 10)
RETRIEVE_LIMIT = 10


def _ensure_clean_tree(git_status: str) -> list[str]:
    """未コミットの変更があれば実行を拒否する（eval/results/ の未追跡出力を除く）。"""
    dirty: list[str] = []
    allowed_untracked: list[str] = []
    for line in git_status.splitlines():
        if not line.strip():
            continue
        code = line[:2]
        path = line[3:].strip()
        if code == "??" and path.startswith("backend/eval/results/"):
            allowed_untracked.append(path)
        else:
            dirty.append(line)
    if dirty:
        raise RuntimeError("未コミットの変更があるため実験を中止します:\n" + "\n".join(dirty))
    return allowed_untracked


async def _load_course_meta_and_prereqs(
    pg: asyncpg.Connection, neo: Any
) -> tuple[dict[str, dict[str, Any]], dict[str, set[str]]]:
    """全科目のメタデータと、実グラフ上の 2 層前提関係マップ Prereq(course_code) を構築する。"""
    pg_rows = await pg.fetch(
        """
        SELECT c.syllabus_id, c.course_code, c.subject_name, c.year_range, c.semester,
               cr.requirement_type AS kind
        FROM courses c
        LEFT JOIN course_requirements cr ON cr.syllabus_id = c.syllabus_id
        ORDER BY c.syllabus_id
        """
    )
    meta_by_code: dict[str, dict[str, Any]] = {}
    for r in pg_rows:
        cc = str(r["course_code"])
        if cc not in meta_by_code:
            meta_by_code[cc] = {
                "course_code": cc,
                "subject_name": str(r["subject_name"]),
                "year_range": r["year_range"],
                "semester": r["semester"],
                "kind": r["kind"],
            }

    prereq_map: dict[str, set[str]] = defaultdict(set)
    async with neo.session() as session:
        # 1) 直接の科目間前提エッジ REQUIRES_PREREQUISITE
        res1 = await session.run(
            """
            MATCH (c:Course)-[:REQUIRES_PREREQUISITE]->(req:Course)
            RETURN DISTINCT c.course_code AS code, req.course_code AS req_code
            """
        )
        for r in await res1.data():
            if r["code"] and r["req_code"] and r["code"] != r["req_code"]:
                prereq_map[str(r["code"])].add(str(r["req_code"]))

        # 2) CourseGroup 間 PREREQUISITE_FOR（直前グループの履修済み科目集合）
        res2 = await session.run(
            """
            MATCH (c:Course)-[:BELONGS_TO_GROUP]->(tg:CourseGroup)<-[:PREREQUISITE_FOR]-(pg:CourseGroup)<-[:BELONGS_TO_GROUP]-(req:Course)
            RETURN DISTINCT c.course_code AS code, req.course_code AS req_code
            """
        )
        for r in await res2.data():
            if r["code"] and r["req_code"] and r["code"] != r["req_code"]:
                prereq_map[str(r["code"])].add(str(r["req_code"]))

    return meta_by_code, dict(prereq_map)


async def cmd_check_parity() -> None:
    cfg = load_eval_db_config()
    pg = await asyncpg.connect(
        host=cfg.pg_host, port=cfg.pg_port, user=cfg.pg_user, password=cfg.pg_password, database=cfg.pg_name
    )
    neo = AsyncGraphDatabase.driver(cfg.neo4j_uri, auth=(cfg.neo4j_user, cfg.neo4j_password))
    try:
        parity = await verify_corpus_parity(pg, neo)
        pg_emb_cnt = await pg.fetchval("SELECT count(*) FROM eval_kansai_embeddings")
        async with neo.session() as s:
            neo_emb_cnt = (
                await (await s.run("MATCH (c:Course) WHERE c.embedding IS NOT NULL RETURN count(c) AS cnt")).single()
            )["cnt"]
        out = {**parity, "pg_embedding_count": pg_emb_cnt, "neo_embedding_count": neo_emb_cnt}
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        (RESULTS_DIR / "corpus_id_parity.json").write_text(
            json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(json.dumps(out, indent=2, ensure_ascii=False))
        if not out["is_valid"] or pg_emb_cnt != 1029 or neo_emb_cnt != 1029:
            raise SystemExit(1)
    finally:
        await pg.close()
        await neo.close()


async def cmd_embed_queries() -> None:
    specs = json.loads(SPECS_PATH.read_text(encoding="utf-8"))
    cfg = load_eval_db_config()
    pg = await asyncpg.connect(
        host=cfg.pg_host, port=cfg.pg_port, user=cfg.pg_user, password=cfg.pg_password, database=cfg.pg_name
    )
    service = EmbeddingService(model=DEFAULT_EMBEDDING_MODEL, dimension=DEFAULT_DIMENSION)

    try:
        texts = [s["query_spec"]["embedding_text"] for s in specs]
        t0 = time.perf_counter()
        raw_vecs = await service.get_embeddings(texts)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)

        records = []
        for s, text, rv in zip(specs, texts, raw_vecs, strict=True):
            nv, raw_norm = l2_normalize(rv)
            records.append(
                (
                    s["question_id"],
                    hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    DEFAULT_EMBEDDING_MODEL,
                    DEFAULT_DIMENSION,
                    raw_norm,
                    elapsed_ms,
                    vector_literal(nv),
                )
            )
        async with pg.transaction():
            await pg.execute("TRUNCATE TABLE eval_kansai_query_embeddings;")
            await pg.executemany(
                """
                INSERT INTO eval_kansai_query_embeddings
                    (question_id, text_sha256, model, dims, raw_norm, latency_ms, embedding)
                VALUES ($1, $2, $3, $4, $5, $6, $7::vector)
                """,
                records,
            )
        print(f"[OK] {len(records)} 問のクエリ埋め込みを生成・保存 ({elapsed_ms} ms)")
    finally:
        await pg.close()


async def _load_query_vectors(pg: asyncpg.Connection) -> dict[str, list[float]]:
    rows = await pg.fetch("SELECT question_id, embedding::text AS vec FROM eval_kansai_query_embeddings")
    if len(rows) < 24:
        raise RuntimeError(f"eval_kansai_query_embeddings が不足しています ({len(rows)} 件)。先に embed-queries を実行してください。")
    return {str(r["question_id"]): json.loads(r["vec"]) for r in rows}


async def cmd_check_hnsw() -> None:
    specs = json.loads(SPECS_PATH.read_text(encoding="utf-8"))
    cfg = load_eval_db_config()
    pool = await asyncpg.create_pool(
        host=cfg.pg_host, port=cfg.pg_port, user=cfg.pg_user, password=cfg.pg_password, database=cfg.pg_name
    )
    neo = AsyncGraphDatabase.driver(cfg.neo4j_uri, auth=(cfg.neo4j_user, cfg.neo4j_password))

    try:
        async with pool.acquire() as conn:
            qvecs = await _load_query_vectors(conn)
            sample_q = vector_literal(next(iter(qvecs.values())))
            async with conn.transaction():
                await conn.execute("SET LOCAL hnsw.ef_search = 40;")
                hnsw_plan = [
                    r[0]
                    for r in await conn.fetch(
                        "EXPLAIN SELECT e.syllabus_id FROM eval_kansai_embeddings e ORDER BY e.embedding <=> $1::vector LIMIT 10",
                        sample_q,
                    )
                ]
            async with conn.transaction():
                await conn.execute("SET LOCAL enable_indexscan = off;")
                exact_plan = [
                    r[0]
                    for r in await conn.fetch(
                        "EXPLAIN SELECT e.syllabus_id FROM eval_kansai_embeddings e ORDER BY e.embedding <=> $1::vector LIMIT 10",
                        sample_q,
                    )
                ]

        hnsw_backends = KansaiBackends(pg_pool=pool, neo_driver=neo, query_vectors=qvecs, use_exact_pg=False)
        exact_backends = KansaiBackends(pg_pool=pool, neo_driver=neo, query_vectors=qvecs, use_exact_pg=True)
        retriever = REGISTRY["C1_pg_pure_vector"]

        recalls: list[float] = []
        per_query: list[dict[str, Any]] = []
        for s in specs:
            h_res = await retriever(s, 10, hnsw_backends, QueryCounter())
            e_res = await retriever(s, 10, exact_backends, QueryCounter())
            h_codes = [x.course_code for x in h_res]
            e_codes = [x.course_code for x in e_res]
            overlap = len(set(h_codes) & set(e_codes)) / max(1, len(e_codes))
            recalls.append(overlap)
            per_query.append(
                {
                    "question_id": s["question_id"],
                    "recall_at_10_match": overlap,
                    "order_exact_match": h_codes == e_codes,
                }
            )

        mean_match = sum(recalls) / len(recalls)
        report = {
            "mean_recall_at_10_match": round(mean_match, 4),
            "threshold": 0.98,
            "passed": mean_match >= 0.98,
            "hnsw_explain": hnsw_plan,
            "exact_explain": exact_plan,
            "per_query": per_query,
        }
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        HNSW_REPORT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[OK] HNSW vs Exact Recall@10 平均一致率 = {mean_match * 100:.2f}% (passed={report['passed']})")
        if not report["passed"]:
            raise SystemExit(1)
    finally:
        await pool.close()
        await neo.close()


async def cmd_retrieve(git_sha: str, git_status: str) -> None:
    untracked = _ensure_clean_tree(git_status)
    specs = json.loads(SPECS_PATH.read_text(encoding="utf-8"))
    cfg = load_eval_db_config()
    pool = await asyncpg.create_pool(
        host=cfg.pg_host, port=cfg.pg_port, user=cfg.pg_user, password=cfg.pg_password, database=cfg.pg_name
    )
    neo = AsyncGraphDatabase.driver(cfg.neo4j_uri, auth=(cfg.neo4j_user, cfg.neo4j_password))

    try:
        async with pool.acquire() as conn:
            qvecs = await _load_query_vectors(conn)
            meta_by_code, prereq_map = await _load_course_meta_and_prereqs(conn, neo)

        backends = KansaiBackends(pg_pool=pool, neo_driver=neo, query_vectors=qvecs, use_exact_pg=False)
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)

        records: list[dict[str, Any]] = []
        started_at = datetime.now(UTC).isoformat()

        for cond_id in CONDITION_IDS:
            retriever = REGISTRY[cond_id]
            for s in specs:
                qid = s["question_id"]
                # ウォームアップ 1 回（計測対象外）
                _ = await retriever(s, RETRIEVE_LIMIT, backends, QueryCounter())

                latencies_ms: list[float] = []
                first_codes: list[str] | None = None
                first_items: list[dict[str, Any]] = []
                last_counter = QueryCounter()

                for rep in range(REPEATS):
                    counter = QueryCounter()
                    t0 = time.perf_counter()
                    items = await retriever(s, RETRIEVE_LIMIT, backends, counter)
                    dt_ms = (time.perf_counter() - t0) * 1000.0
                    latencies_ms.append(dt_ms)
                    codes = [it.course_code for it in items]
                    if first_codes is None:
                        first_codes = codes
                        first_items = [it.model_dump() for it in items]
                        last_counter = counter
                    elif codes != first_codes:
                        raise RuntimeError(f"非決定的な順位変化を検出: {cond_id} / {qid} rep={rep}")

                gt = s["ground_truth"]
                taken_codes = set(s["persona"].get("taken_course_codes", []))
                metrics = score_query_run(
                    ranked_codes=first_codes or [],
                    expected_codes=gt["expected_codes"],
                    secondary_codes=gt.get("secondary_codes", []),
                    forbidden_codes=gt["forbidden_codes"],
                    prereq_closure_codes=gt.get("prereq_closure_codes", []),
                    taken_codes=taken_codes,
                    constraints=s["query_spec"].get("constraints"),
                    prereq_map=prereq_map,
                    course_meta_by_code=meta_by_code,
                    ks=KS,
                )
                records.append(
                    {
                        "condition": cond_id,
                        "question_id": qid,
                        "category": s["category"],
                        "metrics": metrics,
                        "latency_med_ms": round(statistics.median(latencies_ms), 3),
                        "latency_iqr_ms": round(iqr_ms(latencies_ms), 3),
                        "latencies_ms": [round(x, 3) for x in latencies_ms],
                        "db_queries_sql": last_counter.sql,
                        "db_queries_cypher": last_counter.cypher,
                        "db_queries_total": last_counter.total,
                        "ranked": first_items,
                    }
                )
            print(f"[OK] {cond_id}: {len(specs)} 問完了")

        with RUNS_JSONL.open("w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

        manifest = {
            "started_at": started_at,
            "finished_at": datetime.now(UTC).isoformat(),
            "git_sha": git_sha,
            "untracked_results_allowed": untracked,
            "provenance": provenance.source_fingerprint(EVAL_DIR.parent),
            "conditions": list(CONDITION_IDS),
            "questions": len(specs),
            "repeats": REPEATS,
            "total_records": len(records),
        }
        MANIFEST_JSON.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[OK] 全 {len(records)} レコードを保存: {RUNS_JSONL}")
    finally:
        await pool.close()
        await neo.close()


def _mean_ignore_none(values: list[float | None]) -> float | None:
    valid = [v for v in values if v is not None]
    return sum(valid) / len(valid) if valid else None


def _fmt(v: float | None, digits: int = 3) -> str:
    return "—" if v is None else f"{v:.{digits}f}"


def cmd_summarize() -> None:
    records = [json.loads(line) for line in RUNS_JSONL.read_text(encoding="utf-8").splitlines() if line.strip()]
    categories = [
        ("cat1_semantic_topic", "Cat 1: 意味・抽象テーマ探索"),
        ("cat2_metadata_constrained", "Cat 2: 属性制約付き探索"),
        ("cat3_prerequisite_sequence", "Cat 3: 前提条件・履修シーケンス"),
        ("cat4_curriculum_substitution", "Cat 4: カリキュラム補完・代替"),
    ]

    lines: list[str] = [
        "# 関西大学シラバス比較実験 集計サマリー",
        "",
        "> `prereg_kansai_eval.md §7` に従い、単一総合平均スコアを排し、カテゴリ別指標およびパレートフロンティア（$1 - \\text{PVR@10}$ vs $\\text{NDCG@10}$）として集計する。",
        "",
        "## 1. カテゴリ別・手法別 定量評価",
        "",
    ]

    by_cat_cond: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_cat_cond[(r["category"], r["condition"])].append(r)

    for cat_key, cat_title in categories:
        lines.extend(
            [
                f"### {cat_title}",
                "",
                "| 条件 | Recall@5 | NDCG@5 | Recall@10 | NDCG@10 | PVR@10 | PPC@10 | CSR@10 | Forbidden@10 | $L_{\\text{med}}$ (ms) | $N_{\\text{query}}$ |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
            ]
        )
        for cond in CONDITION_IDS:
            rows = by_cat_cond[(cat_key, cond)]
            r5 = _mean_ignore_none([x["metrics"]["recall@5"] for x in rows])
            n5 = _mean_ignore_none([x["metrics"]["ndcg@5"] for x in rows])
            r10 = _mean_ignore_none([x["metrics"]["recall@10"] for x in rows])
            n10 = _mean_ignore_none([x["metrics"]["ndcg@10"] for x in rows])
            pvr10 = _mean_ignore_none([x["metrics"]["pvr@10"] for x in rows])
            ppc10 = _mean_ignore_none([x["metrics"]["ppc@10"] for x in rows])
            csr10 = _mean_ignore_none([x["metrics"]["csr@10"] for x in rows])
            forb10 = sum(x["metrics"]["forbidden@10"] for x in rows)
            l_med = statistics.median([x["latency_med_ms"] for x in rows])
            n_q = sum(x["db_queries_total"] for x in rows) / len(rows)
            lines.append(
                f"| `{cond}` | {_fmt(r5)} | {_fmt(n5)} | {_fmt(r10)} | {_fmt(n10)} | "
                f"{_fmt(pvr10)} | {_fmt(ppc10)} | {_fmt(csr10)} | {forb10} | {l_med:.2f} | {n_q:.1f} |"
            )
        lines.append("")

    # 多軸パレートフロンティア（X: 1 - PVR@10, Y: NDCG@10）
    lines.extend(
        [
            "## 2. 多軸パレートフロンティア集計（全 24 問分布）",
            "",
            "| 条件 | 前提充足度 ($1 - \\text{PVR@10}$) | 意味適合度 (NDCG@10) | レイテンシ中央値 (ms) | 役割 |",
            "| :--- | :---: | :---: | :---: | :--- |",
        ]
    )
    by_cond: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_cond[r["condition"]].append(r)

    roles = {
        "C1_pg_pure_vector": "Vector ベースライン",
        "C2_pg_vector_metadata": "RDB 属性フィルタ対照群",
        "C3_neo4j_pure_graph": "Pure Graph ベースライン",
        "C4_neo4j_vector_only": "校正対照群 (Sanity Check)",
        "C5_neo4j_hybrid_graphrag": "提案 Hybrid GraphRAG",
    }
    for cond in CONDITION_IDS:
        rows = by_cond[cond]
        pvr10 = _mean_ignore_none([x["metrics"]["pvr@10"] for x in rows]) or 0.0
        n10 = _mean_ignore_none([x["metrics"]["ndcg@10"] for x in rows]) or 0.0
        l_med = statistics.median([x["latency_med_ms"] for x in rows])
        lines.append(f"| `{cond}` | {1.0 - pvr10:.3f} | {n10:.3f} | {l_med:.2f} | {roles[cond]} |")

    SUMMARY_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] サマリー出力完了: {SUMMARY_MD}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Kansai DB evaluation harness")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-parity")
    sub.add_parser("embed-queries")
    sub.add_parser("check-hnsw")
    ret = sub.add_parser("retrieve")
    ret.add_argument("--git-sha", required=True)
    ret.add_argument("--git-status", required=True)
    sub.add_parser("summarize")
    args = parser.parse_args()

    if args.cmd == "check-parity":
        asyncio.run(cmd_check_parity())
    elif args.cmd == "embed-queries":
        asyncio.run(cmd_embed_queries())
    elif args.cmd == "check-hnsw":
        asyncio.run(cmd_check_hnsw())
    elif args.cmd == "retrieve":
        asyncio.run(cmd_retrieve(args.git_sha, args.git_status))
    elif args.cmd == "summarize":
        cmd_summarize()


if __name__ == "__main__":
    main()
