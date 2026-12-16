"""実験 A（Option 1: Neo4j 統一）実運用想定 100 問 × 4 条件 E2E 評価ハーネス。

実行例 (cn-eval-runner コンテナ内):
    uv run --no-sync python -m experiments.exp03_kansai_2026.scripts.kansai_agent_eval --conditions A1,A2,A3,A4 --limit 3
    uv run --no-sync python -m experiments.exp03_kansai_2026.scripts.kansai_agent_eval --conditions A1,A2,A3,A4 --limit 100 --budget 3500 --resume
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import asyncpg
from google.genai import errors as genai_errors
from neo4j import AsyncGraphDatabase

from agent import deps, nodes, runner
from agent.mcp_agent import open_shared_mcp_toolset
from agent.schemas import CourseGroundedAnswer
from experiments.exp03_kansai_2026.scripts.kansai_100_generator import DEFAULT_OUT_PATH as DEFAULT_SPECS_PATH, Kansai100QuerySpec
from experiments.shared.agent_metrics import (
    aggregate_records,
    build_corpus_lookups,
    format_summary_markdown,
    score_agent_run,
)
from experiments.shared.agent_tools import CONDITION_ALIASES, EXP_A_CONDITIONS, ExpACondition, build_exp_a_agent
from experiments.shared.corpus import DIRECT_PREREQ_RULES, canonical_sha256, load_kansai_bundle
from experiments.shared.env import (
    DEFAULT_EVAL_AGENT_MODEL,
    DEFAULT_EVAL_TEMPERATURE,
    apply_eval_runtime_env,
)
from experiments.shared.llm_meter import (
    BudgetExhausted,
    LlmMeter,
    MAX_RETRIES,
    RETRY_BACKOFF_SECONDS,
    RETRYABLE_STATUS,
    RunCapExceeded,
    llm_node as _llm_node,
)
from experiments.shared.paths import BACKEND_ROOT
from experiments.shared.provenance import require_clean, source_fingerprint

EVAL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_OUT_JSONL = EVAL_DIR / "results" / "exp_a_agent_runs.jsonl"
DEFAULT_SUMMARY_MD = EVAL_DIR / "results" / "exp_a_summary.md"
DEFAULT_SUMMARY_JSON = EVAL_DIR / "results" / "exp_a_summary.json"
DEFAULT_PER_RUN_CAP = 8
DEFAULT_BUDGET = 3500
RUN_TIMEOUT_SECONDS = 240


def _resolve_conditions(raw: str) -> list[ExpACondition]:
    if raw.strip().lower() == "all":
        return list(EXP_A_CONDITIONS)
    picked: list[ExpACondition] = []
    for token in raw.split(","):
        key = token.strip()
        if not key:
            continue
        if key not in CONDITION_ALIASES:
            raise ValueError(f"Unknown condition token: {key!r}. Valid: {list(CONDITION_ALIASES)}")
        cond = CONDITION_ALIASES[key]
        if cond not in picked:
            picked.append(cond)
    return picked


def _load_completed_keys(jsonl_path: Path) -> set[tuple[str, str]]:
    done: set[tuple[str, str]] = set()
    if not jsonl_path.exists():
        return done
    for line in jsonl_path.read_text("utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if not rec.get("error"):
            done.add((str(rec["condition"]), str(rec["question_id"])))
    return done


async def _run_one(
    spec: Kansai100QuerySpec,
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
    )
    agent.before_model_callback = meter.before_model
    agent.after_model_callback = meter.after_model

    started = time.perf_counter()
    grounded_run = await asyncio.wait_for(
        runner.run_grounded(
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
    metrics = score_agent_run(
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
        "grounded_plan": grounded.plan_suggestions.model_dump() if isinstance(grounded, CourseGroundedAnswer) and grounded.plan_suggestions else None,
        "error": None,
        "timestamp": datetime.now(UTC).isoformat(),
    }


async def _run_with_retry(
    spec: Kansai100QuerySpec,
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
        except (BudgetExhausted, RunCapExceeded):
            raise
        except genai_errors.APIError as exc:
            if getattr(exc, "code", None) in RETRYABLE_STATUS and attempt < MAX_RETRIES:
                await asyncio.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))
                continue
            return {
                "condition": condition,
                "question_id": spec.question_id,
                "category": spec.category,
                "question": spec.question,
                "error": f"{type(exc).__name__}: {exc}",
                "timestamp": datetime.now(UTC).isoformat(),
            }
        except Exception as exc:
            return {
                "condition": condition,
                "question_id": spec.question_id,
                "category": spec.category,
                "question": spec.question,
                "error": f"{type(exc).__name__}: {exc}",
                "timestamp": datetime.now(UTC).isoformat(),
            }


async def run_experiment_a(
    *,
    specs_path: Path,
    out_jsonl: Path,
    summary_md: Path,
    summary_json: Path,
    conditions: list[ExpACondition],
    limit: int,
    budget: int,
    per_run_cap: int,
    model: str,
    temperature: float,
    resume: bool,
    allow_dirty: bool,
) -> dict[str, Any]:
    clean_info = {"backend_fingerprint": source_fingerprint(BACKEND_ROOT), "allow_dirty": allow_dirty}
    git_status_env = os_env("GIT_STATUS_PORCELAIN", "")
    if not allow_dirty and git_status_env:
        require_clean(git_status_env)
    env_info = apply_eval_runtime_env(model=model, temperature=temperature, enable_mcp=True)

    bundle = load_kansai_bundle()
    lookups = build_corpus_lookups(bundle.courses, bundle.curriculum_graph, DIRECT_PREREQ_RULES)

    raw_specs = json.loads(specs_path.read_text("utf-8"))
    all_specs = [Kansai100QuerySpec.model_validate(item) for item in raw_specs][:limit]

    pg_pool = await asyncpg.create_pool(
        host=env_info["pg_host"],
        port=5432,
        database=env_info["pg_db"],
        user=os_env("DB_USER", "eval"),
        password=os_env("DB_PASSWORD", "eval_password_only"),
        min_size=1,
        max_size=4,
    )
    neo4j_driver = AsyncGraphDatabase.driver(
        env_info["neo4j_uri"],
        auth=(os_env("NEO4J_USER", "neo4j"), os_env("NEO4J_PASSWORD", "eval_password_only")),
    )
    deps.set_backends(pg_pool, neo4j_driver)

    done_keys = _load_completed_keys(out_jsonl) if resume else set()
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if (resume and out_jsonl.exists()) else "w"
    meter = LlmMeter(budget=budget, per_run_cap=per_run_cap)

    uses_mcp = any(c in ("A1_pure_graph_mcp", "A4_hybrid_graphrag_mcp") for c in conditions)
    mcp_toolset = await open_shared_mcp_toolset() if uses_mcp else None

    try:
        with out_jsonl.open(mode, encoding="utf-8") as fh:
            for cond in conditions:
                active_ts = mcp_toolset if cond in ("A1_pure_graph_mcp", "A4_hybrid_graphrag_mcp") else None
                for spec in all_specs:
                    if (cond, spec.question_id) in done_keys:
                        continue
                    try:
                        rec = await _run_with_retry(
                            spec,
                            condition=cond,
                            model=model,
                            temperature=temperature,
                            mcp_toolset=active_ts,
                            meter=meter,
                            lookups=lookups,
                        )
                    except BudgetExhausted as exc:
                        fh.write(
                            json.dumps(
                                {
                                    "condition": cond,
                                    "question_id": spec.question_id,
                                    "category": spec.category,
                                    "error": f"BudgetExhausted: {exc}",
                                    "timestamp": datetime.now(UTC).isoformat(),
                                },
                                ensure_ascii=False,
                            )
                            + "\n"
                        )
                        fh.flush()
                        raise
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
    finally:
        if mcp_toolset is not None:
            await mcp_toolset.close()
        await neo4j_driver.close()
        await pg_pool.close()

    all_records = [
        json.loads(line)
        for line in out_jsonl.read_text("utf-8").splitlines()
        if line.strip()
    ]
    summary = aggregate_records(all_records)
    report = {
        "provenance": clean_info,
        "env": env_info,
        "specs_sha256": canonical_sha256([s.model_dump() for s in all_specs]),
        "budget_used": meter.total,
        "summary": summary,
    }
    summary_json.parent.mkdir(parents=True, exist_ok=True)
    summary_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")
    summary_md.write_text(format_summary_markdown(summary, model=model, temperature=temperature), "utf-8")
    return report


def os_env(name: str, default: str) -> str:
    import os

    return os.getenv(name, default)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Experiment A: 100Q MCP Agent 4-condition comparison.")
    parser.add_argument("--specs", type=Path, default=DEFAULT_SPECS_PATH)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_JSONL)
    parser.add_argument("--summary-md", type=Path, default=DEFAULT_SUMMARY_MD)
    parser.add_argument("--summary-json", type=Path, default=DEFAULT_SUMMARY_JSON)
    parser.add_argument("--conditions", type=str, default="A1,A2,A3,A4")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET)
    parser.add_argument("--per-run-cap", type=int, default=DEFAULT_PER_RUN_CAP)
    parser.add_argument("--model", type=str, default=DEFAULT_EVAL_AGENT_MODEL)
    parser.add_argument("--temperature", type=float, default=DEFAULT_EVAL_TEMPERATURE)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--allow-dirty", action="store_true")
    args = parser.parse_args()

    res = asyncio.run(
        run_experiment_a(
            specs_path=args.specs,
            out_jsonl=args.out,
            summary_md=args.summary_md,
            summary_json=args.summary_json,
            conditions=_resolve_conditions(args.conditions),
            limit=args.limit,
            budget=args.budget,
            per_run_cap=args.per_run_cap,
            model=args.model,
            temperature=args.temperature,
            resume=args.resume,
            allow_dirty=args.allow_dirty,
        )
    )
    print(json.dumps({"budget_used": res["budget_used"], "conditions": list(res["summary"])}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
