"""Stage 4 (`exp_b_qual`) CLI Runner: Build Blind HTML/ZIP + Smoke Simulation + Aggregate.

Examples (inside cn-eval-runner or host):
  Smoke E2E connectivity check using Stage 3 smoke_01 + Gemini blind raters:
    python -m eval.experiments.komazawa_gms_2026.exp_b_qual.runner \\
      --run-id smoke_01 --exp-a-run smoke_01 --action smoke --simulate-llm-raters 2

  Production build from promoted exp_a_quant run:
    python -m eval.experiments.komazawa_gms_2026.exp_b_qual.runner \\
      --run-id run_01 --action build --per-category 10

  Aggregate collected human JSON responses & promote:
    python -m eval.experiments.komazawa_gms_2026.exp_b_qual.runner \\
      --run-id run_01 --action aggregate --promote
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from eval.experiments.komazawa_gms_2026.exp_b_qual.aggregator import aggregate_komazawa_survey
from eval.experiments.komazawa_gms_2026.exp_b_qual.survey_kit import (
    build_komazawa_survey_kit,
    simulate_llm_raters_smoke,
)
from eval.experiments.komazawa_gms_2026.run_lineage import (
    init_run_dir,
    promote_run,
    record_upstream_dependency,
)
from eval.kansai_env import DEFAULT_EVAL_AGENT_MODEL

SUITE_DIR = Path(__file__).resolve().parents[1]
EXPERIMENT_DIR = Path(__file__).resolve().parent
DEFAULT_EXP_A_DIR = SUITE_DIR / "exp_a_quant"


def _resolve_runs_jsonl(
    run_dir: Path,
    *,
    exp_a_dir: Path,
    exp_a_run_id: str | None,
) -> Path:
    return record_upstream_dependency(
        run_dir,
        exp_a_dir,
        "eval_results",
        upstream_run_id=exp_a_run_id,
    )


def main(
    argv: list[str] | None = None,
    *,
    experiment_dir: Path = EXPERIMENT_DIR,
    exp_a_dir: Path = DEFAULT_EXP_A_DIR,
) -> dict[str, Any]:
    parser = argparse.ArgumentParser(description="Stage 4 (exp_b_qual) Qualitative Survey & Aggregation CLI.")
    parser.add_argument("--run-id", type=str, required=True, help="Run ID under runs/<run_id>/")
    parser.add_argument(
        "--action",
        choices=("build", "aggregate", "smoke"),
        default="build",
        help="build=create HTML/ZIP kit, aggregate=score JSON responses, smoke=build + simulated LLM raters + aggregate",
    )
    parser.add_argument("--exp-a-run", type=str, default=None, help="Upstream exp_a_quant run_id (default: promoted.json)")
    parser.add_argument("--per-category", type=int, default=None, help="Optional stratified sample count per category")
    parser.add_argument("--min-conditions", type=int, default=None, help="Minimum valid conditions per question (default 4, smoke 3)")
    parser.add_argument("--include-sanity", action="store_true", help="Include sanity_seminar_abstention items")
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument("--responses-dir", type=Path, default=None, help="Directory with collected evaluator JSON files")
    parser.add_argument("--simulate-llm-raters", type=int, default=2, help="Number of Gemini personas in --action smoke")
    parser.add_argument("--model", type=str, default=DEFAULT_EVAL_AGENT_MODEL)
    parser.add_argument("--promote", action="store_true", help="Promote run as official exp_b_qual/promoted.json")
    parser.add_argument(
        "--allow-smoke-promote",
        action="store_true",
        help="Allow promoting a run containing simulated LLM raters (not recommended for production)",
    )
    args = parser.parse_args(argv)

    run_dir = init_run_dir(experiment_dir, args.run_id)
    responses_dir = args.responses_dir or (run_dir / "inputs" / "responses")

    exp_a_run_id = args.exp_a_run
    if args.action == "smoke" and exp_a_run_id is None and not (exp_a_dir / "promoted.json").exists():
        exp_a_run_id = "smoke_01"

    runs_jsonl: Path | None = None
    if args.action in ("build", "smoke"):
        runs_jsonl = _resolve_runs_jsonl(run_dir, exp_a_dir=exp_a_dir, exp_a_run_id=exp_a_run_id)
        min_conds = args.min_conditions if args.min_conditions is not None else (3 if args.action == "smoke" else 4)
        include_sanity = bool(args.include_sanity or args.action == "smoke")
        build_info = build_komazawa_survey_kit(
            runs_jsonl=runs_jsonl,
            run_dir=run_dir,
            seed=args.seed,
            per_category=args.per_category,
            min_conditions=min_conds,
            include_sanity=include_sanity,
        )
        result: dict[str, Any] = {"action": args.action, "run_id": args.run_id, "build": build_info}

        if args.action == "smoke":
            sim_files = simulate_llm_raters_smoke(
                payload_path=Path(build_info["payload_path"]),
                responses_dir=responses_dir,
                num_raters=args.simulate_llm_raters,
                model=args.model,
            )
            agg_info = aggregate_komazawa_survey(
                responses_dir=responses_dir,
                blind_key_path=Path(build_info["blind_key_path"]),
                runs_jsonl=runs_jsonl,
                run_dir=run_dir,
            )
            result["simulated_files"] = [str(p) for p in sim_files]
            result["summary"] = {
                "evaluated_questions": agg_info["evaluated_questions"],
                "total_questions_ranked": agg_info["total_questions_ranked"],
                "kendall_w": agg_info["kendall_w"],
                "alignment": agg_info["alignment"],
            }
    else:
        # Aggregate mode: resolve runs_jsonl either from manifest upstream or exp_a_dir
        manifest = json.loads((run_dir / "run_manifest.json").read_text("utf-8"))
        upstream = next(
            (d for d in manifest.get("upstream_dependencies", []) if d.get("experiment") == exp_a_dir.name),
            None,
        )
        resolved_exp_a_id = exp_a_run_id or (upstream.get("run_id") if upstream else None)
        if resolved_exp_a_id is not None or (exp_a_dir / "promoted.json").exists():
            runs_jsonl = _resolve_runs_jsonl(run_dir, exp_a_dir=exp_a_dir, exp_a_run_id=resolved_exp_a_id)
        blind_key_path = run_dir / "internal" / "blind_key.json"
        agg_info = aggregate_komazawa_survey(
            responses_dir=responses_dir,
            blind_key_path=blind_key_path,
            runs_jsonl=runs_jsonl,
            run_dir=run_dir,
        )
        result = {
            "action": "aggregate",
            "run_id": args.run_id,
            "summary": {
                "is_smoke_simulation": agg_info["is_smoke_simulation"],
                "evaluated_questions": agg_info["evaluated_questions"],
                "total_questions_ranked": agg_info["total_questions_ranked"],
                "kendall_w": agg_info["kendall_w"],
                "alignment": agg_info["alignment"],
            },
        }
        if args.promote:
            if agg_info["is_smoke_simulation"] and not args.allow_smoke_promote:
                raise RuntimeError("Refusing to --promote simulated smoke responses; pass human responses or --allow-smoke-promote.")
            promote_run(experiment_dir, args.run_id)
            result["promoted"] = True

    if args.promote and args.action != "aggregate":
        raise RuntimeError("--promote is only supported after --action aggregate completes.")

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


if __name__ == "__main__":
    main()
