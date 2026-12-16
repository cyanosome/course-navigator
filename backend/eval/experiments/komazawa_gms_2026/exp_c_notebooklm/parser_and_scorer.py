"""Stage 5 (`exp_c_notebooklm / c_a_quant`) NotebookLM Response Parser & Quantitative Scorer."""

from __future__ import annotations

import json
import re
import statistics
import unicodedata
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eval.experiments.komazawa_gms_2026.cat1_gt.subject_catalog import SubjectCatalog
from eval.experiments.komazawa_gms_2026.exp_a_quant.benchmark_loader import ExpAQuerySpec
from eval.experiments.komazawa_gms_2026.exp_a_quant.metrics import (
    aggregate_exp_a_records,
    build_exp_a_lookups,
    score_exp_a_run,
)
from eval.experiments.komazawa_gms_2026.exp_a_quant.stats_and_audit import (
    paired_t_test,
    wilcoxon_signed_rank_p,
)
from eval.experiments.komazawa_gms_2026.run_lineage import register_artifact

_FW_DIGITS = str.maketrans("０１２３４５６７８９", "0123456789")
_SIX_DIGIT_CODE_RE = re.compile(r"(?<![\d-])(\d{6})(?![\d-])")
_SECTION_HEADER_RE = re.compile(r"^##\s+\[([^\]]+)\]\s*$", re.MULTILINE)
_EXCLUSION_LINE_HINTS = ("除外", "含めません", "含みません", "対象外", "履修済み", "既修得", "除いた", "除き")


def load_notebooklm_responses(
    inputs_dir: Path,
    *,
    expected_qids: Sequence[str] | None = None,
) -> tuple[dict[str, dict[str, Any]], bool]:
    """Load raw NotebookLM answers from `notebooklm_responses.json` or `notebooklm_responses.md`."""
    json_path = inputs_dir / "notebooklm_responses.json"
    md_path = inputs_dir / "notebooklm_responses.md"

    if json_path.exists():
        raw = json.loads(json_path.read_text("utf-8"))
        is_sim = bool(raw.get("is_smoke_simulation"))
        resp_map: dict[str, dict[str, Any]] = {}
        for qid, val in (raw.get("responses") or {}).items():
            if isinstance(val, str):
                resp_map[str(qid)] = {"answer": val, "error": None}
            else:
                resp_map[str(qid)] = {
                    "answer": str(val.get("answer") or ""),
                    "error": val.get("error"),
                }
        return resp_map, is_sim

    if not md_path.exists():
        raise FileNotFoundError(
            f"Neither {json_path} nor {md_path} found. Run --action prepare and paste NotebookLM responses."
        )

    text = md_path.read_text("utf-8")
    is_sim = "[SMOKE SIMULATION]" in text
    matches = list(_SECTION_HEADER_RE.finditer(text))
    resp_map = {}
    for idx, m in enumerate(matches):
        qid = m.group(1).strip()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        block = text[start:end].strip()

        paste_m = re.search(r"<!--\s*PASTE_START\s*-->(.*?)<!--\s*PASTE_END\s*-->", block, flags=re.DOTALL)
        if paste_m:
            body = paste_m.group(1).strip()
        else:
            body_lines = [
                ln
                for ln in block.splitlines()
                if not ln.strip().startswith("- category:") and not ln.strip().startswith("- question:")
            ]
            body = "\n".join(body_lines).strip()

        if expected_qids is None or qid in expected_qids:
            resp_map[qid] = {"answer": body, "error": None if body else "Empty NotebookLM response"}
    return resp_map, is_sim


def _norm_text(text: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).lower()


_CLAUSE_SPLIT_RE = re.compile(r"(?:[。\n]+|(?<=上で)[、,]|(?<=うえで)[、,]|(?<=除き)[、,]|(?<=除いて)[、,]|(?<=除くと)[、,]|(?<=除いた)[、,])")


def _split_clauses(text: str) -> list[str]:
    return [c.strip() for c in _CLAUSE_SPLIT_RE.split(text) if c.strip()]


def extract_notebooklm_citations(
    answer_text: str,
    *,
    sid_meta: Mapping[str, Mapping[str, Any]],
    catalog: SubjectCatalog,
    completed_codes: Sequence[str] = (),
) -> dict[str, Any]:
    """Deterministically extract verified IDs, title fallbacks, and hallucinated 6-digit IDs."""
    text_ascii = answer_text.translate(_FW_DIGITS)
    completed_set = {str(c) for c in completed_codes}
    clauses = _split_clauses(text_ascii)

    # Extract 6-digit IDs clause by clause (skipping completed_codes echoed inside an exclusion clause)
    verified_sids: list[str] = []
    unverified_sids: list[str] = []
    seen_sids: set[str] = set()
    seen_unv: set[str] = set()

    for clause in clauses:
        is_excl_clause = any(h in clause for h in _EXCLUSION_LINE_HINTS)
        for m in _SIX_DIGIT_CODE_RE.finditer(clause):
            code = m.group(1)
            if code in completed_set and is_excl_clause:
                continue
            if code in sid_meta:
                if code not in seen_sids:
                    seen_sids.add(code)
                    verified_sids.append(code)
            else:
                if code not in seen_unv:
                    seen_unv.add(code)
                    unverified_sids.append(code)

    matched_by_id_count = len(verified_sids)
    represented_subjects = {
        catalog.sid_to_subject_key[s]
        for s in verified_sids
        if s in catalog.sid_to_subject_key
    }

    # Title fallback: only scan non-exclusion clauses so "卒業研究は除外" is never counted as a violation
    rec_lines_norm = _norm_text(
        "\n".join(cl for cl in clauses if not any(h in cl for h in _EXCLUSION_LINE_HINTS))
    )

    # Longest-first subject title match among non-seminar subjects + seminar course names
    name_candidates: list[tuple[str, str, str]] = []
    for sub in catalog.subjects:
        if sub.syllabus_ids:
            name_candidates.append((_norm_text(sub.name), sub.subject_key, sub.syllabus_ids[0]))

    seminar_name_to_sid: dict[str, str] = {}
    for sid, meta in sid_meta.items():
        if sid in catalog.seminar_sids:
            nm = _norm_text(str(meta.get("subject_name") or ""))
            if nm and nm not in seminar_name_to_sid:
                seminar_name_to_sid[nm] = sid
    for nm, sid in seminar_name_to_sid.items():
        name_candidates.append((nm, f"__seminar__:{nm}", sid))

    name_candidates.sort(key=lambda x: len(x[0]), reverse=True)
    matched_by_name: list[tuple[int, str]] = []
    covered_spans: list[tuple[int, int]] = []
    for norm_nm, skey, rep_sid in name_candidates:
        if len(norm_nm) < 3:
            continue
        if skey in represented_subjects:
            continue
        pos = rec_lines_norm.find(norm_nm)
        if pos == -1:
            continue
        end = pos + len(norm_nm)
        if any(not (end <= s or pos >= e) for s, e in covered_spans):
            continue
        covered_spans.append((pos, end))
        represented_subjects.add(skey)
        if rep_sid not in seen_sids:
            seen_sids.add(rep_sid)
            matched_by_name.append((pos, rep_sid))

    matched_by_name.sort(key=lambda x: x[0])
    fallback_sids = [sid for _, sid in matched_by_name]
    all_cited = verified_sids + fallback_sids

    return {
        "cited_codes": all_cited,
        "verified_id_codes": verified_sids,
        "name_fallback_codes": fallback_sids,
        "unverified_codes": unverified_sids,
        "matched_by_id_count": matched_by_id_count,
        "matched_by_name_count": len(fallback_sids),
    }


def _load_latest_exp_a_slice(
    runs_jsonl: Path,
    target_qids: set[str],
    conditions: Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    latest: dict[tuple[str, str], dict[str, Any]] = {}
    allowed_conds = set(conditions) if conditions else None
    for line in runs_jsonl.read_text("utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        qid = str(rec["question_id"])
        cond = str(rec["condition"])
        if qid not in target_qids:
            continue
        if allowed_conds is not None and cond not in allowed_conds:
            continue
        # Latest record per (condition, qid) wins (handles --resume cleanly)
        latest[(cond, qid)] = rec
    return list(latest.values())


def score_and_compare_c_a(
    *,
    run_dir: Path,
    specs: Sequence[ExpAQuerySpec],
    responses_by_qid: Mapping[str, Mapping[str, Any]],
    exp_a_runs_jsonl: Path,
    courses: Sequence[Mapping[str, Any]],
    curriculum_graph: Mapping[str, Any],
    catalog: SubjectCatalog,
    reqs: Mapping[str, Any] | None = None,
    compare_conditions: Sequence[str] = (
        "A1_pure_graph_mcp",
        "A2_pure_vector_tool",
        "A3_vector_metadata_tool",
        "A4_hybrid_graphrag_mcp",
    ),
    is_smoke_simulation: bool = False,
    parent_manifest_register: bool = True,
) -> dict[str, Any]:
    """Score NotebookLM answers and compare on the identical question slice against Stage 3."""
    lookups = build_exp_a_lookups(courses, curriculum_graph, catalog, reqs)
    sid_meta = lookups["sid_meta"]
    spec_by_qid = {s.question_id: s for s in specs}
    target_qids = set(spec_by_qid.keys())

    nlm_records: list[dict[str, Any]] = []
    for sp in specs:
        raw = responses_by_qid.get(sp.question_id) or {"answer": "", "error": "Missing NotebookLM response"}
        ans = str(raw.get("answer") or "")
        err = raw.get("error")
        if err or not ans.strip():
            nlm_records.append(
                {
                    "condition": "NotebookLM",
                    "question_id": sp.question_id,
                    "category": sp.category,
                    "is_sanity": sp.is_sanity,
                    "question": sp.question,
                    "completed_codes": list(sp.completed_codes),
                    "answer": ans,
                    "cited_codes": [],
                    "cited_titles": [],
                    "unverified_codes": [],
                    "citation_extraction": {},
                    "error": err or "Empty NotebookLM response",
                    "timestamp": datetime.now(UTC).isoformat(),
                }
            )
            continue

        ext = extract_notebooklm_citations(
            ans,
            sid_meta=sid_meta,
            catalog=catalog,
            completed_codes=sp.completed_codes,
        )
        # For NotebookLM, "tool_grounded_rate" corresponds to verified corpus grounding rate
        # (verified existing syllabus_id + matched syllabus entries vs unverified hallucinated codes)
        m = score_exp_a_run(
            sp,
            cited_sids=ext["cited_codes"],
            unverified_sids=ext["unverified_codes"],
            tool_calls=[],
            lookups=lookups,
        )
        total_mentions = len(ext["cited_codes"]) + len(ext["unverified_codes"])
        corpus_ground_rate = (len(ext["cited_codes"]) / total_mentions) if total_mentions > 0 else 1.0
        m_dict = m.model_dump()
        m_dict["tool_grounded_rate"] = corpus_ground_rate
        m_dict["explicit_id_rate"] = (
            ext["matched_by_id_count"] / len(ext["cited_codes"]) if ext["cited_codes"] else 0.0
        )

        nlm_records.append(
            {
                "condition": "NotebookLM",
                "question_id": sp.question_id,
                "category": sp.category,
                "is_sanity": sp.is_sanity,
                "question": sp.question,
                "completed_codes": list(sp.completed_codes),
                "answer": ans,
                "cited_codes": ext["cited_codes"],
                "cited_titles": [sid_meta[c]["subject_name"] for c in ext["cited_codes"] if c in sid_meta],
                "unverified_codes": ext["unverified_codes"],
                "citation_extraction": ext,
                "metrics": m_dict,
                "is_smoke_simulation": is_smoke_simulation,
                "error": None,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        )

    exp_a_slice = _load_latest_exp_a_slice(exp_a_runs_jsonl, target_qids, compare_conditions)
    # Re-score Stage 3 slice consistently against exact same `specs` (handles dummy/updated GTs uniformly)
    rescored_slice: list[dict[str, Any]] = []
    for rec in exp_a_slice:
        if rec.get("error"):
            rescored_slice.append(rec)
            continue
        sp = spec_by_qid[str(rec["question_id"])]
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
        rescored_slice.append({**rec, "metrics": new_m.model_dump()})

    all_records = rescored_slice + nlm_records
    summary = aggregate_exp_a_records(all_records)

    # NotebookLM-specific extra diagnostics (hallucinations, explicit IDs)
    valid_nlm = [r for r in nlm_records if not r.get("error")]
    hallucination_total = sum(len(r.get("unverified_codes") or []) for r in valid_nlm)
    explicit_id_rates = [
        float((r.get("metrics") or {}).get("explicit_id_rate"))
        for r in valid_nlm
        if (r.get("metrics") or {}).get("explicit_id_rate") is not None
    ]

    # Paired statistical test: A4_hybrid_graphrag_mcp vs NotebookLM on the slice
    pair_stats: dict[str, Any] = {}
    by_pair = {(str(r["condition"]), str(r["question_id"])): r for r in all_records if not r.get("error")}
    for metric_key in ("ndcg_10", "condensed_ndcg_10", "recall_10"):
        diffs: list[float] = []
        for qid in sorted(target_qids):
            a4 = by_pair.get(("A4_hybrid_graphrag_mcp", qid))
            nlm = by_pair.get(("NotebookLM", qid))
            if not a4 or not nlm:
                continue
            va = (a4.get("metrics") or {}).get(metric_key)
            vn = (nlm.get("metrics") or {}).get(metric_key)
            if va is not None and vn is not None:
                diffs.append(float(va) - float(vn))
        if diffs:
            mean_d, p_t, dz = paired_t_test(diffs)
            p_w = wilcoxon_signed_rank_p(diffs)
            pair_stats[metric_key] = {
                "n_pairs": len(diffs),
                "mean_diff_a4_minus_nlm": mean_d,
                "cohens_dz": dz,
                "p_ttest": p_t,
                "p_wilcoxon": p_w,
            }

    ca_out_dir = run_dir / "c_a_quant" / "outputs"
    ca_rep_dir = run_dir / "c_a_quant" / "reports"
    ca_out_dir.mkdir(parents=True, exist_ok=True)
    ca_rep_dir.mkdir(parents=True, exist_ok=True)

    nlm_jsonl_path = ca_out_dir / "notebooklm_scored.jsonl"
    nlm_jsonl_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in nlm_records) + "\n",
        encoding="utf-8",
    )
    combined_slice_jsonl = ca_out_dir / "c_a_slice_comparison.jsonl"
    combined_slice_jsonl.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in all_records) + "\n",
        encoding="utf-8",
    )

    payload = {
        "is_smoke_simulation": is_smoke_simulation,
        "slice_question_ids": sorted(target_qids),
        "notebooklm_diagnostics": {
            "valid_answers": len(valid_nlm),
            "total_questions": len(specs),
            "hallucinated_id_total": hallucination_total,
            "mean_explicit_id_rate": statistics.fmean(explicit_id_rates) if explicit_id_rates else 0.0,
        },
        "summary": summary,
        "a4_vs_notebooklm_paired_tests": pair_stats,
    }
    summary_json_path = ca_out_dir / "c_a_summary.json"
    summary_json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary_md_path = ca_rep_dir / "c_a_summary.md"
    summary_md_path.write_text(_format_c_a_markdown(payload, nlm_records=nlm_records), encoding="utf-8")

    if parent_manifest_register and (run_dir / "run_manifest.json").exists():
        register_artifact(run_dir, "c_a_notebooklm_scored", nlm_jsonl_path)
        register_artifact(run_dir, "c_a_slice_comparison", combined_slice_jsonl)
        register_artifact(run_dir, "c_a_summary_json", summary_json_path)
        register_artifact(run_dir, "c_a_summary_md", summary_md_path)

    return payload


def _fmt(v: float | None, spec: str = ".3f") -> str:
    return "-" if v is None else format(v, spec)


def _format_c_a_markdown(payload: Mapping[str, Any], *, nlm_records: Sequence[Mapping[str, Any]]) -> str:
    lines = ["# 実験 C-a (`c_a_quant`): NotebookLM 対 本システム 同一スライス定量比較", ""]
    if payload.get("is_smoke_simulation"):
        lines.extend(
            [
                "> **[SMOKE SIMULATION]**: NotebookLM 応答は Gemini API によるドキュメント RAG 模擬出力です。"
                "パイプライン疎通確認専用であり、論文の本実験値としては使用しないでください。",
                "",
            ]
        )
    diag = payload["notebooklm_diagnostics"]
    lines.extend(
        [
            f"- 対象質問数: **{len(payload['slice_question_ids'])}** 問（有効回答: {diag['valid_answers']} 問）",
            f"- NotebookLM 未実在 6 桁コード（ハルシネーション）総数: **{diag['hallucinated_id_total']}** 件",
            f"- NotebookLM 明示 ID 併記率（残余は科目名フォールバック）: **{diag['mean_explicit_id_rate']:.1%}**",
            "",
            "## 全体比較（主設問スライス）",
            "| Condition | N | nDCG@10 | cond nDCG'@10 | Recall@10 | CSR@10 | PPC@10 | 1-PVR@10 | SemViol | Unverified |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for cond, st in payload["summary"].items():
        ov = st.get("overall") or {}
        lines.append(
            f"| {cond} | {ov.get('n', 0)} | {_fmt(ov.get('ndcg_10'))} | {_fmt(ov.get('condensed_ndcg_10'))} | "
            f"{_fmt(ov.get('recall_10'))} | {_fmt(ov.get('csr_10'))} | {_fmt(ov.get('ppc_10'))} | "
            f"{_fmt(ov.get('one_minus_pvr_10'))} | {_fmt(ov.get('seminar_violation_rate'))} | {_fmt(ov.get('unverified_rate'))} |"
        )

    lines.extend(["", "## `A4_hybrid_graphrag_mcp` 対 `NotebookLM` 対応あり検定"])
    p_tests = payload.get("a4_vs_notebooklm_paired_tests") or {}
    if p_tests:
        lines.extend(["| Metric | N | Mean Diff (A4 - NLM) | Cohen's dz | p (t-test) | p (Wilcoxon) |", "| :--- | ---: | ---: | ---: | ---: | ---: |"])
        for mk, st in p_tests.items():
            lines.append(
                f"| {mk} | {st['n_pairs']} | {_fmt(st['mean_diff_a4_minus_nlm'], '+.4f')} | "
                f"{_fmt(st['cohens_dz'], '+.3f')} | {_fmt(st['p_ttest'], '.5f')} | {_fmt(st['p_wilcoxon'], '.5f')} |"
            )
    else:
        lines.append("- ペア比較対象なし")

    lines.extend(["", "## 質問別 NotebookLM 引用・誤り内訳"])
    lines.extend(["| Question ID | Category | Cited (ID/Name) | Hallucinated IDs | Error |", "| :--- | :--- | ---: | ---: | :--- |"])
    for rec in nlm_records:
        ext = rec.get("citation_extraction") or {}
        id_cnt = ext.get("matched_by_id_count", 0)
        nm_cnt = ext.get("matched_by_name_count", 0)
        hall = ", ".join(rec.get("unverified_codes") or []) or "-"
        err = rec.get("error") or "-"
        lines.append(f"| {rec['question_id']} | {rec['category']} | {len(rec.get('cited_codes') or [])} ({id_cnt}/{nm_cnt}) | {hall} | {err} |")
    return "\n".join(lines) + "\n"
