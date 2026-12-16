"""Stage 3 (`exp_a_quant`) E2E Runner: 4-Condition Orthogonal Comparison + Stats + LOU + Hole-Filling.

Examples (inside cn-eval-runner container):
  Smoke connectivity check (LLM sample queries):
    python -m experiments.exp04_komazawa_gms_2026.exp_a_quant.runner \\
      --run-id smoke_01 --smoke-sample --generate-smoke-queries --conditions A1,A2,A3,A4 --budget 120

  Full production run (after cat1_gt & cat2_4_gt promotion):
    python -m experiments.exp04_komazawa_gms_2026.exp_a_quant.runner \\
      --run-id run_01 --conditions A1,A2,A3,A4 --budget 3500 --per-run-cap 8 --resume
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import asyncpg
from google.genai import errors as genai_errors
from neo4j import AsyncGraphDatabase

from agent import deps, nodes, runner as agent_runner
from agent.mcp_agent import open_shared_mcp_toolset
from agent.schemas import CourseGroundedAnswer
from experiments.exp04_komazawa_gms_2026.cat1_gt.subject_catalog import (
    DEFAULT_KOMAZAWA_DIR,
    SubjectCatalog,
    build_subject_catalog,
)
from experiments.exp04_komazawa_gms_2026.exp_a_quant.benchmark_loader import (
    ExpAQuerySpec,
    build_smoke_sample_specs_offline,
    generate_smoke_sample_queries_with_llm,
    load_combined_benchmark,
)
from experiments.exp04_komazawa_gms_2026.exp_a_quant.metrics import (
    aggregate_exp_a_records,
    build_exp_a_lookups,
    format_exp_a_summary_markdown,
    score_exp_a_run,
)
from experiments.exp04_komazawa_gms_2026.exp_a_quant.stats_and_audit import (
    check_and_build_hole_filling,
    compare_conditions_statistically,
    format_stats_markdown,
    run_exp_a_lou_audit,
)
from experiments.shared.run_lineage import init_run_dir, promote_run, register_artifact
from experiments.exp03_kansai_2026.scripts.kansai_agent_eval import _load_completed_keys, _resolve_conditions
from experiments.shared.agent_tools import ExpACondition, build_exp_a_agent
from experiments.shared.env import DEFAULT_EVAL_AGENT_MODEL, DEFAULT_EVAL_TEMPERATURE, apply_eval_runtime_env
from experiments.shared.llm_meter import (
    MAX_RETRIES,
    RETRYABLE_STATUS,
    RETRY_BACKOFF_SECONDS,
    BudgetExhausted,
    LlmMeter,
    RunCapExceeded,
)

EXPERIMENT_DIR = Path(__file__).resolve().parent
DEFAULT_PER_RUN_CAP = 12
DEFAULT_BUDGET = 3500
RUN_TIMEOUT_SECONDS = 240

_KOMAZAWA_CORE_PROMPT = """\
あなたは大学の履修選択を支援する「履修アドバイザーAI（Course Navigator）」です。
対象は駒澤大学 グローバル・メディア・スタディーズ（GMS）学部 2026 年度の専門教育科目（全 382 開講クラス：一般講義・演習 153 論理科目［248 開講］＋ 選抜制ゼミ 24 ゼミ［134 開講］）のシラバス・履修系統図です。

## 回答・出典ルール
1. **ハルシネーション厳禁**: ツールで実際に確認できた科目 (`syllabus_id`) と関係性だけを書くこと。
2. **詳細確認**: 回答に挙げる候補科目は、最終的に `get_course_details(syllabus_ids=[...])` で確定情報（担当教員名・学期・曜限・単位数・概要）を確認すること（職位は付けない）。
3. **引用コード**: 回答文では `科目名 [syllabus_id]`（例: `メディアリテラシー [406701]`）形式で挙げ、言及した全ての `syllabus_id` を漏れなく `cited_codes` に含めること。`course_code` や `group_id` は入れないこと。
4. **未提供情報**: この実験設定では卒業単位集計ツールは使わず、主観的評判（「楽単」等）も述べないこと。
5. **プランの微修正**: 「## 今のプラン」が無い場合は `add` と `remove` を空にすること。
6. **選抜制ゼミ科目の扱い**: `基礎セミナー`・`入門演習`・`応用演習`・`卒業研究`（`:Seminar` 紐付き科目）は選抜・配属制の特殊科目であるため、学生から明示的にゼミ・卒業研究について尋ねられた場合を除き、通常の興味・分野・属性・代替の相談では一般講義を優先推薦しゼミ科目は推薦候補に含めないこと。
"""


async def _run_one(
    spec: ExpAQuerySpec,
    *,
    condition: ExpACondition,
    model: str,
    temperature: float,
    mcp_toolset: Any | None,
    meter: LlmMeter,
    lookups: dict[str, Any],
) -> dict[str, Any]:
    question_input = spec.question
    if spec.completed_codes:
        question_input = (
            f"{spec.question}\n\n"
            f"（※参考: 履修済みの科目コード一覧: {', '.join(spec.completed_codes)}）"
        )

    meter.reset_run()
    agent = build_exp_a_agent(
        condition,
        model=model,
        temperature=temperature,
        mcp_toolset=mcp_toolset,
        core_prompt=_KOMAZAWA_CORE_PROMPT,
    )
    agent.before_model_callback = meter.before_model
    agent.after_model_callback = meter.after_model

    started = time.perf_counter()
    grounded_run = await asyncio.wait_for(
        agent_runner.run_grounded(
            question_input,
            agent=agent,
            grounding_node=nodes.course_sources_node(plan_ids=None),
            keep_toolsets=(mcp_toolset,) if mcp_toolset is not None else (),
        ),
        timeout=RUN_TIMEOUT_SECONDS,
    )
    latency_ms = int((time.perf_counter() - started) * 1000)

    res = grounded_run.result
    grounded = grounded_run.grounded
    tool_calls_dump = [tc.model_dump() for tc in res.tool_calls]
    metrics = score_exp_a_run(
        spec,
        cited_sids=res.cited_codes,
        unverified_sids=res.unverified_codes,
        tool_calls=tool_calls_dump,
        lookups=lookups,
        llm_calls=meter.run_requests,
        input_tokens=meter.input_tokens,
        output_tokens=meter.output_tokens,
        latency_ms=latency_ms,
    )
    sid_to_title = {k: v["subject_name"] for k, v in lookups["sid_meta"].items()}
    return {
        "condition": condition,
        "question_id": spec.question_id,
        "category": spec.category,
        "is_sanity": spec.is_sanity,
        "question": spec.question,
        "model": model,
        "temperature": temperature,
        "route": res.route,
        "answer": res.answer,
        "cited_codes": res.cited_codes,
        "cited_titles": [sid_to_title.get(c, c) for c in res.cited_codes],
        "unverified_codes": res.unverified_codes,
        "sources": [s.model_dump() for s in res.sources],
        "notes": res.notes,
        "tool_calls": tool_calls_dump,
        "node_sequence": res.node_sequence,
        "metrics": metrics.model_dump(),
        "grounded_plan": (
            grounded.plan_suggestions.model_dump()
            if isinstance(grounded, CourseGroundedAnswer) and grounded.plan_suggestions
            else None
        ),
        "error": None,
        "timestamp": datetime.now(UTC).isoformat(),
    }


async def _run_with_retry(
    spec: ExpAQuerySpec,
    *,
    condition: ExpACondition,
    model: str,
    temperature: float,
    mcp_toolset: Any | None,
    meter: LlmMeter,
    lookups: dict[str, Any],
) -> dict[str, Any]:
    for attempt in range(MAX_RETRIES + 1):
        try:
            return await _run_one(
                spec,
                condition=condition,
                model=model,
                temperature=temperature,
                mcp_toolset=mcp_toolset,
                meter=meter,
                lookups=lookups,
            )
        except BudgetExhausted:
            raise
        except RunCapExceeded as exc:
            return {
                "condition": condition,
                "question_id": spec.question_id,
                "category": spec.category,
                "is_sanity": spec.is_sanity,
                "question": spec.question,
                "error": f"RunCapExceeded: {exc}",
                "timestamp": datetime.now(UTC).isoformat(),
            }
        except genai_errors.APIError as exc:
            if getattr(exc, "code", None) in RETRYABLE_STATUS and attempt < MAX_RETRIES:
                await asyncio.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))
                continue
            return {
                "condition": condition,
                "question_id": spec.question_id,
                "category": spec.category,
                "is_sanity": spec.is_sanity,
                "question": spec.question,
                "error": f"{type(exc).__name__}: {exc}",
                "timestamp": datetime.now(UTC).isoformat(),
            }
        except Exception as exc:
            return {
                "condition": condition,
                "question_id": spec.question_id,
                "category": spec.category,
                "is_sanity": spec.is_sanity,
                "question": spec.question,
                "error": f"{type(exc).__name__}: {exc}",
                "timestamp": datetime.now(UTC).isoformat(),
            }


def finalize_reports(
    run_dir: Path,
    *,
    specs: list[ExpAQuerySpec],
    records: list[dict[str, Any]],
    catalog: SubjectCatalog,
    lookups: dict[str, Any],
    pool_manifest: dict[str, Any] | None,
    model: str,
    temperature: float,
    re_score: bool = False,
) -> dict[str, Any]:
    """Optionally re-score records against latest GT, aggregate metrics, run stats/Hole-Filling/LOU."""
    spec_by_qid = {s.question_id: s for s in specs}
    if re_score:
        updated: list[dict[str, Any]] = []
        for rec in records:
            if rec.get("error"):
                updated.append(rec)
                continue
            sp = spec_by_qid.get(str(rec["question_id"]))
            if sp is not None:
                m_prev = rec.get("metrics") or {}
                new_m = score_exp_a_run(
                    sp,
                    cited_sids=rec.get("cited_codes") or [],
                    unverified_sids=rec.get("unverified_codes") or [],
                    tool_calls=rec.get("tool_calls") or [],
                    lookups=lookups,
                    llm_calls=int(m_prev.get("llm_calls") or 0),
                    input_tokens=int(m_prev.get("input_tokens") or 0),
                    output_tokens=int(m_prev.get("output_tokens") or 0),
                    latency_ms=int(m_prev.get("latency_ms") or 0),
                )
                rec = {**rec, "metrics": new_m.model_dump()}
            updated.append(rec)
        records = updated
        jsonl_path = run_dir / "outputs" / "eval_results.jsonl"
        jsonl_path.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
            encoding="utf-8",
        )

    out_dir = run_dir / "outputs"
    rep_dir = run_dir / "reports"

    summary = aggregate_exp_a_records(records)
    summary_json = out_dir / "eval_summary.json"
    summary_json.write_text(json.dumps({"model": model, "temperature": temperature, "summary": summary}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    register_artifact(run_dir, "eval_summary_json", summary_json)

    summary_md = rep_dir / "eval_summary.md"
    summary_md.write_text(format_exp_a_summary_markdown(summary, model=model, temperature=temperature), encoding="utf-8")
    register_artifact(run_dir, "eval_summary_md", summary_md)

    stats = compare_conditions_statistically(records, target_cond="A4_hybrid_graphrag_mcp", metric_key="ndcg_10")
    stats_md = rep_dir / "stats_report.md"
    stats_md.write_text(format_stats_markdown(stats), encoding="utf-8")
    register_artifact(run_dir, "stats_report", stats_md)

    hf_html = out_dir / "hole_filling.html"
    hf_log = rep_dir / "hole_filling_log.md"
    hf_info = check_and_build_hole_filling(specs, records, catalog, hf_html, hf_log)
    register_artifact(run_dir, "hole_filling_log", hf_log, metadata=hf_info)
    if hf_html.exists():
        register_artifact(run_dir, "hole_filling_html", hf_html)

    lou_info = None
    if pool_manifest is not None:
        lou_md = rep_dir / "lou_audit.md"
        lou_info = run_exp_a_lou_audit(specs, records, pool_manifest, catalog, lou_md)
        if lou_info is not None:
            register_artifact(run_dir, "lou_audit", lou_md)

    return {"summary": summary, "stats": stats, "hole_filling": hf_info, "lou": lou_info}


async def run_experiment_a(
    *,
    run_dir: Path,
    specs: list[ExpAQuerySpec],
    catalog: SubjectCatalog,
    lookups: dict[str, Any],
    pool_manifest: dict[str, Any] | None,
    conditions: list[ExpACondition],
    budget: int,
    per_run_cap: int,
    model: str,
    temperature: float,
    resume: bool,
) -> dict[str, Any]:
    os.environ["EVAL_UNIVERSITY"] = "komazawa"
    env_info = apply_eval_runtime_env(model=model, temperature=temperature, enable_mcp=True)

    pg_pool = await asyncpg.create_pool(
        host=env_info["pg_host"],
        port=5432,
        database=env_info["pg_db"],
        user=os.getenv("DB_USER", "eval"),
        password=os.getenv("DB_PASSWORD", "eval_password_only"),
        min_size=1,
        max_size=4,
    )
    neo4j_driver = AsyncGraphDatabase.driver(
        env_info["neo4j_uri"],
        auth=(os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "eval_password_only")),
    )
    deps.set_backends(pg_pool, neo4j_driver)

    out_jsonl = run_dir / "outputs" / "eval_results.jsonl"
    done_keys = _load_completed_keys(out_jsonl) if resume else set()
    mode = "a" if (resume and out_jsonl.exists()) else "w"
    meter = LlmMeter(budget=budget, per_run_cap=per_run_cap)

    uses_mcp = any(c in ("A1_pure_graph_mcp", "A4_hybrid_graphrag_mcp") for c in conditions)
    mcp_toolset = await open_shared_mcp_toolset() if uses_mcp else None

    try:
        with out_jsonl.open(mode, encoding="utf-8") as fh:
            for cond in conditions:
                active_ts = mcp_toolset if cond in ("A1_pure_graph_mcp", "A4_hybrid_graphrag_mcp") else None
                for spec in specs:
                    if (cond, spec.question_id) in done_keys:
                        continue
                    rec = await _run_with_retry(
                        spec,
                        condition=cond,
                        model=model,
                        temperature=temperature,
                        mcp_toolset=active_ts,
                        meter=meter,
                        lookups=lookups,
                    )
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
    finally:
        if mcp_toolset is not None:
            await mcp_toolset.close()
        await neo4j_driver.close()
        await pg_pool.close()

    register_artifact(run_dir, "eval_results", out_jsonl)
    records = [json.loads(line) for line in out_jsonl.read_text("utf-8").splitlines() if line.strip()]
    return finalize_reports(
        run_dir,
        specs=specs,
        records=records,
        catalog=catalog,
        lookups=lookups,
        pool_manifest=pool_manifest,
        model=model,
        temperature=temperature,
        re_score=False,
    )


def main(argv: list[str] | None = None, *, experiment_dir: Path = EXPERIMENT_DIR) -> None:
    parser = argparse.ArgumentParser(description="Stage 3 (exp_a_quant) 4-Condition E2E Evaluation CLI.")
    parser.add_argument("--run-id", type=str, required=True, help="Run ID under runs/<run_id>/")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_KOMAZAWA_DIR)
    parser.add_argument("--cat1-run", type=str, default=None)
    parser.add_argument("--cat24-run", type=str, default=None)
    parser.add_argument("--conditions", type=str, default="A1,A2,A3,A4")
    parser.add_argument("--smoke-sample", action="store_true", help="Run smoke connectivity check on LLM sample queries")
    parser.add_argument("--generate-smoke-queries", action="store_true", help="Call Gemini API to generate fresh smoke queries")
    parser.add_argument("--limit", type=int, default=105)
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET)
    parser.add_argument("--per-run-cap", type=int, default=DEFAULT_PER_RUN_CAP)
    parser.add_argument("--model", type=str, default=DEFAULT_EVAL_AGENT_MODEL)
    parser.add_argument("--temperature", type=float, default=DEFAULT_EVAL_TEMPERATURE)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--re-score", action="store_true")
    parser.add_argument("--promote", action="store_true")
    args = parser.parse_args(argv)

    run_dir = init_run_dir(experiment_dir, args.run_id)
    courses = json.loads((args.data_dir / "gms_specialized_courses_detail.json").read_text("utf-8"))
    graph = json.loads((args.data_dir / "curriculum_group_graph.json").read_text("utf-8"))
    reqs = json.loads((args.data_dir / "bulletin_gms_requirements.json").read_text("utf-8"))
    catalog = build_subject_catalog(args.data_dir)
    lookups = build_exp_a_lookups(courses, graph, catalog, reqs)

    pool_manifest: dict[str, Any] | None = None
    if args.smoke_sample:
        smoke_path = run_dir / "outputs" / "smoke_sample_queries.json"
        if args.generate_smoke_queries:
            apply_eval_runtime_env(model=args.model, temperature=args.temperature, enable_mcp=False)
            specs = generate_smoke_sample_queries_with_llm(smoke_path, catalog, model=args.model)
        elif smoke_path.exists():
            specs = [ExpAQuerySpec.model_validate(x) for x in json.loads(smoke_path.read_text("utf-8"))]
        else:
            specs = build_smoke_sample_specs_offline(catalog)
            smoke_path.write_text(json.dumps([s.model_dump() for s in specs], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        register_artifact(run_dir, "smoke_sample_queries", smoke_path, metadata={"count": len(specs)})
    else:
        specs, pool_manifest = load_combined_benchmark(
            run_dir,
            catalog,
            cat1_run_id=args.cat1_run,
            cat24_run_id=args.cat24_run,
        )

    specs = specs[: args.limit]
    out_jsonl = run_dir / "outputs" / "eval_results.jsonl"

    if args.re_score:
        if not out_jsonl.exists():
            raise FileNotFoundError(f"Cannot --re-score without existing {out_jsonl}")
        records = [json.loads(line) for line in out_jsonl.read_text("utf-8").splitlines() if line.strip()]
        res = finalize_reports(
            run_dir,
            specs=specs,
            records=records,
            catalog=catalog,
            lookups=lookups,
            pool_manifest=pool_manifest,
            model=args.model,
            temperature=args.temperature,
            re_score=True,
        )
    else:
        res = asyncio.run(
            run_experiment_a(
                run_dir=run_dir,
                specs=specs,
                catalog=catalog,
                lookups=lookups,
                pool_manifest=pool_manifest,
                conditions=_resolve_conditions(args.conditions),
                budget=args.budget,
                per_run_cap=args.per_run_cap,
                model=args.model,
                temperature=args.temperature,
                resume=args.resume,
            )
        )

    if args.promote:
        promote_run(experiment_dir, args.run_id)

    print(json.dumps({"run_id": args.run_id, "conditions": list(res["summary"]), "hole_filling": res["hole_filling"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
