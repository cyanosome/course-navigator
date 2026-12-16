"""Stage 5 (`exp_c_notebooklm`) 12-Question Stratified Sampler & Input Pack Generator."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from eval.experiments.komazawa_gms_2026.cat1_gt.subject_catalog import SubjectCatalog
from eval.experiments.komazawa_gms_2026.exp_a_quant.benchmark_loader import (
    CAT1_DIR,
    CAT24_DIR,
    ExpAQuerySpec,
    load_combined_benchmark,
)
from eval.experiments.komazawa_gms_2026.run_lineage import record_upstream_dependency, register_artifact

MAIN_CATEGORIES: tuple[str, ...] = (
    "cat1_semantic",
    "cat2_attribute",
    "cat3_prereq",
    "cat4_alternative",
)

DEFAULT_BUNDLE_DIR = Path(__file__).resolve().parents[3] / "results" / "notebooklm_bundle_komazawa"


def select_12_questions(
    specs: Sequence[ExpAQuerySpec],
    *,
    per_category: int = 3,
    seed: int = 20261216,
    include_sanity: bool = False,
) -> list[ExpAQuerySpec]:
    """Deterministically sample `per_category` items from each main category (total 12)."""
    by_cat: dict[str, list[ExpAQuerySpec]] = defaultdict(list)
    for sp in specs:
        if sp.is_sanity and not include_sanity:
            continue
        by_cat[sp.category].append(sp)

    selected: list[ExpAQuerySpec] = []
    ordered_cats = list(MAIN_CATEGORIES) + ([c for c in sorted(by_cat) if c not in MAIN_CATEGORIES])
    for cat in ordered_cats:
        pool = sorted(by_cat.get(cat, []), key=lambda s: s.question_id)
        if not pool:
            continue
        if len(pool) <= per_category:
            selected.extend(pool)
        else:
            rng = random.Random(f"exp_c_sample:{seed}:{cat}")
            idxs = list(range(len(pool)))
            rng.shuffle(idxs)
            chosen = sorted(idxs[:per_category])
            selected.extend(pool[i] for i in chosen)
    return selected


def render_input_prompts_markdown(specs: Sequence[ExpAQuerySpec]) -> str:
    """Render ready-to-copy prompts for NotebookLM Web UI submission."""
    lines = [
        "# 実験 C: NotebookLM 投入用質問プロンプト集",
        "",
        "> 運用ガイド: ソース一覧（`komazawa_syllabi_part1〜3.md`・`komazawa_curriculum_and_requirements.md` 等）を登録した NotebookLM 上で、以下 1 問ずつ独立した新しいスレッドで質問し、出力全文を `inputs/notebooklm_responses.md` の対応セクションへ貼り付けてください。",
        "",
        "## 共通推奨プリフィックス（毎回またはチャット設定に付与）",
        "```text",
        "あなたは駒澤大学GMS学部の履修相談アドバイザーです。登録された2026年度シラバス・履修系統図・要覧ソースのみを根拠に回答してください。推薦する科目には必ず正確な科目名と6桁のシラバス番号（[XXXXXX]）を併記し、該当根拠が無い科目を推測で書かないでください。",
        "```",
        "",
    ]
    for idx, sp in enumerate(specs, start=1):
        prompt_text = sp.question
        if sp.completed_codes:
            prompt_text = f"{prompt_text}\n（※参考: 履修済みの科目コード一覧: {', '.join(sp.completed_codes)}）"
        lines.extend(
            [
                f"## {idx}. [{sp.question_id}] ({sp.category})",
                "```text",
                prompt_text,
                "```",
                "",
            ]
        )
    return "\n".join(lines) + "\n"


def render_responses_template_markdown(specs: Sequence[ExpAQuerySpec]) -> str:
    """Render sectioned Markdown template so researchers can paste NotebookLM answers cleanly."""
    lines = [
        "# NotebookLM 回答回収ファイル（実験 C）",
        "",
        "> 手順: 各 `## [question_id]` セクションの `<!-- PASTE_START -->` 〜 `<!-- PASTE_END -->` の間に、NotebookLM から返された回答全文をそのまま貼り付けてください。",
        "",
    ]
    for sp in specs:
        lines.extend(
            [
                f"## [{sp.question_id}]",
                f"- category: {sp.category}",
                f"- question: {sp.question}",
                "",
                "<!-- PASTE_START -->",
                "",
                "<!-- PASTE_END -->",
                "",
            ]
        )
    return "\n".join(lines) + "\n"


def prepare_notebooklm_run(
    run_dir: Path,
    catalog: SubjectCatalog,
    *,
    per_category: int = 3,
    seed: int = 20261216,
    cat1_dir: Path = CAT1_DIR,
    cat24_dir: Path = CAT24_DIR,
    cat1_run_id: str | None = None,
    cat24_run_id: str | None = None,
    exp_a_dir: Path | None = None,
    exp_a_run_id: str | None = None,
    smoke_sample: bool = False,
    bundle_dir: Path = DEFAULT_BUNDLE_DIR,
) -> dict[str, Any]:
    """Sample questions with SHA-256 lineage and write prompt sheet + response template."""
    if smoke_sample:
        if exp_a_dir is None or exp_a_run_id is None:
            raise ValueError("exp_a_dir and exp_a_run_id are required for smoke_sample preparation")
        smoke_q_path = record_upstream_dependency(
            run_dir,
            exp_a_dir,
            "smoke_sample_queries",
            upstream_run_id=exp_a_run_id,
        )
        all_specs = [ExpAQuerySpec.model_validate(x) for x in json.loads(smoke_q_path.read_text("utf-8"))]
        selected = select_12_questions(
            all_specs,
            per_category=per_category,
            seed=seed,
            include_sanity=True,
        )
    else:
        all_specs, _ = load_combined_benchmark(
            run_dir,
            catalog,
            cat1_dir=cat1_dir,
            cat24_dir=cat24_dir,
            cat1_run_id=cat1_run_id,
            cat24_run_id=cat24_run_id,
        )
        selected = select_12_questions(
            all_specs,
            per_category=per_category,
            seed=seed,
            include_sanity=False,
        )

    out_dir = run_dir / "outputs"
    in_dir = run_dir / "inputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    in_dir.mkdir(parents=True, exist_ok=True)

    specs_path = out_dir / "notebooklm_12_specs.json"
    specs_path.write_text(
        json.dumps([s.model_dump() for s in selected], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    register_artifact(
        run_dir,
        "notebooklm_12_specs",
        specs_path,
        metadata={"count": len(selected), "seed": seed, "per_category": per_category, "smoke_sample": smoke_sample},
    )

    prompts_path = out_dir / "notebooklm_input_prompts.md"
    prompts_path.write_text(render_input_prompts_markdown(selected), encoding="utf-8")
    register_artifact(run_dir, "notebooklm_input_prompts", prompts_path)

    resp_template_path = in_dir / "notebooklm_responses.md"
    if not resp_template_path.exists():
        resp_template_path.write_text(render_responses_template_markdown(selected), encoding="utf-8")

    bundle_files = sorted(p.name for p in bundle_dir.glob("*.md")) if bundle_dir.exists() else []
    return {
        "question_count": len(selected),
        "question_ids": [s.question_id for s in selected],
        "specs_path": str(specs_path),
        "prompts_path": str(prompts_path),
        "responses_template_path": str(resp_template_path),
        "bundle_dir": str(bundle_dir),
        "bundle_files": bundle_files,
    }
