"""Gemini API & GUI-Compatible Edge Intent Classifier for Komazawa GMS.

Classifies Layer 2 (syllabus citation) and Layer 3 (same-instructor semester overlap)
candidates produced by `gms_edge_builder.py` into canonical edge types:
  - `REQUIRES_PREREQUISITE`
  - `RECOMMENDS_PREREQUISITE`
  - `COREQUISITE_OR_SERIES`
  - `INCOMPATIBLE_WITH`
  - `NONE`

Supports both:
  1. Direct Gemini API calls (`GEMINI_API_KEY`, `--limit` for minimal smoke checks, `--dry-run`)
  2. Validation/normalization of GUI-produced JSON judgments (`validate_judgments_payload`).
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_CANDIDATES_JSON = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "gms_edge_candidates.json"
DEFAULT_JUDGMENTS_OUT = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "gms_edge_llm_judgments.json"

EdgeLabel = Literal[
    "REQUIRES_PREREQUISITE",
    "RECOMMENDS_PREREQUISITE",
    "COREQUISITE_OR_SERIES",
    "INCOMPATIBLE_WITH",
    "NONE",
]


class EdgeJudgment(BaseModel):
    candidate_id: str
    layer: str
    source_title: str
    target_title: str
    edge_type: EdgeLabel
    confidence: float = Field(ge=0.0, le=1.0, default=0.8)
    reason: str
    evidence: str = ""
    same_instructor: bool = False


class EdgeJudgmentBatch(BaseModel):
    model: str
    judgments: list[EdgeJudgment]


def build_candidate_prompt(candidate: dict[str, Any]) -> str:
    """Build a deterministic classification prompt for a single Layer 2 or Layer 3 candidate."""
    layer = candidate.get("layer", "")
    if layer == "layer2_syllabus_citation":
        snippets_text = "\n".join(
            f"- [{sn['rishu_code']} / {sn['source_field']}] {sn['context_text']}"
            for sn in candidate.get("snippets", [])[:4]
        )
        return (
            "あなたは大学の履修設計アシスタントです。以下のシラバス抜粋から、"
            f"科目「{candidate['source_title']}」の担当教員が科目「{candidate['target_title']}」に対して"
            "どのような履修関係・意図を持っているかを1つ選んでJSONで返してください。\n"
            "ラベル候補:\n"
            "- REQUIRES_PREREQUISITE: 修得済み・履修済みが必須/限定条件\n"
            "- RECOMMENDS_PREREQUISITE: 事前または同年度の履修が望ましい・推奨\n"
            "- COREQUISITE_OR_SERIES: セット設計・同時履修・継続科目\n"
            "- INCOMPATIBLE_WITH: 同時履修不可・内容重複により履修不可\n"
            "- NONE: 単なる比較・話題言及であり履修エッジではない\n\n"
            f"同一教員か: {candidate.get('same_instructor')}\n"
            f"抜粋:\n{snippets_text}\n\n"
            'JSON形式: {"edge_type": "...", "confidence": 0.0-1.0, "reason": "日本語で簡潔に"}'
        )

    return (
        "あなたは大学の履修設計アシスタントです。同一教員が開講する前期・後期の2科目について、"
        "制度上は半期単体で履修可能でも、内容・シラバス文脈から実質的な連続ノード（前期→後期）と"
        "みなすべきかをJSONで判定してください。\n"
        f"教員: {candidate.get('instructor')}\n"
        f"前期科目 (target候補): {candidate.get('spring_title')}\n"
        f"後期科目 (source候補): {candidate.get('fall_title')}\n"
        f"3-gram重なり率: {candidate.get('text_trigram_jaccard')}\n"
        f"前期概要: {candidate.get('spring_excerpt')}\n"
        f"後期概要: {candidate.get('fall_excerpt')}\n\n"
        "ラベル候補: COREQUISITE_OR_SERIES（実質的な前期→後期連続）/ RECOMMENDS_PREREQUISITE / NONE\n"
        'JSON形式: {"edge_type": "...", "confidence": 0.0-1.0, "reason": "日本語で簡潔に"}'
    )


def call_gemini_classify(
    prompt: str,
    *,
    api_key: str,
    model: str = "gemini-2.5-flash",
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Call Gemini generateContent REST API and parse JSON response."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(url, json=body)
        resp.raise_for_status()
        data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


def classify_candidates(
    candidates_payload: dict[str, Any],
    *,
    api_key: str | None = None,
    model: str = "gemini-2.5-flash",
    limit: int | None = None,
    dry_run: bool = False,
) -> EdgeJudgmentBatch:
    """Classify Layer 2 and Layer 3 candidates via Gemini API (or dry-run)."""
    all_candidates = list(candidates_payload.get("layer2_citation_candidates", [])) + list(
        candidates_payload.get("layer3_semester_overlap_candidates", [])
    )
    if limit is not None:
        all_candidates = all_candidates[:limit]

    judgments: list[EdgeJudgment] = []
    for cand in all_candidates:
        is_l2 = cand.get("layer") == "layer2_syllabus_citation"
        src = cand["source_title"] if is_l2 else cand["fall_title"]
        tgt = cand["target_title"] if is_l2 else cand["spring_title"]
        evidence = (
            cand["snippets"][0]["matched_sentence"]
            if is_l2 and cand.get("snippets")
            else f"3-gram={cand.get('text_trigram_jaccard', 0.0)}"
        )

        if dry_run:
            judgments.append(
                EdgeJudgment(
                    candidate_id=cand["candidate_id"],
                    layer=cand["layer"],
                    source_title=src,
                    target_title=tgt,
                    edge_type="NONE",
                    confidence=0.0,
                    reason="dry_run",
                    evidence=evidence,
                    same_instructor=bool(cand.get("same_instructor", not is_l2)),
                )
            )
            continue

        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is required unless --dry-run is set.")

        prompt = build_candidate_prompt(cand)
        parsed = call_gemini_classify(prompt, api_key=api_key, model=model)
        judgments.append(
            EdgeJudgment(
                candidate_id=cand["candidate_id"],
                layer=cand["layer"],
                source_title=src,
                target_title=tgt,
                edge_type=parsed.get("edge_type", "NONE"),
                confidence=float(parsed.get("confidence", 0.7)),
                reason=str(parsed.get("reason", "")),
                evidence=evidence,
                same_instructor=bool(cand.get("same_instructor", not is_l2)),
            )
        )

    return EdgeJudgmentBatch(model="dry-run" if dry_run else model, judgments=judgments)


def validate_judgments_payload(raw_data: dict[str, Any]) -> EdgeJudgmentBatch:
    """Validate GUI-authored or API-generated judgments JSON against canonical schema."""
    return EdgeJudgmentBatch.model_validate(raw_data)


def main() -> None:
    parser = argparse.ArgumentParser(description="Classify Komazawa GMS edge candidates via Gemini API.")
    parser.add_argument("--candidates-json", type=Path, default=DEFAULT_CANDIDATES_JSON)
    parser.add_argument("--out", type=Path, default=DEFAULT_JUDGMENTS_OUT)
    parser.add_argument("--model", type=str, default=os.getenv("AGENT_MODEL", "gemini-2.5-flash"))
    parser.add_argument("--limit", type=int, default=None, help="Max candidates to classify (e.g. 2 for smoke check)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    payload = json.loads(args.candidates_json.read_text(encoding="utf-8"))
    batch = classify_candidates(
        payload,
        api_key=os.getenv("GEMINI_API_KEY"),
        model=args.model,
        limit=args.limit,
        dry_run=args.dry_run,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(batch.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote LLM judgments: {args.out} ({len(batch.judgments)} items, model={batch.model})")


if __name__ == "__main__":
    main()
