"""Stage 2 (`cat2_4_gt`) Unified Pipeline CLI: Cat 2/3/4 + Sanity + Live DB Parity + Promote."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Any

from eval.experiments.komazawa_gms_2026.cat1_gt.pooling import render_blind_annotation_html
from eval.experiments.komazawa_gms_2026.cat1_gt.subject_catalog import (
    DEFAULT_KOMAZAWA_DIR,
    build_subject_catalog,
)
from eval.experiments.komazawa_gms_2026.cat2_4_gt.cat2_builder import build_cat2_specs
from eval.experiments.komazawa_gms_2026.cat2_4_gt.cat3_builder import (
    build_cat3_specs,
    render_cat3_implicit_prereq_audit_html,
)
from eval.experiments.komazawa_gms_2026.cat2_4_gt.cat4_builder import build_cat4_and_sanity_specs
from eval.experiments.komazawa_gms_2026.run_lineage import init_run_dir, promote_run, register_artifact

EXPERIMENT_DIR = Path(__file__).resolve().parent


async def _verify_cat2_live_db(cat2_specs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Execute every Cat 2 SQL & Cypher query against live eval Postgres & Neo4j and verify 100% parity."""
    import asyncpg
    from neo4j import AsyncGraphDatabase

    pg_dsn = os.getenv(
        "POSTGRES_DSN",
        "postgresql://eval:eval_password_only@cn-eval-pgvector:5432/coursenavigator_eval",
    )
    neo_uri = os.getenv("NEO4J_URI", "bolt://cn-eval-neo4j:7687")
    neo_user = os.getenv("NEO4J_USER", "neo4j")
    neo_pass = os.getenv("NEO4J_PASSWORD", "eval_password_only")

    conn = await asyncpg.connect(pg_dsn)
    driver = AsyncGraphDatabase.driver(neo_uri, auth=(neo_user, neo_pass))
    rows_report: list[dict[str, Any]] = []
    try:
        async with driver.session() as session:
            for sp in cat2_specs:
                qid = sp["question_id"]
                expected = sorted(sp["relevance_grades"].keys())
                sql_spec = sp["sql_verification"]
                cy_spec = sp["cypher_verification"]

                pg_rows = await conn.fetch(sql_spec["query"], *sql_spec["params"])
                sql_ids = sorted({str(r["syllabus_id"]) for r in pg_rows})

                cy_res = await session.run(cy_spec["query"], **cy_spec["params"])
                cy_rows = await cy_res.data()
                cypher_ids = sorted({str(r["syllabus_id"]) for r in cy_rows})

                parity = (sql_ids == cypher_ids == expected)
                rows_report.append(
                    {
                        "question_id": qid,
                        "expected_count": len(expected),
                        "sql_count": len(sql_ids),
                        "cypher_count": len(cypher_ids),
                        "parity_ok": parity,
                        "sql_only": sorted(set(sql_ids) - set(cypher_ids)),
                        "cypher_only": sorted(set(cypher_ids) - set(sql_ids)),
                    }
                )
    finally:
        await conn.close()
        await driver.close()
    return rows_report


def _render_parity_markdown(report_rows: list[dict[str, Any]]) -> str:
    passed = sum(1 for r in report_rows if r["parity_ok"])
    lines = [
        "# Cat 2 SQL / Cypher 2系統突合検証レポート",
        "",
        f"- 検証件数: **{len(report_rows)} 問**",
        f"- 完全一致（`SQL == Cypher == Offline`）: **{passed} / {len(report_rows)} 問**",
        "",
        "| Question ID | Offline | SQL | Cypher | Parity |",
        "| :--- | ---: | ---: | ---: | :---: |",
    ]
    for r in report_rows:
        mark = "OK" if r["parity_ok"] else f"DIFF (sql_only={r['sql_only']}, cy_only={r['cypher_only']})"
        lines.append(
            f"| `{r['question_id']}` | {r['expected_count']} | {r['sql_count']} | {r['cypher_count']} | {mark} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None, *, experiment_dir: Path = EXPERIMENT_DIR) -> None:
    parser = argparse.ArgumentParser(description="Stage 2 (cat2_4_gt) GT Builder & Parity Verifier.")
    parser.add_argument("--run-id", type=str, required=True, help="Run ID under runs/<run_id>/")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_KOMAZAWA_DIR)
    parser.add_argument("--cat3-overrides", type=Path, default=None)
    parser.add_argument("--cat4b-annotations", type=Path, default=None)
    parser.add_argument("--verify-live-db", action="store_true")
    parser.add_argument("--finalize", action="store_true")
    parser.add_argument("--promote", action="store_true")
    args = parser.parse_args(argv)

    run_dir = init_run_dir(experiment_dir, args.run_id)
    out_dir = run_dir / "outputs"
    rep_dir = run_dir / "reports"

    courses = json.loads((args.data_dir / "gms_specialized_courses_detail.json").read_text("utf-8"))
    graph = json.loads((args.data_dir / "curriculum_group_graph.json").read_text("utf-8"))
    reqs = json.loads((args.data_dir / "bulletin_gms_requirements.json").read_text("utf-8"))
    catalog = build_subject_catalog(args.data_dir)

    ov_path = args.cat3_overrides or (out_dir / "cat3_overrides.json")
    overrides = json.loads(ov_path.read_text("utf-8")) if ov_path.exists() else None
    ann_path = args.cat4b_annotations or (out_dir / "cat4b_annotations.json")
    cat4b_ann = json.loads(ann_path.read_text("utf-8")) if ann_path.exists() else None

    cat2_specs = build_cat2_specs(courses, reqs)
    cat3_specs = build_cat3_specs(catalog, graph, overrides=overrides)
    cat4_specs, cat4b_manifest, sanity_specs = build_cat4_and_sanity_specs(
        catalog, graph, cat4b_annotations=cat4b_ann
    )

    for name, payload in (
        ("cat2_specs", cat2_specs),
        ("cat3_specs", cat3_specs),
        ("cat4_specs", cat4_specs),
        ("cat4b_pool_manifest", cat4b_manifest),
        ("sanity_specs", sanity_specs),
    ):
        p = out_dir / f"{name}.json"
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        register_artifact(run_dir, name, p, metadata={"count": len(payload) if isinstance(payload, list) else payload.get("query_count")})

    cat3_html = out_dir / "cat3_implicit_prereq_audit.html"
    cat3_html.write_text(render_cat3_implicit_prereq_audit_html(cat3_specs, catalog), encoding="utf-8")
    register_artifact(run_dir, "cat3_implicit_prereq_audit_html", cat3_html)

    cat4b_html = out_dir / "cat4b_blind_annotation.html"
    cat4b_html.write_text(
        render_blind_annotation_html(
            cat4b_manifest,
            catalog,
            title="Cat 4-B: 内容類似ベース代替科目 盲検アノテーション",
        ),
        encoding="utf-8",
    )
    register_artifact(run_dir, "cat4b_blind_annotation_html", cat4b_html)

    if args.verify_live_db:
        parity_rows = asyncio.run(_verify_cat2_live_db(cat2_specs))
        parity_md = rep_dir / "db_parity_report.md"
        parity_md.write_text(_render_parity_markdown(parity_rows), encoding="utf-8")
        register_artifact(run_dir, "db_parity_report", parity_md)
        all_ok = all(r["parity_ok"] for r in parity_rows)
        print(f"Live DB parity check: {sum(r['parity_ok'] for r in parity_rows)}/{len(parity_rows)} matched -> {parity_md}")
        if not all_ok:
            raise RuntimeError(f"SQL/Cypher parity mismatch detected! See {parity_md}")

    if args.finalize:
        combined = {
            "university_code": catalog.university_code,
            "academic_year": catalog.academic_year,
            "cat2_count": len(cat2_specs),
            "cat3_count": len(cat3_specs),
            "cat4_count": len(cat4_specs),
            "sanity_count": len(sanity_specs),
            "specs": cat2_specs + cat3_specs + cat4_specs,
            "sanity_specs": sanity_specs,
        }
        gt_path = out_dir / "gt_cat2_4.json"
        gt_path.write_text(json.dumps(combined, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        register_artifact(run_dir, "gt_cat2_4", gt_path, metadata={"total_queries": len(combined["specs"])})
        print(f"Finalized Cat 2/3/4 GT: {gt_path}")

    if args.promote:
        if not (out_dir / "gt_cat2_4.json").exists():
            raise FileNotFoundError("--promote requires --finalize (gt_cat2_4.json must exist)")
        promoted_path = promote_run(experiment_dir, args.run_id)
        print(f"Promoted run '{args.run_id}': {promoted_path}")


if __name__ == "__main__":
    main()
