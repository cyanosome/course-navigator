"""3-Layer Edge Candidate Builder ("線") for Komazawa GMS Specialized Courses.

Builds edge candidates without vector-similarity heuristics:
  - Layer 1: Strict handbook-mandated sequential prerequisites ONLY (no title-number guessing).
  - Layer 2: Wide full-corpus syllabus citation scan across all 160 specialized courses
             (outputs matched sentence + surrounding context for GUI LLM / Gemini API judgment).
  - Layer 3: Same-instructor x Spring/Fall x syllabus text overlap scan to detect
             de facto semester-to-semester sequential course candidates.

Outputs:
  - `ingestion/data/parsed/university/komazawa/2026/gms_edge_candidates.json`
  - `experiments/exp04_komazawa_gms_2026/docs/gms_edge_candidates_for_llm.md`
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

from src.transformers.komazawa.title_normalizer import normalize_komazawa_title

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
REPO_ROOT = PROJECT_ROOT.parent

DEFAULT_MASTER_JSON = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "gms_specialized_courses_master.json"
DEFAULT_DETAIL_JSON = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "courses_detail.json"
DEFAULT_CANDIDATES_OUT = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "gms_edge_candidates.json"
DEFAULT_MARKDOWN_OUT = REPO_ROOT / "docs" / "reports" / "gms_edge_candidates_for_llm.md"

# Layer 1: Handbook-mandated sequential rules ONLY (no title-number auto-chaining)
GMS_STRICT_HANDBOOK_EDGES: list[dict[str, Any]] = [
    {
        "source_title": "Oral CommunicationⅡ",
        "target_title": "Oral CommunicationⅠ",
        "edge_type": "REQUIRES_PREREQUISITE",
        "is_mandatory": True,
        "evidence": "履修要項p.86明記: 「Oral CommunicationⅠ」の単位修得者のみ履修可能（未修得時は9月取消）",
    },
    {
        "source_title": "Oral CommunicationⅢ",
        "target_title": "Oral CommunicationⅡ",
        "edge_type": "REQUIRES_PREREQUISITE",
        "is_mandatory": True,
        "evidence": "履修要項p.86明記: 「Oral Communication Ⅱ」の単位修得者のみ履修可能",
    },
    {
        "source_title": "Written CommunicationⅡ",
        "target_title": "Written CommunicationⅠ",
        "edge_type": "REQUIRES_PREREQUISITE",
        "is_mandatory": True,
        "evidence": "履修要項p.86明記: 「Written CommunicationⅠ」の単位修得者のみ履修可能",
    },
    {
        "source_title": "Written CommunicationⅢ",
        "target_title": "Written CommunicationⅡ",
        "edge_type": "REQUIRES_PREREQUISITE",
        "is_mandatory": True,
        "evidence": "履修要項p.86明記: 「Written Communication Ⅱ」の単位修得者のみ履修可能（未修得時は9月取消）",
    },
    {
        "source_title": "International Communication Ⅱ",
        "target_title": "International CommunicationⅠ",
        "edge_type": "REQUIRES_PREREQUISITE",
        "is_mandatory": True,
        "evidence": "履修要項p.86明記: 「International CommunicationⅠ」の単位修得者のみ履修可能",
    },
    {
        "source_title": "入門演習a",
        "target_title": "基礎セミナーa",
        "edge_type": "REQUIRES_PREREQUISITE",
        "is_mandatory": True,
        "evidence": "履修要項p.84/系統図: 1年次 基礎セミナーa -> 2年次 入門演習a",
    },
    {
        "source_title": "入門演習b",
        "target_title": "基礎セミナーb",
        "edge_type": "REQUIRES_PREREQUISITE",
        "is_mandatory": True,
        "evidence": "履修要項p.84/系統図: 1年次 基礎セミナーb -> 2年次 入門演習b",
    },
    {
        "source_title": "応用演習a",
        "target_title": "入門演習a",
        "edge_type": "REQUIRES_PREREQUISITE",
        "is_mandatory": True,
        "evidence": "履修要項p.84/系統図: 2年次 入門演習a -> 3年次 応用演習a",
    },
    {
        "source_title": "応用演習b",
        "target_title": "入門演習b",
        "edge_type": "REQUIRES_PREREQUISITE",
        "is_mandatory": True,
        "evidence": "履修要項p.84/系統図: 2年次 入門演習b -> 3年次 応用演習b",
    },
    {
        "source_title": "卒業研究",
        "target_title": "応用演習a",
        "edge_type": "REQUIRES_PREREQUISITE",
        "is_mandatory": True,
        "evidence": "履修要項p.84明記: 「応用演習a」「応用演習b」「卒業研究」の3科目セット登録必須",
    },
    {
        "source_title": "卒業研究",
        "target_title": "応用演習b",
        "edge_type": "REQUIRES_PREREQUISITE",
        "is_mandatory": True,
        "evidence": "履修要項p.84明記: 「応用演習a」「応用演習b」「卒業研究」の3科目セット登録必須",
    },
]

_TEXT_FIELDS: tuple[str, ...] = (
    "description",
    "objectives",
    "notes",
    "work_outside_class",
    "evaluation_criteria",
    "schedule_raw",
)
_ROMAN_FULL_TRANS = str.maketrans(
    {
        "Ⅰ": "I",
        "Ⅱ": "II",
        "Ⅲ": "III",
        "Ⅳ": "IV",
        "Ⅴ": "V",
        "Ⅵ": "VI",
        "Ⅶ": "VII",
        "Ⅷ": "VIII",
        "Ⅸ": "IX",
        "Ⅹ": "X",
    }
)


_SEMINAR_SERIES_PREFIXES: tuple[str, ...] = (
    "新入生セミナー",
    "基礎セミナー",
    "入門演習",
    "応用演習",
    "卒業研究",
)


def _is_seminar_series_title(title: str) -> bool:
    norm = normalize_komazawa_title(title)
    return any(norm.startswith(p) for p in _SEMINAR_SERIES_PREFIXES)


def _norm_prose(text: str) -> str:
    """Normalize text for substring title detection while preserving sentence boundaries."""
    t = unicodedata.normalize("NFKC", text or "").translate(_ROMAN_FULL_TRANS)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？\n])", text or "")
    return [p.strip() for p in parts if p and p.strip()]


def _extract_instructors(detail: dict[str, Any]) -> set[str]:
    out: set[str] = set()
    for inst in detail.get("instructors") or []:
        name = inst.get("name", "") if isinstance(inst, dict) else str(inst)
        cleaned = re.sub(r"\s+", " ", name).strip()
        if cleaned:
            out.add(cleaned)
    return out


def _char_ngrams(text: str, n: int = 3) -> set[str]:
    compact = re.sub(r"[\s。、．，,.()（）「」『』\[\]・:：/]+", "", _norm_prose(text)).lower()
    if len(compact) < n:
        return {compact} if compact else set()
    return {compact[i : i + n] for i in range(len(compact) - n + 1)}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def build_edge_candidates(
    master_json_path: Path = DEFAULT_MASTER_JSON,
    detail_json_path: Path = DEFAULT_DETAIL_JSON,
) -> dict[str, Any]:
    """Build Layer 1 confirmed edges, Layer 2 citation candidates, and Layer 3 semester-overlap candidates."""
    master = json.loads(master_json_path.read_text(encoding="utf-8"))
    details = json.loads(detail_json_path.read_text(encoding="utf-8"))
    detail_by_code = {str(d.get("syllabus_id", "")).strip(): d for d in details}

    nodes = master.get("nodes", [])
    norm_to_canonical: dict[str, str] = {}
    title_to_instructors: dict[str, set[str]] = defaultdict(set)
    title_to_semesters: dict[str, set[str]] = defaultdict(set)
    title_to_text_blob: dict[str, list[str]] = defaultdict(list)

    # Search dictionary: (search_string_lower, canonical_title)
    search_terms: list[tuple[str, str]] = []
    seen_terms: set[tuple[str, str]] = set()

    for n in nodes:
        canon = n["canonical_title"]
        norm_to_canonical[normalize_komazawa_title(canon)] = canon

        # Register normalized prose forms of canonical title (and stripped old titles)
        candidates_for_title = [canon]
        for old in n.get("ineligible_old_courses") or []:
            if old.get("old_subject_name"):
                candidates_for_title.append(old["old_subject_name"])

        for cand in candidates_for_title:
            prose_form = _norm_prose(cand).lower()
            if len(prose_form) >= 4 and (prose_form, canon) not in seen_terms:
                seen_terms.add((prose_form, canon))
                search_terms.append((prose_form, canon))

        for off in n.get("offerings_2026") or []:
            code = off["rishu_code"]
            if off.get("term"):
                title_to_semesters[canon].add(off["term"])
            d = detail_by_code.get(code)
            if not d:
                continue
            for inst in _extract_instructors(d):
                title_to_instructors[canon].add(inst)
            blob = "\n".join(str(d.get(f) or "") for f in ("description", "objectives", "notes"))
            if blob.strip():
                title_to_text_blob[canon].append(blob)

    # Longest match first so shorter titles don't shadow longer overlapping titles
    search_terms.sort(key=lambda x: len(x[0]), reverse=True)

    # Layer 1: Strict handbook edges resolved to canonical titles
    layer1_edges: list[dict[str, Any]] = []
    for edge in GMS_STRICT_HANDBOOK_EDGES:
        src = norm_to_canonical.get(normalize_komazawa_title(edge["source_title"]), edge["source_title"])
        tgt = norm_to_canonical.get(normalize_komazawa_title(edge["target_title"]), edge["target_title"])
        src_inst = title_to_instructors.get(src, set())
        tgt_inst = title_to_instructors.get(tgt, set())
        layer1_edges.append(
            {
                "candidate_id": f"L1:{src}->{tgt}",
                "layer": "layer1_handbook_strict",
                "source_title": src,
                "target_title": tgt,
                "edge_type": edge["edge_type"],
                "is_mandatory": edge["is_mandatory"],
                "same_instructor": bool(src_inst & tgt_inst),
                "evidence": edge["evidence"],
            }
        )

    # Layer 2: Wide full-corpus syllabus citation scan
    pair_snippets: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    seen_snippet_keys: set[tuple[str, str, str, str]] = set()

    for n in nodes:
        src_title = n["canonical_title"]
        for off in n.get("offerings_2026") or []:
            code = off["rishu_code"]
            d = detail_by_code.get(code)
            if not d:
                continue
            src_insts = _extract_instructors(d)
            for field in _TEXT_FIELDS:
                raw_val = str(d.get(field) or "")
                if not raw_val.strip():
                    continue
                sentences = _split_sentences(raw_val)
                for idx, sent in enumerate(sentences):
                    sent_norm = _norm_prose(sent).lower()
                    matched_targets: list[str] = []
                    occupied_spans: list[tuple[int, int]] = []
                    for term_lower, tgt_title in search_terms:
                        if tgt_title == src_title:
                            continue
                        start = sent_norm.find(term_lower)
                        if start == -1:
                            continue
                        end = start + len(term_lower)
                        if any(s <= start and end <= e for s, e in occupied_spans):
                            continue
                        occupied_spans.append((start, end))
                        if tgt_title not in matched_targets:
                            matched_targets.append(tgt_title)

                    if not matched_targets:
                        continue

                    ctx_start = max(0, idx - 1)
                    ctx_end = min(len(sentences), idx + 2)
                    context_text = " ".join(sentences[ctx_start:ctx_end])

                    for tgt_title in matched_targets:
                        dedup_key = (src_title, tgt_title, field, sent[:100])
                        if dedup_key in seen_snippet_keys:
                            continue
                        seen_snippet_keys.add(dedup_key)
                        tgt_insts = title_to_instructors.get(tgt_title, set())
                        shared = sorted(src_insts & tgt_insts)
                        pair_snippets[(src_title, tgt_title)].append(
                            {
                                "rishu_code": code,
                                "source_field": field,
                                "matched_sentence": sent,
                                "context_text": context_text,
                                "same_instructor": bool(shared),
                                "shared_instructors": shared,
                            }
                        )

    layer2_candidates: list[dict[str, Any]] = []
    for (src_title, tgt_title), snippets in sorted(
        pair_snippets.items(),
        key=lambda kv: (not any(s["same_instructor"] for s in kv[1]), kv[0][0], kv[0][1]),
    ):
        shared_all = sorted({inst for s in snippets for inst in s["shared_instructors"]})
        layer2_candidates.append(
            {
                "candidate_id": f"L2:{src_title}->{tgt_title}",
                "layer": "layer2_syllabus_citation",
                "source_title": src_title,
                "target_title": tgt_title,
                "same_instructor": any(s["same_instructor"] for s in snippets),
                "shared_instructors": shared_all,
                "snippet_count": len(snippets),
                "snippets": snippets,
            }
        )

    # Layer 3: Same-instructor x Spring/Fall x Syllabus text overlap scan
    inst_courses: dict[str, list[str]] = defaultdict(list)
    for title, insts in title_to_instructors.items():
        for inst in insts:
            inst_courses[inst].append(title)

    layer1_pairs = {(e["source_title"], e["target_title"]) for e in layer1_edges}
    layer3_candidates: list[dict[str, Any]] = []
    seen_l3_pairs: set[tuple[str, str, str]] = set()

    for inst, titles in sorted(inst_courses.items()):
        uniq_titles = sorted(set(titles))
        if len(uniq_titles) < 2:
            continue
        spring_titles = [t for t in uniq_titles if "前期" in title_to_semesters.get(t, set())]
        fall_titles = [t for t in uniq_titles if "後期" in title_to_semesters.get(t, set())]
        for sp in spring_titles:
            for fl in fall_titles:
                if sp == fl:
                    continue
                if (fl, sp) in layer1_pairs or (sp, fl) in layer1_pairs:
                    continue
                if _is_seminar_series_title(sp) and _is_seminar_series_title(fl):
                    continue
                key = (inst, sp, fl)
                if key in seen_l3_pairs:
                    continue
                seen_l3_pairs.add(key)

                sp_blob = "\n".join(title_to_text_blob.get(sp, []))
                fl_blob = "\n".join(title_to_text_blob.get(fl, []))
                sim = round(_jaccard(_char_ngrams(sp_blob, 3), _char_ngrams(fl_blob, 3)), 4)

                sp_sents = set(_split_sentences(_norm_prose(sp_blob)))
                fl_sents = set(_split_sentences(_norm_prose(fl_blob)))
                shared_sentences = sorted(s for s in (sp_sents & fl_sents) if len(s) >= 12)[:5]

                layer3_candidates.append(
                    {
                        "candidate_id": f"L3:{inst}:{sp}->{fl}",
                        "layer": "layer3_same_instructor_semester_overlap",
                        "instructor": inst,
                        "spring_title": sp,
                        "fall_title": fl,
                        "text_trigram_jaccard": sim,
                        "shared_sentence_count": len(shared_sentences),
                        "shared_sentences": shared_sentences,
                        "spring_excerpt": _norm_prose(sp_blob)[:220],
                        "fall_excerpt": _norm_prose(fl_blob)[:220],
                    }
                )

    layer3_candidates.sort(key=lambda x: (-x["text_trigram_jaccard"], x["instructor"], x["spring_title"]))

    return {
        "summary": {
            "total_nodes": len(nodes),
            "layer1_strict_edges": len(layer1_edges),
            "layer2_citation_pairs": len(layer2_candidates),
            "layer2_same_instructor_pairs": sum(1 for c in layer2_candidates if c["same_instructor"]),
            "layer2_cross_instructor_pairs": sum(1 for c in layer2_candidates if not c["same_instructor"]),
            "layer3_semester_overlap_pairs": len(layer3_candidates),
        },
        "layer1_strict_edges": layer1_edges,
        "layer2_citation_candidates": layer2_candidates,
        "layer3_semester_overlap_candidates": layer3_candidates,
    }


def render_llm_review_markdown(payload: dict[str, Any]) -> str:
    s = payload["summary"]
    lines: list[str] = [
        "# 駒澤大学 GMS 専門教育科目「線（エッジ）」LLM意図判定用 候補一覧",
        "",
        "## サマリー",
        f"- 対象専門科目ノード数: **{s['total_nodes']} 科目**",
        f"- **Layer 1（要項明示の確定前提エッジ）**: **{s['layer1_strict_edges']} 件**",
        f"- **Layer 2（全シラバス他科目引用候補・トリガーフィルタ無し）**: **{s['layer2_citation_pairs']} ペア**（同一教員: **{s['layer2_same_instructor_pairs']}** / 他教員: **{s['layer2_cross_instructor_pairs']}**）",
        f"- **Layer 3（同一教員 × 前期/後期 × シラバス文章重なり候補）**: **{s['layer3_semester_overlap_pairs']} ペア**",
        "",
        "---",
        "",
        "## Layer 1: 要項明示の確定前提エッジ（タイトル番号推測なし）",
        "| Source (後続科目) | Target (前提科目) | Edge Type | 根拠 |",
        "| --- | --- | --- | --- |",
    ]
    for e in payload["layer1_strict_edges"]:
        lines.append(f"| `{e['source_title']}` | `{e['target_title']}` | `{e['edge_type']}` | {e['evidence']} |")

    lines.extend([
        "",
        "---",
        "",
        "## Layer 2: シラバス他科目引用候補（LLM判定用：原文＋前後文セット）",
        "> 判定ラベル候補: `REQUIRES_PREREQUISITE` / `RECOMMENDS_PREREQUISITE` / `COREQUISITE_OR_SERIES` / `INCOMPATIBLE_WITH` / `NONE`",
        "",
    ])
    for idx, c in enumerate(payload["layer2_citation_candidates"], start=1):
        inst_tag = f"同一教員({', '.join(c['shared_instructors'])})" if c["same_instructor"] else "他教員"
        lines.append(f"### L2-{idx:03d}: `{c['source_title']}` → 言及先 `{c['target_title']}` [{inst_tag}]")
        lines.append(f"- `candidate_id`: `{c['candidate_id']}`")
        for sn in c["snippets"][:3]:
            lines.append(f"- **[{sn['rishu_code']} / {sn['source_field']}]** {sn['context_text']}")
        lines.append("")

    lines.extend([
        "---",
        "",
        "## Layer 3: 同一教員 × 前期/後期 × シラバス文章重なり候補（実質的連続ノード走査）",
        "> 制度上は半期単体で履修可能でも、前期→後期で内容が連続・発展する可能性があるペアを判定してください。",
        "",
    ])
    for idx, c in enumerate(payload["layer3_semester_overlap_candidates"], start=1):
        lines.append(
            f"### L3-{idx:03d}: [{c['instructor']}] 前期 `{c['spring_title']}` → 後期 `{c['fall_title']}` (3-gram Jaccard=`{c['text_trigram_jaccard']}`)"
        )
        lines.append(f"- `candidate_id`: `{c['candidate_id']}`")
        if c["shared_sentences"]:
            lines.append(f"- **共通文言**: {' / '.join(c['shared_sentences'][:2])}")
        lines.append(f"- **前期抜粋**: {c['spring_excerpt']}")
        lines.append(f"- **後期抜粋**: {c['fall_excerpt']}")
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build 3-layer edge candidates and LLM review Markdown for Komazawa GMS.")
    parser.add_argument("--master-json", type=Path, default=DEFAULT_MASTER_JSON)
    parser.add_argument("--detail-json", type=Path, default=DEFAULT_DETAIL_JSON)
    parser.add_argument("--candidates-out", type=Path, default=DEFAULT_CANDIDATES_OUT)
    parser.add_argument("--markdown-out", type=Path, default=DEFAULT_MARKDOWN_OUT)
    args = parser.parse_args()

    payload = build_edge_candidates(args.master_json, args.detail_json)
    args.candidates_out.parent.mkdir(parents=True, exist_ok=True)
    args.candidates_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    md = render_llm_review_markdown(payload)
    args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_out.write_text(md, encoding="utf-8")
    print(f"Wrote candidates JSON: {args.candidates_out}")
    print(f"Wrote LLM review Markdown: {args.markdown_out}")
    print("Summary:", json.dumps(payload["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
