"""Stage 5 (`exp_c_notebooklm / c_b_qual`) Blind Qualitative Kit & Aggregation Wrapper."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from eval.experiments.komazawa_gms_2026.exp_b_qual.aggregator import aggregate_komazawa_survey
from eval.experiments.komazawa_gms_2026.exp_b_qual.survey_kit import (
    build_komazawa_survey_kit,
    simulate_llm_raters_smoke,
)
from eval.experiments.komazawa_gms_2026.run_lineage import register_artifact
from eval.kansai_env import DEFAULT_EVAL_AGENT_MODEL


def build_c_b_blind_kit(
    *,
    run_dir: Path,
    slice_jsonl: Path,
    compare_conditions: Sequence[str] = ("A4_hybrid_graphrag_mcp",),
    seed: int = 20261216,
    min_conditions: int | None = None,
    include_sanity: bool = True,
) -> dict[str, Any]:
    """Filter `slice_jsonl` to NotebookLM + selected system condition(s) and build Stage 4 blind HTML/ZIP."""
    cb_dir = run_dir / "c_b_qual"
    cb_out = cb_dir / "outputs"
    cb_out.mkdir(parents=True, exist_ok=True)

    target_conds = {"NotebookLM", *compare_conditions}
    filtered_lines = [
        line
        for line in slice_jsonl.read_text("utf-8").splitlines()
        if line.strip() and str(json.loads(line).get("condition")) in target_conds
    ]
    cb_jsonl = cb_out / "c_b_input_runs.jsonl"
    cb_jsonl.write_text("\n".join(filtered_lines) + "\n", encoding="utf-8")

    effective_min = min_conditions if min_conditions is not None else len(target_conds)
    info = build_komazawa_survey_kit(
        runs_jsonl=cb_jsonl,
        run_dir=cb_dir,
        seed=seed,
        per_category=None,
        min_conditions=effective_min,
        include_sanity=include_sanity,
        register_in_manifest=False,
    )
    if (run_dir / "run_manifest.json").exists():
        register_artifact(run_dir, "c_b_input_runs", cb_jsonl)
        register_artifact(run_dir, "c_b_survey_html", Path(info["html_path"]))
        register_artifact(run_dir, "c_b_survey_zip", Path(info["zip_path"]))
        register_artifact(run_dir, "c_b_survey_payload_blinded", Path(info["payload_path"]))
    return {**info, "cb_jsonl_path": str(cb_jsonl), "conditions_included": sorted(target_conds)}


def run_c_b_smoke_raters(
    *,
    run_dir: Path,
    payload_path: Path,
    num_raters: int = 2,
    model: str = DEFAULT_EVAL_AGENT_MODEL,
) -> list[Path]:
    """Simulate blind human raters via Gemini API strictly for `c_b_qual` connectivity smoke checks."""
    responses_dir = run_dir / "c_b_qual" / "inputs" / "responses"
    return simulate_llm_raters_smoke(
        payload_path=payload_path,
        responses_dir=responses_dir,
        num_raters=num_raters,
        model=model,
    )


def aggregate_c_b_qual(
    *,
    run_dir: Path,
    responses_dir: Path | None = None,
) -> dict[str, Any]:
    """Aggregate blind qualitative responses comparing NotebookLM vs Course Navigator."""
    cb_dir = run_dir / "c_b_qual"
    eff_resp = responses_dir or (cb_dir / "inputs" / "responses")
    blind_key_path = cb_dir / "internal" / "blind_key.json"
    cb_jsonl = cb_dir / "outputs" / "c_b_input_runs.jsonl"

    summary = aggregate_komazawa_survey(
        responses_dir=eff_resp,
        blind_key_path=blind_key_path,
        runs_jsonl=cb_jsonl,
        run_dir=cb_dir,
        target_cond="A4_hybrid_graphrag_mcp",
        register_in_manifest=False,
    )
    if (run_dir / "run_manifest.json").exists():
        register_artifact(run_dir, "c_b_summary_json", cb_dir / "outputs" / "exp_b_summary.json")
        register_artifact(run_dir, "c_b_summary_md", cb_dir / "reports" / "exp_b_summary.md")
        register_artifact(run_dir, "c_b_quant_vs_qual_report", cb_dir / "reports" / "quant_vs_qual_report.md")
    return summary
