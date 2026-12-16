"""Stage 5 (`exp_c_notebooklm`) Unified CLI: Prepare 12-Q -> Score C-a & Build C-b -> Aggregate C-b.

Examples (inside cn-eval-runner or host):
  Live E2E connectivity check (smoke_01):
    python -m experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.runner \\
      --run-id smoke_01 --exp-a-run smoke_01 --action smoke

  Production Step 1 (sample 12 questions + generate prompts/template):
    python -m experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.runner \\
      --run-id run_01 --action prepare

  Production Step 2 (after pasting NotebookLM answers into inputs/notebooklm_responses.md):
    python -m experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.runner \\
      --run-id run_01 --action score --compare-conditions A4_hybrid_graphrag_mcp

  Production Step 3 (aggregate C-b human ratings & promote):
    python -m experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.runner \\
      --run-id run_01 --action aggregate-qual --promote
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from experiments.exp04_komazawa_gms_2026.cat1_gt.subject_catalog import (
    DEFAULT_KOMAZAWA_DIR,
    build_subject_catalog,
)
from experiments.exp04_komazawa_gms_2026.exp_a_quant.benchmark_loader import CAT1_DIR, CAT24_DIR, ExpAQuerySpec
from experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.parser_and_scorer import (
    load_notebooklm_responses,
    score_and_compare_c_a,
)
from experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.qual_compare import (
    aggregate_c_b_qual,
    build_c_b_blind_kit,
    run_c_b_smoke_raters,
)
from experiments.exp04_komazawa_gms_2026.exp_c_notebooklm.sample_12 import (
    DEFAULT_BUNDLE_DIR,
    prepare_notebooklm_run,
)
from experiments.shared.run_lineage import (
    init_run_dir,
    promote_run,
    record_upstream_dependency,
)
from experiments.exp03_kansai_2026.scripts.kansai_agent_eval import _resolve_conditions
from experiments.shared.env import DEFAULT_EVAL_AGENT_MODEL, apply_eval_runtime_env, make_genai_client

SUITE_DIR = Path(__file__).resolve().parents[1]
EXPERIMENT_DIR = Path(__file__).resolve().parent
DEFAULT_EXP_A_DIR = SUITE_DIR / "exp_a_quant"


def _retrieve_bundle_excerpts(
    question: str,
    bundle_dir: Path,
    *,
    max_course_chunks: int = 28,
) -> str:
    """Lightweight chunk selector over NotebookLM markdown sources to emulate flat doc-RAG within API TPM budgets."""
    if not bundle_dir.exists():
        return ""
    tokens = [
        t
        for t in re.findall(r"[A-Za-z0-9ａ-ｚＡ-Ｚ一-龥ァ-ヶー]{2,}", question)
        if t not in {"履修", "科目", "授業", "教え", "あり", "でき", "選択", "一般", "講義", "専門"}
    ]
    scored_blocks: list[tuple[int, str]] = []
    for p in sorted(bundle_dir.glob("komazawa_syllabi_part*.md")):
        sections = p.read_text("utf-8").split("\n### ")
        for sec in sections[1:]:
            block = "### " + sec.strip()
            score = sum(block.count(tok) for tok in tokens)
            if score > 0:
                scored_blocks.append((score, block[:700]))
    scored_blocks.sort(key=lambda x: -x[0])
    chosen = [b for _, b in scored_blocks[:max_course_chunks]]

    cur_path = bundle_dir / "komazawa_curriculum_and_requirements.md"
    cur_excerpt = ""
    if cur_path.exists():
        cur_text = cur_path.read_text("utf-8")
        cur_excerpt = cur_text[:12000]

    parts: list[str] = []
    if cur_excerpt:
        parts.append("## 要覧・系統図抜粋\n" + cur_excerpt)
    if chosen:
        parts.append("## 関連シラバスチャンク\n" + "\n\n".join(chosen))
    return "\n\n".join(parts)


def simulate_notebooklm_smoke(
    *,
    specs: list[ExpAQuerySpec],
    inputs_dir: Path,
    bundle_dir: Path = DEFAULT_BUNDLE_DIR,
    model: str = DEFAULT_EVAL_AGENT_MODEL,
) -> Path:
    """Call Gemini API over flat NotebookLM markdown chunks to simulate NotebookLM responses for smoke checks."""
    apply_eval_runtime_env(model=model, temperature=0.2, enable_mcp=False)
    client = make_genai_client()
    responses: dict[str, Any] = {}

    for sp in specs:
        q_text = sp.question
        if sp.completed_codes:
            q_text = f"{q_text}\n（※参考: 履修済みの科目コード一覧: {', '.join(sp.completed_codes)}）"
        excerpts = _retrieve_bundle_excerpts(q_text, bundle_dir)
        prompt = (
            "あなたは登録されたテキスト資料（シラバス集および履修要覧・系統図テキスト）のみを参照して答える汎用ドキュメントRAGアシスタントです。\n"
            "以下の資料抜粋を参考に、学生の質問に日本語で回答してください。該当しそうな科目を挙げ、資料中に見当たれば [syllabus_id] を付記してください。\n\n"
            f"=== 質問 ===\n{q_text}\n\n"
            f"=== 資料抜粋 ===\n{excerpts[:24000]}"
        )
        res = client.models.generate_content(model=model, contents=prompt)
        responses[sp.question_id] = {
            "answer": (res.text or "").strip(),
            "error": None,
        }

    inputs_dir.mkdir(parents=True, exist_ok=True)
    out_path = inputs_dir / "notebooklm_responses.json"
    out_path.write_text(
        json.dumps(
            {
                "is_smoke_simulation": True,
                "simulator_model": model,
                "bundle_dir": str(bundle_dir),
                "responses": responses,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return out_path


def _parse_compare_conditions(raw: str) -> tuple[str, ...]:
    aliases = {
        "A1": "A1_pure_graph_mcp",
        "A2": "A2_pure_vector_tool",
        "A3": "A3_vector_metadata_tool",
        "A4": "A4_hybrid_graphrag_mcp",
    }
    out: list[str] = []
    for tok in raw.split(","):
        t = tok.strip()
        if not t:
            continue
        mapped = aliases.get(t, t)
        if mapped not in out:
            out.append(mapped)
    return tuple(out) if out else ("A4_hybrid_graphrag_mcp",)


def main(
    argv: list[str] | None = None,
    *,
    experiment_dir: Path = EXPERIMENT_DIR,
    cat1_dir: Path = CAT1_DIR,
    cat24_dir: Path = CAT24_DIR,
    exp_a_dir: Path = DEFAULT_EXP_A_DIR,
    bundle_dir: Path = DEFAULT_BUNDLE_DIR,
) -> dict[str, Any]:
    parser = argparse.ArgumentParser(description="Stage 5 (exp_c_notebooklm) CLI.")
    parser.add_argument("--run-id", type=str, required=True, help="Run ID under runs/<run_id>/")
    parser.add_argument(
        "--action",
        choices=("prepare", "score", "aggregate-qual", "smoke"),
        required=True,
    )
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_KOMAZAWA_DIR)
    parser.add_argument("--cat1-run", type=str, default=None)
    parser.add_argument("--cat24-run", type=str, default=None)
    parser.add_argument("--exp-a-run", type=str, default=None)
    parser.add_argument("--per-category", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument(
        "--compare-conditions",
        type=str,
        default="A4_hybrid_graphrag_mcp",
        help="Comma-separated Stage 3 condition(s) for C-b blind comparison (default: A4_hybrid_graphrag_mcp)",
    )
    parser.add_argument(
        "--c-a-conditions",
        type=str,
        default="A1,A2,A3,A4",
        help="Stage 3 condition(s) included in C-a quantitative table",
    )
    parser.add_argument("--simulate-llm-raters", type=int, default=2)
    parser.add_argument("--model", type=str, default=DEFAULT_EVAL_AGENT_MODEL)
    parser.add_argument("--smoke-sample", action="store_true")
    parser.add_argument("--promote", action="store_true")
    parser.add_argument("--allow-smoke-promote", action="store_true")
    args = parser.parse_args(argv)

    run_dir = init_run_dir(experiment_dir, args.run_id)
    exp_a_run_id = args.exp_a_run
    if args.action == "smoke" and exp_a_run_id is None and not (exp_a_dir / "promoted.json").exists():
        exp_a_run_id = "smoke_01"

    result: dict[str, Any] = {"action": args.action, "run_id": args.run_id}

    if args.action in ("prepare", "smoke"):
        catalog = build_subject_catalog(args.data_dir)
        prep_info = prepare_notebooklm_run(
            run_dir,
            catalog,
            per_category=args.per_category,
            seed=args.seed,
            cat1_dir=cat1_dir,
            cat24_dir=cat24_dir,
            cat1_run_id=args.cat1_run,
            cat24_run_id=args.cat24_run,
            exp_a_dir=exp_a_dir,
            exp_a_run_id=exp_a_run_id,
            smoke_sample=bool(args.smoke_sample or args.action == "smoke"),
            bundle_dir=bundle_dir,
        )
        result["prepare"] = prep_info

    if args.action in ("score", "smoke"):
        specs_path = run_dir / "outputs" / "notebooklm_12_specs.json"
        if not specs_path.exists():
            raise FileNotFoundError(f"{specs_path} not found. Run --action prepare first.")
        specs = [ExpAQuerySpec.model_validate(x) for x in json.loads(specs_path.read_text("utf-8"))]

        if args.action == "smoke":
            sim_resp_path = simulate_notebooklm_smoke(
                specs=specs,
                inputs_dir=run_dir / "inputs",
                bundle_dir=bundle_dir,
                model=args.model,
            )
            result["simulated_notebooklm_path"] = str(sim_resp_path)

        courses = json.loads((args.data_dir / "gms_specialized_courses_detail.json").read_text("utf-8"))
        graph = json.loads((args.data_dir / "curriculum_group_graph.json").read_text("utf-8"))
        reqs = json.loads((args.data_dir / "bulletin_gms_requirements.json").read_text("utf-8"))
        catalog = build_subject_catalog(args.data_dir)

        responses_by_qid, is_sim = load_notebooklm_responses(
            run_dir / "inputs",
            expected_qids=[s.question_id for s in specs],
        )
        exp_a_runs_jsonl = record_upstream_dependency(
            run_dir,
            exp_a_dir,
            "eval_results",
            upstream_run_id=exp_a_run_id,
        )
        c_a_conds = _resolve_conditions(args.c_a_conditions)
        c_a_payload = score_and_compare_c_a(
            run_dir=run_dir,
            specs=specs,
            responses_by_qid=responses_by_qid,
            exp_a_runs_jsonl=exp_a_runs_jsonl,
            courses=courses,
            curriculum_graph=graph,
            catalog=catalog,
            reqs=reqs,
            compare_conditions=c_a_conds,
            is_smoke_simulation=is_sim,
        )
        result["c_a_quant"] = {
            "notebooklm_diagnostics": c_a_payload["notebooklm_diagnostics"],
            "conditions": list(c_a_payload["summary"]),
        }

        cb_conds = _parse_compare_conditions(args.compare_conditions)
        cb_info = build_c_b_blind_kit(
            run_dir=run_dir,
            slice_jsonl=run_dir / "c_a_quant" / "outputs" / "c_a_slice_comparison.jsonl",
            compare_conditions=cb_conds,
            seed=args.seed,
            include_sanity=bool(args.smoke_sample or args.action == "smoke"),
        )
        result["c_b_build"] = {
            "questions_included": cb_info["questions_included"],
            "zip_path": cb_info["zip_path"],
            "conditions_included": cb_info["conditions_included"],
        }

        if args.action == "smoke":
            sim_raters = run_c_b_smoke_raters(
                run_dir=run_dir,
                payload_path=Path(cb_info["payload_path"]),
                num_raters=args.simulate_llm_raters,
                model=args.model,
            )
            cb_summary = aggregate_c_b_qual(run_dir=run_dir)
            result["c_b_simulated_raters"] = [str(p) for p in sim_raters]
            result["c_b_qual"] = {
                "evaluated_questions": cb_summary["evaluated_questions"],
                "kendall_w": cb_summary["kendall_w"],
                "win_rates": {k: v["win_rate"] for k, v in cb_summary["conditions"].items()},
            }

    if args.action == "aggregate-qual":
        cb_summary = aggregate_c_b_qual(run_dir=run_dir)
        result["c_b_qual"] = {
            "is_smoke_simulation": cb_summary["is_smoke_simulation"],
            "evaluated_questions": cb_summary["evaluated_questions"],
            "kendall_w": cb_summary["kendall_w"],
            "win_rates": {k: v["win_rate"] for k, v in cb_summary["conditions"].items()},
        }
        if args.promote:
            if cb_summary["is_smoke_simulation"] and not args.allow_smoke_promote:
                raise RuntimeError(
                    "Refusing to --promote simulated NotebookLM / LLM rater responses; pass human results or --allow-smoke-promote."
                )
            promote_run(experiment_dir, args.run_id)
            result["promoted"] = True

    if args.promote and args.action != "aggregate-qual":
        raise RuntimeError("--promote is only supported with --action aggregate-qual.")

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


if __name__ == "__main__":
    main()
