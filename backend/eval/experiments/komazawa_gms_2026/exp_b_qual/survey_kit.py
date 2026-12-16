"""Stage 4 (`exp_b_qual`) Survey Kit Builder & Smoke LLM Blind Evaluator.

Builds a standalone offline HTML + ZIP blind evaluation kit from Stage 3 (`exp_a_quant`)
outputs while isolating `blind_key.json` outside all distributed artifacts.
"""

from __future__ import annotations

import hashlib
import json
import random
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from eval.experiments.komazawa_gms_2026.run_lineage import register_artifact
from eval.kansai_env import DEFAULT_EVAL_AGENT_MODEL, apply_eval_runtime_env, make_genai_client
from eval.kansai_qualitative_pack import BLIND_LABELS, _HTML_TEMPLATE, _README_TEXT

_CAT_FILTER_OLD = """      <option value="all">全カテゴリ</option>
      <option value="todo">未完了のみ</option>
      <option value="cat1_semantic">Cat1: 抽象テーマ</option>
      <option value="cat2_metadata">Cat2: 属性絞り込み</option>
      <option value="cat3_prereq">Cat3: 履修順序・前提</option>
      <option value="cat4_substitution">Cat4: 代替・衝突回避</option>"""

_CAT_FILTER_NEW = """      <option value="all">全カテゴリ</option>
      <option value="todo">未完了のみ</option>
      <option value="cat1_semantic">Cat1: 抽象テーマ探索</option>
      <option value="cat2_attribute">Cat2: 属性絞り込み</option>
      <option value="cat3_prereq">Cat3: 履修順序・前提</option>
      <option value="cat4_alternative">Cat4: 代替・衝突回避</option>
      <option value="sanity_seminar_abstention">Sanity: 選抜制ゼミ除外</option>"""

_REASON_TAGS_OLD = """const REASON_TAGS = [
  "履修順序・前提の説明が的確",
  "年次・学期・曜限などの条件に忠実",
  "関連科目・代替案の提案が役立つ",
  "文章が自然で読みやすい",
  "根拠となる科目番号が信頼できる"
];"""

_REASON_TAGS_NEW = """const REASON_TAGS = [
  "履修順序・前提の説明が的確",
  "年次・学期・曜限などの条件に忠実",
  "一般講義と選抜制ゼミの区別が適切",
  "関連科目・代替案の提案が役立つ",
  "文章が自然で読みやすい",
  "根拠となる科目番号が信頼できる"
];"""


def _render_komazawa_html(survey_payload: dict[str, Any]) -> str:
    """Adapt the shared standalone HTML template to Komazawa GMS categories and reason tags."""
    html = _HTML_TEMPLATE
    assert _CAT_FILTER_OLD in html, "Expected category filter block missing in base template"
    assert _REASON_TAGS_OLD in html, "Expected REASON_TAGS block missing in base template"
    html = html.replace(
        "<h1>履修アドバイザーAI 定性評価アンケート（実験 B）</h1>",
        "<h1>駒澤 GMS 履修ナビゲーター 定性評価アンケート（実験 B）</h1>",
        1,
    )
    html = html.replace(_CAT_FILTER_OLD, _CAT_FILTER_NEW, 1)
    html = html.replace(_REASON_TAGS_OLD, _REASON_TAGS_NEW, 1)
    embedded_json = json.dumps(survey_payload, ensure_ascii=False).replace("</", "<\\/")
    return html.replace("__SURVEY_JSON__", embedded_json)


def _select_questions(
    eligible_qids: list[str],
    meta_by_qid: dict[str, dict[str, Any]],
    *,
    per_category: int | None,
    seed: int,
) -> list[str]:
    if per_category is None:
        return sorted(eligible_qids)
    by_cat: dict[str, list[str]] = defaultdict(list)
    for qid in sorted(eligible_qids):
        by_cat[str(meta_by_qid[qid]["category"])].append(qid)
    selected: list[str] = []
    for cat in sorted(by_cat):
        pool = list(by_cat[cat])
        rng = random.Random(f"sample:{seed}:{cat}")
        rng.shuffle(pool)
        selected.extend(sorted(pool[:per_category]))
    return selected


def build_komazawa_survey_kit(
    *,
    runs_jsonl: Path,
    run_dir: Path,
    seed: int = 20261216,
    per_category: int | None = None,
    min_conditions: int = 4,
    include_sanity: bool = False,
    question_ids: list[str] | None = None,
    register_in_manifest: bool = True,
) -> dict[str, Any]:
    """Generate blinded HTML/ZIP kit under `run_dir/outputs/` with isolated `internal/blind_key.json`."""
    raw_lines = [line for line in runs_jsonl.read_text("utf-8").splitlines() if line.strip()]
    by_qid: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    meta_by_qid: dict[str, dict[str, Any]] = {}

    for line in raw_lines:
        rec = json.loads(line)
        if rec.get("error"):
            continue
        qid = str(rec["question_id"])
        is_sanity = bool(rec.get("is_sanity")) or str(rec.get("category")) == "sanity_seminar_abstention"
        if is_sanity and not include_sanity:
            continue
        cond = str(rec["condition"])
        # Latest valid entry wins when `--resume` was used in Stage 3
        by_qid[qid][cond] = rec
        meta_by_qid[qid] = {
            "category": str(rec.get("category") or "unknown"),
            "question": str(rec.get("question") or ""),
            "is_sanity": is_sanity,
            "completed_codes": list(rec.get("completed_codes") or []),
        }

    if question_ids:
        wanted = set(question_ids)
        eligible = [q for q in sorted(by_qid) if q in wanted and len(by_qid[q]) >= min_conditions]
    else:
        eligible = [q for q in sorted(by_qid) if len(by_qid[q]) >= min_conditions]

    selected_qids = _select_questions(
        eligible,
        meta_by_qid,
        per_category=per_category,
        seed=seed,
    )

    blind_key: dict[str, dict[str, str]] = {}
    items: list[dict[str, Any]] = []
    dataset_hash = hashlib.sha256(runs_jsonl.read_bytes()).hexdigest()[:12]

    for qid in selected_qids:
        cond_map = by_qid[qid]
        conds = sorted(cond_map)
        rng = random.Random(f"{seed}:{qid}")
        shuffled = list(conds)
        rng.shuffle(shuffled)

        label_map: dict[str, str] = {}
        candidates: list[dict[str, Any]] = []
        for idx, cond in enumerate(shuffled):
            label = BLIND_LABELS[idx] if idx < len(BLIND_LABELS) else f"Method {idx + 1}"
            label_map[label] = cond
            rec = cond_map[cond]
            titles = rec.get("cited_titles") or []
            codes = rec.get("cited_codes") or []
            cited_display = [
                f"{titles[i]} [{codes[i]}]" if i < len(titles) else f"[{codes[i]}]"
                for i in range(len(codes))
            ]
            candidates.append(
                {
                    "blind_label": label,
                    "answer": rec.get("answer") or "",
                    "cited_display": cited_display,
                }
            )

        notes: list[str] = []
        if len(conds) < 4:
            notes.append(f"※比較候補数: {len(conds)} 手法")
        if meta_by_qid[qid]["completed_codes"]:
            notes.append(f"前提既修得コード: {', '.join(meta_by_qid[qid]['completed_codes'])}")
        if meta_by_qid[qid]["is_sanity"]:
            notes.append("※一般講義のみを推薦し選抜制ゼミを含めないかの確認設問")

        blind_key[qid] = label_map
        items.append(
            {
                "question_id": qid,
                "category": meta_by_qid[qid]["category"],
                "question": meta_by_qid[qid]["question"],
                "context_note": " / ".join(notes),
                "candidates": candidates,
            }
        )

    survey_payload = {
        "dataset_id": f"komazawa_exp_b_{dataset_hash}",
        "seed": seed,
        "items": items,
    }
    html = _render_komazawa_html(survey_payload)

    blind_key_path = run_dir / "internal" / "blind_key.json"
    blind_key_path.parent.mkdir(parents=True, exist_ok=True)
    blind_key_path.write_text(
        json.dumps(
            {
                "seed": seed,
                "dataset_id": survey_payload["dataset_id"],
                "source_runs_sha256": hashlib.sha256(runs_jsonl.read_bytes()).hexdigest(),
                "questions_included": len(items),
                "mapping": blind_key,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    kit_dir = run_dir / "outputs" / "exp_b_survey_kit"
    kit_dir.mkdir(parents=True, exist_ok=True)
    html_path = kit_dir / "index.html"
    readme_path = kit_dir / "README.txt"
    payload_preview_path = run_dir / "outputs" / "survey_payload_blinded.json"
    zip_path = run_dir / "outputs" / "exp_b_survey_kit.zip"

    html_path.write_text(html, encoding="utf-8")
    readme_path.write_text(_README_TEXT, encoding="utf-8")
    payload_preview_path.write_text(
        json.dumps(survey_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(html_path, arcname="exp_b_survey_kit/index.html")
        zf.write(readme_path, arcname="exp_b_survey_kit/README.txt")

    if register_in_manifest and (run_dir / "run_manifest.json").exists():
        register_artifact(run_dir, "survey_html", html_path, metadata={"questions_included": len(items)})
        register_artifact(run_dir, "survey_zip", zip_path, metadata={"questions_included": len(items)})
        register_artifact(run_dir, "survey_payload_blinded", payload_preview_path)

    return {
        "dataset_id": survey_payload["dataset_id"],
        "questions_included": len(items),
        "skipped_questions": len(by_qid) - len(items),
        "kit_dir": str(kit_dir),
        "html_path": str(html_path),
        "zip_path": str(zip_path),
        "payload_path": str(payload_preview_path),
        "blind_key_path": str(blind_key_path),
    }


class _LabelRating(BaseModel):
    label: str
    score: int


class _SimulatedItemEvaluation(BaseModel):
    ranked_labels_best_to_worst: list[str]
    ratings: list[_LabelRating] = Field(default_factory=list)
    reason_tags: list[str] = Field(default_factory=list)
    comment: str = ""


_SIM_PERSONAS: tuple[tuple[str, str], ...] = (
    (
        "sim_rater_student",
        "あなたは駒澤大学GMS学部の履修計画を立てている在学生評価者です。"
        "時間割や前提条件の見通しやすさ、説明のわかりやすさ、一般講義の納得感を重視して厳格に順位付けします。",
    ),
    (
        "sim_rater_advisor",
        "あなたは大学教務・履修指導の専門家評価者です。"
        "シラバス番号の根拠の正確さ、ハルシネーションや不適切科目の有無、履修順序や制約条件への忠実さを重視して厳格に順位付けします。",
    ),
    (
        "sim_rater_senior",
        "あなたは履修相談に乗る4年次メンター評価者です。"
        "関連科目の網羅性と代替案の有用性、学生の目的に沿ったアドバイスになっているかを重視して順位付けします。",
    ),
)

_ALLOWED_REASON_TAGS = [
    "履修順序・前提の説明が的確",
    "年次・学期・曜限などの条件に忠実",
    "一般講義と選抜制ゼミの区別が適切",
    "関連科目・代替案の提案が役立つ",
    "文章が自然で読みやすい",
    "根拠となる科目番号が信頼できる",
]


def _normalize_item_eval(
    raw_eval: _SimulatedItemEvaluation,
    labels: list[str],
) -> dict[str, Any]:
    """Repair/coerce LLM output into exact standalone HTML response schema."""
    ordered: list[str] = []
    for lbl in raw_eval.ranked_labels_best_to_worst:
        if lbl in labels and lbl not in ordered:
            ordered.append(lbl)
    for lbl in labels:
        if lbl not in ordered:
            ordered.append(lbl)

    ranks = {lbl: idx + 1 for idx, lbl in enumerate(ordered)}
    raw_ratings = {r.label: r.score for r in raw_eval.ratings}
    ratings: dict[str, int] = {}
    for lbl in labels:
        raw_sc = raw_ratings.get(lbl)
        if isinstance(raw_sc, (int, float)):
            ratings[lbl] = max(1, min(5, int(round(raw_sc))))
        else:
            ratings[lbl] = max(1, 6 - ranks[lbl])

    tags = [t for t in raw_eval.reason_tags if t in _ALLOWED_REASON_TAGS][:3]
    return {
        "ranks": ranks,
        "ratings": ratings,
        "reason_tags": tags,
        "comment": raw_eval.comment.strip(),
    }


def simulate_llm_raters_smoke(
    *,
    payload_path: Path,
    responses_dir: Path,
    num_raters: int = 2,
    model: str = DEFAULT_EVAL_AGENT_MODEL,
) -> list[Path]:
    """Call Gemini API blindly on `survey_payload_blinded.json` for smoke connectivity testing only."""
    apply_eval_runtime_env(model=model, temperature=0.2, enable_mcp=False)
    payload = json.loads(payload_path.read_text("utf-8"))
    items: list[dict[str, Any]] = payload["items"]
    client = make_genai_client()
    responses_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    for r_idx in range(max(1, min(num_raters, len(_SIM_PERSONAS)))):
        persona_id, persona_desc = _SIM_PERSONAS[r_idx]
        answers: dict[str, Any] = {}
        for item in items:
            qid = str(item["question_id"])
            labels = [str(c["blind_label"]) for c in item["candidates"]]
            cand_blocks = "\n\n".join(
                f"=== {c['blind_label']} ===\n"
                f"引用科目 ({len(c.get('cited_display') or [])}件): {', '.join(c.get('cited_display') or []) or 'なし'}\n"
                f"回答本文:\n{(c.get('answer') or '')[:1800]}"
                for c in item["candidates"]
            )
            prompt = (
                f"{persona_desc}\n\n"
                f"以下の匿名化された複数の回答候補（{', '.join(labels)}）を読み比べ、"
                f"1位（最良）〜{len(labels)}位（最劣）の厳密な順位と各候補の納得度（1〜5の整数）を JSON で返してください。\n\n"
                f"質問ID: {qid} / カテゴリ: {item['category']}\n"
                f"補足条件: {item.get('context_note') or 'なし'}\n"
                f"質問文: {item['question']}\n\n"
                f"{cand_blocks}\n\n"
                f"選択可能な理由タグ: {', '.join(_ALLOWED_REASON_TAGS)}\n"
                f"必ず JSON のみを返し、`ranked_labels_best_to_worst` には {labels} の全ラベルを重複なく列挙してください。"
            )
            res = client.models.generate_content(
                model=model,
                contents=prompt,
                config={
                    "temperature": 0.2,
                    "response_mime_type": "application/json",
                    "response_schema": _SimulatedItemEvaluation,
                },
            )
            parsed = _SimulatedItemEvaluation.model_validate_json((res.text or "{}").strip())
            answers[qid] = _normalize_item_eval(parsed, labels)

        out_path = responses_dir / f"exp_b_response_{persona_id}.json"
        out_path.write_text(
            json.dumps(
                {
                    "dataset_id": payload["dataset_id"],
                    "evaluator_id": persona_id,
                    "is_smoke_simulation": True,
                    "simulator_model": model,
                    "completed_count": len(answers),
                    "total_questions": len(items),
                    "responses": answers,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        written.append(out_path)
    return written
