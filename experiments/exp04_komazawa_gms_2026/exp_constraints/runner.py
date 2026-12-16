"""Stage 6 (`exp_constraints`) Runner CLI: Komazawa GMS Baseline (C0) vs Proposed (C1).

Examples (inside cn-eval-runner container):
  Live E2E smoke check (4 scenarios x 2 conditions = 8 runs):
    python -m experiments.exp04_komazawa_gms_2026.exp_constraints.runner \\
      --run-id smoke_01 --data-dir /tmp/komazawa_data --smoke-sample --generate-smoke-queries --budget 120

  Full 20-question evaluation (40 runs) + promote:
    python -m experiments.exp04_komazawa_gms_2026.exp_constraints.runner \\
      --run-id run_01 --data-dir /tmp/komazawa_data --limit 20 --budget 600 --resume --promote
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
from agent.mcp_agent import build_kansai_mcp_agent, open_shared_mcp_toolset
from experiments.exp04_komazawa_gms_2026.cat1_gt.subject_catalog import DEFAULT_KOMAZAWA_DIR
from experiments.exp04_komazawa_gms_2026.exp_constraints.auditor import (
    audit_and_summarize_stage6,
    format_per_question_audit_markdown,
    format_stage6_summary_markdown,
)
from experiments.exp04_komazawa_gms_2026.exp_constraints.specs_builder import (
    KomazawaConstraintSpec,
    build_smoke_constraint_specs,
    build_stage6_specs,
    generate_smoke_constraint_queries_with_llm,
)
from experiments.shared.run_lineage import init_run_dir, promote_run, register_artifact
from experiments.exp03_kansai_2026.scripts.kansai_constraint_eval import (
    EXP_C_CONDITIONS,
    ExpCCondition,
    audit_constraint_answer,
)
from experiments.shared.env import DEFAULT_EVAL_AGENT_MODEL, DEFAULT_EVAL_TEMPERATURE, apply_eval_runtime_env
from experiments.shared.llm_meter import (
    MAX_RETRIES,
    RETRY_BACKOFF_SECONDS,
    RETRYABLE_STATUS,
    BudgetExhausted,
    LlmMeter,
    RunCapExceeded,
)

EXPERIMENT_DIR = Path(__file__).resolve().parent
DEFAULT_PER_RUN_CAP = 12
DEFAULT_BUDGET = 600
RUN_TIMEOUT_SECONDS = 240

_KOMAZAWA_SHARED_HEADER = """\
あなたは大学の履修選択を支援する「履修アドバイザーAI（Course Navigator）」です。
対象は駒澤大学 グローバル・メディア・スタディーズ（GMS）学部（`department_code="GM"`、2026 年度専門教育 382 開講）です。

## 基本ルール
1. **ハルシネーション厳禁**: ツールで実際に確認できた科目 (`syllabus_id`)・制度基準・前提関係だけを書くこと。
2. **詳細確認**: 科目に言及する際は `get_course_details` 等で確定情報を確認し、`科目名 [syllabus_id]` 形式で記載して `cited_codes` に含めること。
3. **客観性維持**: 「楽単」などの主観的評判は述べない。
"""

_KOMAZAWA_BASELINE_PROMPT = _KOMAZAWA_SHARED_HEADER + """\
4. **必修・卒業要件・制約集計はまだ答えない**: 必修・選択必修（①〜④）・選択の区分、卒業に要る単位数、年間/オンライン単位上限、卒業研究（応用演習セット含む）の着手条件、空きコマ・重複計算のデータおよび集計ツールは準備中です。これらに関する判定や計算を聞かれたら「そのデータは準備中のため、お答えできません」と書き、推測や暗算で答えないこと。
"""

_KOMAZAWA_PROPOSED_PROMPT = _KOMAZAWA_SHARED_HEADER + """\
4. **卒業要件・科目区分・時間割制約の決定論的確認とリスクアノテーション**:
   - 卒業単位（総 132・専門 98［必修 22 / 選択必修①〜④ 計 12 / 選択 64］・広域 20）・年間上限 49・オンライン 68 単位上限・空きコマ・週 2 回ペア曜限重複・卒研（応用演習 a/b セット登録）着手条件・抽選（◎抽）/履修方法（B/C）に関する相談では、**暗算や推測を一切せず**、必ず以下の専用ツールで決定論的に確認すること:
     - `get_graduation_requirements(department_code="GM")`
     - `lookup_course_classifications(syllabus_ids_or_names=[...], department_code="GM")`
     - `summarize_plan_status(completed_syllabus_ids=[...], planned_syllabus_ids=[...], department_code="GM")`
   - Neo4j MCP（`read-cypher`）で `:Subject` 間の前提（`REQUIRES_PREREQUISITE` 等）や `:Seminar` 所属を確認できる。
   - **制約逸脱時の取り扱い（禁止ではなく明記＋リスクアノテーション）**: 単位上限超過・年次配当外・曜限重複・前提未修得・履修方法/抽選リスクがある場合でも、提案や言及自体は禁止しない。ただし **どの制約から外れているかを具体的な数値付きで必ず明記し**、`[高リスク: ...]` `[要調整: 〇〇と曜限重複]` `[注意: 上限超過]` 等のリスクアノテーションと代替・調整案を添えること。
   - 数値・単位数は `summarize_plan_status` 等のツール返却値をそのまま正確に出力すること。
"""


def _is_retryable_exc(exc: Exception) -> bool:
    if isinstance(exc, genai_errors.APIError) and getattr(exc, "code", None) in RETRYABLE_STATUS:
        return True
    msg = str(exc)
    return "429" in msg or "RESOURCE_EXHAUSTED" in msg or "503" in msg or "UNAVAILABLE" in msg


async def _run_one_constraint(
    sp: KomazawaConstraintSpec,
    *,
    cond: ExpCCondition,
    model: str,
    temperature: float,
    mcp_toolset: Any,
    meter: LlmMeter,
) -> dict[str, Any]:
    meter.reset_run()
    if cond == "C0_baseline_restricted":
        agent = build_kansai_mcp_agent(
            instruction=_KOMAZAWA_BASELINE_PROMPT,
            toolset=mcp_toolset,
            include_constraint_tools=False,
            model=model,
            temperature=temperature,
        )
    else:
        agent = build_kansai_mcp_agent(
            instruction=_KOMAZAWA_PROPOSED_PROMPT,
            toolset=mcp_toolset,
            include_constraint_tools=True,
            model=model,
            temperature=temperature,
        )
    agent.before_model_callback = meter.before_model
    agent.after_model_callback = meter.after_model

    started = time.perf_counter()
    for attempt in range(MAX_RETRIES + 1):
        try:
            run_res = await asyncio.wait_for(
                agent_runner.run_grounded(
                    sp.question,
                    agent=agent,
                    grounding_node=nodes.course_sources_node(
                        plan_ids=sp.planned_syllabus_ids or None,
                        completed_ids=sp.completed_syllabus_ids or None,
                    ),
                    keep_toolsets=(mcp_toolset,),
                ),
                timeout=RUN_TIMEOUT_SECONDS,
            )
            latency_ms = int((time.perf_counter() - started) * 1000)
            tc_dumps = [tc.model_dump() for tc in run_res.result.tool_calls]
            audit = audit_constraint_answer(
                sp,
                answer=run_res.result.answer,
                cited_sids=run_res.result.cited_codes,
                unverified_sids=run_res.result.unverified_codes,
                tool_calls=tc_dumps,
            )
            return {
                "condition": cond,
                "question_id": sp.question_id,
                "aspect": sp.aspect,
                "question": sp.question,
                "answer": run_res.result.answer,
                "cited_codes": run_res.result.cited_codes,
                "unverified_codes": run_res.result.unverified_codes,
                "tool_calls": tc_dumps,
                "audit": audit,
                "llm_calls": meter.run_requests,
                "input_tokens": meter.input_tokens,
                "output_tokens": meter.output_tokens,
                "latency_ms": latency_ms,
                "error": None,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        except BudgetExhausted:
            raise
        except RunCapExceeded as exc:
            return {
                "condition": cond,
                "question_id": sp.question_id,
                "aspect": sp.aspect,
                "error": f"RunCapExceeded: {exc}",
                "timestamp": datetime.now(UTC).isoformat(),
            }
        except Exception as exc:
            if _is_retryable_exc(exc) and attempt < MAX_RETRIES:
                await asyncio.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))
                continue
            return {
                "condition": cond,
                "question_id": sp.question_id,
                "aspect": sp.aspect,
                "error": f"{type(exc).__name__}: {exc}",
                "timestamp": datetime.now(UTC).isoformat(),
            }
    raise AssertionError("Unreachable")


def finalize_stage6_reports(
    run_dir: Path,
    *,
    specs: list[KomazawaConstraintSpec],
    records: list[dict[str, Any]],
    model: str,
    temperature: float,
    is_smoke: bool,
    re_score: bool = False,
) -> dict[str, Any]:
    res = audit_and_summarize_stage6(specs, records)
    out_dir = run_dir / "outputs"
    rep_dir = run_dir / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)

    if re_score:
        jsonl_path = out_dir / "eval_results.jsonl"
        by_pair = {(str(r["condition"]), str(r["question_id"])): r for r in res["audited_records"]}
        updated = [
            by_pair.get((str(r["condition"]), str(r["question_id"])), r)
            for r in records
        ]
        jsonl_path.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in updated) + "\n",
            encoding="utf-8",
        )
        register_artifact(run_dir, "eval_results", jsonl_path)

    sum_json = out_dir / "constraints_summary.json"
    sum_json.write_text(
        json.dumps(
            {
                "model": model,
                "temperature": temperature,
                "is_smoke": is_smoke,
                "summary": res["summary"],
                "mcnemar_c1_vs_c0": res["mcnemar_c1_vs_c0"],
                "error_count": res["error_count"],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    register_artifact(run_dir, "constraints_summary_json", sum_json)

    sum_md = rep_dir / "constraints_summary.md"
    sum_md.write_text(
        format_stage6_summary_markdown(res, model=model, temperature=temperature, is_smoke=is_smoke),
        encoding="utf-8",
    )
    register_artifact(run_dir, "constraints_summary_md", sum_md)

    pq_md = rep_dir / "per_question_audit.md"
    pq_md.write_text(
        format_per_question_audit_markdown(specs, res["audited_records"]),
        encoding="utf-8",
    )
    register_artifact(run_dir, "per_question_audit_md", pq_md)
    return res


async def run_stage6(
    *,
    run_dir: Path,
    specs: list[KomazawaConstraintSpec],
    budget: int,
    per_run_cap: int,
    model: str,
    temperature: float,
    resume: bool,
    is_smoke: bool,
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
    done_keys: set[tuple[str, str]] = set()
    if resume and out_jsonl.exists():
        for line in out_jsonl.read_text("utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                if not rec.get("error"):
                    done_keys.add((str(rec["condition"]), str(rec["question_id"])))

    mode = "a" if (resume and out_jsonl.exists()) else "w"
    meter = LlmMeter(budget=budget, per_run_cap=per_run_cap)
    mcp_toolset = await open_shared_mcp_toolset()

    try:
        with out_jsonl.open(mode, encoding="utf-8") as fh:
            for cond in EXP_C_CONDITIONS:
                for sp in specs:
                    if (cond, sp.question_id) in done_keys:
                        continue
                    rec = await _run_one_constraint(
                        sp,
                        cond=cond,
                        model=model,
                        temperature=temperature,
                        mcp_toolset=mcp_toolset,
                        meter=meter,
                    )
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
    finally:
        await mcp_toolset.close()
        await neo4j_driver.close()
        await pg_pool.close()

    register_artifact(run_dir, "eval_results", out_jsonl)
    all_recs = [json.loads(line) for line in out_jsonl.read_text("utf-8").splitlines() if line.strip()]
    return finalize_stage6_reports(
        run_dir,
        specs=specs,
        records=all_recs,
        model=model,
        temperature=temperature,
        is_smoke=is_smoke,
        re_score=False,
    )


def main(argv: list[str] | None = None, *, experiment_dir: Path = EXPERIMENT_DIR) -> dict[str, Any]:
    parser = argparse.ArgumentParser(description="Stage 6 (exp_constraints) 20-Query Constraint Evaluation CLI.")
    parser.add_argument("--run-id", type=str, required=True)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_KOMAZAWA_DIR)
    parser.add_argument("--smoke-sample", action="store_true", help="Use 4 representative scenarios")
    parser.add_argument("--generate-smoke-queries", action="store_true", help="Rephrase smoke queries via Gemini")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET)
    parser.add_argument("--per-run-cap", type=int, default=DEFAULT_PER_RUN_CAP)
    parser.add_argument("--model", type=str, default=DEFAULT_EVAL_AGENT_MODEL)
    parser.add_argument("--temperature", type=float, default=DEFAULT_EVAL_TEMPERATURE)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--re-score", action="store_true")
    parser.add_argument("--promote", action="store_true")
    args = parser.parse_args(argv)

    run_dir = init_run_dir(experiment_dir, args.run_id)
    specs_path = run_dir / "outputs" / "constraint_specs.json"

    if args.re_score and specs_path.exists():
        specs = [KomazawaConstraintSpec.model_validate(x) for x in json.loads(specs_path.read_text("utf-8"))]
    else:
        if args.smoke_sample:
            specs = build_smoke_constraint_specs(args.data_dir)
            if args.generate_smoke_queries:
                apply_eval_runtime_env(model=args.model, temperature=args.temperature, enable_mcp=False)
                specs = generate_smoke_constraint_queries_with_llm(specs, model=args.model)
        else:
            specs = build_stage6_specs(args.data_dir)[: args.limit]
        specs_path.write_text(
            json.dumps([s.model_dump() for s in specs], ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        register_artifact(run_dir, "constraint_specs", specs_path, metadata={"count": len(specs), "smoke": args.smoke_sample})

    out_jsonl = run_dir / "outputs" / "eval_results.jsonl"
    if args.re_score:
        if not out_jsonl.exists():
            raise FileNotFoundError(f"Cannot --re-score without {out_jsonl}")
        records = [json.loads(line) for line in out_jsonl.read_text("utf-8").splitlines() if line.strip()]
        res = finalize_stage6_reports(
            run_dir,
            specs=specs,
            records=records,
            model=args.model,
            temperature=args.temperature,
            is_smoke=args.smoke_sample,
            re_score=True,
        )
    else:
        res = asyncio.run(
            run_stage6(
                run_dir=run_dir,
                specs=specs,
                budget=args.budget,
                per_run_cap=args.per_run_cap,
                model=args.model,
                temperature=args.temperature,
                resume=args.resume,
                is_smoke=args.smoke_sample,
            )
        )

    if args.promote:
        promote_run(experiment_dir, args.run_id)

    payload = {
        "run_id": args.run_id,
        "summary": res["summary"],
        "mcnemar_c1_vs_c0": res["mcnemar_c1_vs_c0"],
        "error_count": res["error_count"],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return payload


if __name__ == "__main__":
    main()
