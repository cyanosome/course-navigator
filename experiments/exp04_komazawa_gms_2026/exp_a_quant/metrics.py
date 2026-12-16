"""Stage 3 (`exp_a_quant`) Evaluation Metrics (Deep Research §3, §5, §6 compliant)."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel

from experiments.exp04_komazawa_gms_2026.cat1_gt.subject_catalog import SubjectCatalog, is_seminar_name
from experiments.exp04_komazawa_gms_2026.exp_a_quant.benchmark_loader import ExpAQuerySpec
from experiments.shared.metrics_base import (
    bpref,
    condensed_ndcg_at_k,
    deduplicate_by_subject,
    forbidden_at_k,
    judged_at_k,
    match_semester,
    match_year,
    mean_defined,
    ndcg_at_k,
    ppc_at_k,
    recall_at_k,
    residual_at_k,
    seminar_violation_rate,
)

_SIX_DIGIT_RE = re.compile(r"\b\d{6}\b")


class ExpARunMetrics(BaseModel):
    recall_10: float | None = None
    ndcg_10: float | None = None
    condensed_ndcg_10: float | None = None
    judged_10: float | None = None
    residual_10: float | None = None
    bpref_ref: float | None = None
    precision_10: float | None = None
    f1_10: float | None = None
    mrr: float | None = None
    exact_match: float | None = None
    csr_10: float | None = None
    ppc_10: float | None = None
    pvr_10: float | None = None
    one_minus_pvr_10: float | None = None
    forbidden_count: int = 0
    eligible_rate: float | None = None
    seminar_violation_rate: float | None = None
    unverified_count: int = 0
    unverified_rate: float = 0.0
    tool_grounded_rate: float = 1.0
    empty_cited: int = 0
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tool_call_count: int = 0
    latency_ms: int = 0


def build_exp_a_lookups(
    courses: Sequence[Mapping[str, Any]],
    curriculum_graph: Mapping[str, Any],
    catalog: SubjectCatalog,
    reqs: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build unified Komazawa GMS lookups supporting both :Course and :Subject evaluation."""
    sid_meta: dict[str, dict[str, Any]] = {str(c["syllabus_id"]): dict(c) for c in courses}

    if reqs:
        for m in reqs.get("courses", []):
            rt = str(m.get("requirement_type") or "")
            for s in m.get("matched_syllabus_ids", []):
                sid = str(s)
                if sid in sid_meta and rt:
                    sid_meta[sid]["req_type"] = rt

    name_to_skey = {s.name: s.subject_key for s in catalog.subjects}
    subject_prereq_reqs: dict[str, set[str]] = defaultdict(set)
    for e in curriculum_graph.get("course_edges", []):
        if e.get("edge_type") == "REQUIRES_PREREQUISITE":
            src_k = name_to_skey.get(str(e.get("source_name") or ""))
            tgt_k = name_to_skey.get(str(e.get("target_name") or ""))
            if src_k and tgt_k:
                subject_prereq_reqs[src_k].add(tgt_k)

    return {
        "sid_meta": sid_meta,
        "sid_to_subject_key": dict(catalog.sid_to_subject_key),
        "seminar_sids": set(catalog.seminar_sids),
        "subject_prereq_reqs": {k: sorted(v) for k, v in subject_prereq_reqs.items()},
    }


def _dedupe_preserve_order(items: Sequence[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _extract_sids_from_tool_calls(tool_calls: Sequence[Mapping[str, Any]]) -> set[str]:
    seen: set[str] = set()
    for tc in tool_calls:
        blob = json.dumps(tc.get("result_summary") or "", ensure_ascii=False)
        for m in _SIX_DIGIT_RE.findall(blob):
            seen.add(m)
    return seen


def cat2_csr_at_k(
    ranked_sids: Sequence[str],
    sid_meta: Mapping[str, Mapping[str, Any]],
    spec_filter: Mapping[str, Any],
    k: int = 10,
) -> float | None:
    """Constraint Satisfaction Rate@K checking ALL Cat 2 SQL/Cypher conditions + non-seminar rule."""
    top = list(ranked_sids[:k])
    if not top or not spec_filter:
        return None
    sem = spec_filter.get("semester_contains")
    sched = str(spec_filter.get("sched_contains") or "").replace("・", "")
    yr_num = spec_filter.get("target_year_num")
    yr_token = f"{yr_num}年次" if yr_num is not None else None
    delivery = spec_filter.get("delivery_mode")
    req_type = spec_filter.get("req_type")

    ok = 0
    for sid in top:
        meta = sid_meta.get(str(sid))
        if not meta:
            continue
        if is_seminar_name(meta.get("subject_name")):
            continue
        if sem and not match_semester(meta.get("semester"), str(sem)):
            continue
        if sched and sched not in str(meta.get("term_schedule") or "").replace("・", ""):
            continue
        if yr_token and not match_year(meta.get("year_range"), yr_token):
            continue
        if delivery and meta.get("delivery_mode") != delivery:
            continue
        if req_type and meta.get("req_type") != req_type:
            continue
        ok += 1
    return ok / len(top)


def subject_pvr_at_k(
    ranked_subjects: Sequence[str],
    subject_prereq_reqs: Mapping[str, Sequence[str]],
    taken_subjects: set[str],
    k: int = 10,
) -> float | None:
    """Prerequisite Violation Rate@K on deduplicated :Subject predictions."""
    top = list(ranked_subjects[:k])
    if not top:
        return None
    violations = 0
    for skey in top:
        reqs = subject_prereq_reqs.get(skey, ())
        if any(r not in taken_subjects for r in reqs):
            violations += 1
    return violations / len(top)


def score_exp_a_run(
    spec: ExpAQuerySpec,
    *,
    cited_sids: Sequence[str],
    unverified_sids: Sequence[str],
    tool_calls: Sequence[Mapping[str, Any]],
    lookups: Mapping[str, Any],
    llm_calls: int = 0,
    input_tokens: int = 0,
    output_tokens: int = 0,
    latency_ms: int = 0,
    k: int = 10,
) -> ExpARunMetrics:
    sid_meta = lookups["sid_meta"]
    sid_to_subject = lookups["sid_to_subject_key"]
    seminar_sids = lookups["seminar_sids"]
    subject_prereqs = lookups["subject_prereq_reqs"]

    ranked_sids = _dedupe_preserve_order([str(s) for s in cited_sids])
    total_cited = len(ranked_sids) + len(unverified_sids)
    unverified_rate = len(unverified_sids) / total_cited if total_cited > 0 else 0.0

    tool_seen = _extract_sids_from_tool_calls(tool_calls)
    if ranked_sids:
        tool_grounded_rate = sum(1 for s in ranked_sids if s in tool_seen) / len(ranked_sids)
    else:
        tool_grounded_rate = 1.0 if len(unverified_sids) == 0 else 0.0

    sem_viol = seminar_violation_rate(ranked_sids, seminar_sids, k=k)
    taken_subjects = {sid_to_subject[s] for s in spec.completed_codes if s in sid_to_subject}

    if spec.eval_granularity == "course":
        # Cat 2: :Course granularity
        ranked_eval = ranked_sids
        rel_set = {c for c, g in spec.relevance_grades.items() if g > 0}
        top_set = set(ranked_eval[:k])
        prec = len(top_set & rel_set) / len(ranked_eval[:k]) if ranked_eval[:k] else (0.0 if rel_set else None)
        rec = recall_at_k(ranked_eval, spec.relevance_grades, k=k)
        f1 = (2 * prec * rec / (prec + rec)) if (prec and rec and (prec + rec) > 0) else (0.0 if rel_set else None)
        mrr_val = 0.0 if rel_set else None
        for pos, item in enumerate(ranked_eval[:k], start=1):
            if item in rel_set:
                mrr_val = 1.0 / pos
                break
        em_val = (1.0 if set(ranked_eval) == rel_set else 0.0) if rel_set else None
        csr_val = cat2_csr_at_k(ranked_sids, sid_meta, spec.filter, k=k)
        ndcg_val = ndcg_at_k(ranked_eval, spec.relevance_grades, k=k)
        cond_ndcg_val = ndcg_val
        judged_val = 1.0 if ranked_eval[:k] else None
        resid_val = 0.0 if ranked_eval[:k] else None
        bpref_val = None
        ppc_val = None
        pvr_val = None
        forb_cnt = forbidden_at_k(ranked_sids, spec.forbidden_sids or seminar_sids, k=k)
        elig_rate = None
    else:
        # Cat 1, Cat 3, Cat 4, Sanity: :Subject deduplication preserving first appearance
        ranked_eval = deduplicate_by_subject(ranked_sids, sid_to_subject)
        rec = recall_at_k(ranked_eval, spec.relevance_grades, k=k)
        ndcg_val = ndcg_at_k(ranked_eval, spec.relevance_grades, k=k)
        prec = None
        f1 = None
        mrr_val = None
        em_val = None
        csr_val = None

        if spec.judged_keys:
            jset = set(spec.judged_keys)
            # Combine judged keys (including 0s) with positive relevance grades
            full_grades = {**{jk: 0 for jk in jset}, **spec.relevance_grades}
            cond_ndcg_val = condensed_ndcg_at_k(ranked_eval, full_grades, jset, k=k)
            judged_val = judged_at_k(ranked_eval, jset, k=k)
            resid_val = residual_at_k(ranked_eval, full_grades, jset, k=k, max_grade=2)
            bpref_val = bpref(ranked_eval, full_grades, jset)
        else:
            cond_ndcg_val = ndcg_val
            judged_val = 1.0 if ranked_eval[:k] else None
            resid_val = 0.0 if ranked_eval[:k] else None
            bpref_val = None

        ppc_val = ppc_at_k(ranked_eval, spec.required_prereq_keys, k=k) if spec.required_prereq_keys else None
        pvr_val = subject_pvr_at_k(ranked_eval, subject_prereqs, taken_subjects, k=k) if not spec.is_sanity else None

        forb_cnt = 0
        if spec.forbidden_keys:
            forb_cnt += forbidden_at_k(ranked_eval, spec.forbidden_keys, k=k)
        if spec.forbidden_sids:
            forb_cnt += forbidden_at_k(ranked_sids, spec.forbidden_sids, k=k)
        elig_rate = (
            max(0.0, 1.0 - (forbidden_at_k(ranked_eval, spec.forbidden_keys, k=k) / len(ranked_eval[:k])))
            if (spec.forbidden_keys and ranked_eval[:k])
            else None
        )

    return ExpARunMetrics(
        recall_10=rec,
        ndcg_10=ndcg_val,
        condensed_ndcg_10=cond_ndcg_val,
        judged_10=judged_val,
        residual_10=resid_val,
        bpref_ref=bpref_val,
        precision_10=prec,
        f1_10=f1,
        mrr=mrr_val,
        exact_match=em_val,
        csr_10=csr_val,
        ppc_10=ppc_val,
        pvr_10=pvr_val,
        one_minus_pvr_10=(1.0 - pvr_val) if pvr_val is not None else None,
        forbidden_count=forb_cnt,
        eligible_rate=elig_rate,
        seminar_violation_rate=sem_viol,
        unverified_count=len(unverified_sids),
        unverified_rate=unverified_rate,
        tool_grounded_rate=tool_grounded_rate,
        empty_cited=1 if len(ranked_sids) == 0 else 0,
        llm_calls=llm_calls,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        tool_call_count=len(tool_calls),
        latency_ms=latency_ms,
    )


def aggregate_exp_a_records(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    by_cond: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for rec in records:
        if not rec.get("error"):
            by_cond[str(rec["condition"])].append(rec)

    def _agg(items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        ms = [it["metrics"] for it in items]
        return {
            "n": len(ms),
            "ndcg_10": mean_defined([m.get("ndcg_10") for m in ms]),
            "condensed_ndcg_10": mean_defined([m.get("condensed_ndcg_10") for m in ms]),
            "recall_10": mean_defined([m.get("recall_10") for m in ms]),
            "judged_10": mean_defined([m.get("judged_10") for m in ms]),
            "residual_10": mean_defined([m.get("residual_10") for m in ms]),
            "bpref_ref": mean_defined([m.get("bpref_ref") for m in ms]),
            "csr_10": mean_defined([m.get("csr_10") for m in ms]),
            "exact_match": mean_defined([m.get("exact_match") for m in ms]),
            "mrr": mean_defined([m.get("mrr") for m in ms]),
            "ppc_10": mean_defined([m.get("ppc_10") for m in ms]),
            "one_minus_pvr_10": mean_defined([m.get("one_minus_pvr_10") for m in ms]),
            "forbidden_mean": mean_defined([m.get("forbidden_count") for m in ms]),
            "eligible_rate": mean_defined([m.get("eligible_rate") for m in ms]),
            "seminar_violation_rate": mean_defined([m.get("seminar_violation_rate") for m in ms]),
            "unverified_rate": mean_defined([m.get("unverified_rate") for m in ms]),
            "tool_grounded_rate": mean_defined([m.get("tool_grounded_rate") for m in ms]),
            "empty_cited_rate": mean_defined([m.get("empty_cited") for m in ms]),
            "llm_calls_mean": mean_defined([m.get("llm_calls") for m in ms]),
            "latency_ms_mean": mean_defined([m.get("latency_ms") for m in ms]),
            "total_input_tokens": sum(int(m.get("input_tokens") or 0) for m in ms),
            "total_output_tokens": sum(int(m.get("output_tokens") or 0) for m in ms),
        }

    summary: dict[str, Any] = {}
    for cond, items in sorted(by_cond.items()):
        main_items = [it for it in items if not it.get("is_sanity")]
        sanity_items = [it for it in items if it.get("is_sanity")]
        by_cat: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
        for it in main_items:
            by_cat[str(it["category"])].append(it)
        summary[cond] = {
            "overall": _agg(main_items),
            "by_category": {cat: _agg(cat_items) for cat, cat_items in sorted(by_cat.items())},
            "sanity": _agg(sanity_items) if sanity_items else None,
        }
    return summary


def format_exp_a_summary_markdown(summary: Mapping[str, Any], *, model: str, temperature: float) -> str:
    def _fmt(v: float | None) -> str:
        return "-" if v is None else f"{v:.3f}"

    lines = [
        "# 定量実験 A (`exp_a_quant`) 評価サマリ",
        "",
        f"- モデル: `{model}` / temperature: `{temperature}`",
        "- 評価粒度: Cat 1/3/4 = `:Subject` 重複排除、Cat 2 = `:Course`、`:Seminar` 除外",
        "",
        "## 全体比較（主設問）",
        "| Condition | N | nDCG@10 | cond nDCG'@10 | Recall@10 | Judged@10 | Residual@10 | SemViol | CSR@10 | PPC@10 | 1-PVR@10 | ToolGrounded | Avg LLM |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cond, data in summary.items():
        ov = data["overall"]
        lines.append(
            f"| {cond} | {ov['n']} | {_fmt(ov['ndcg_10'])} | {_fmt(ov['condensed_ndcg_10'])} | "
            f"{_fmt(ov['recall_10'])} | {_fmt(ov['judged_10'])} | {_fmt(ov['residual_10'])} | "
            f"{_fmt(ov['seminar_violation_rate'])} | {_fmt(ov['csr_10'])} | {_fmt(ov['ppc_10'])} | "
            f"{_fmt(ov['one_minus_pvr_10'])} | {_fmt(ov['tool_grounded_rate'])} | {_fmt(ov['llm_calls_mean'])} |"
        )
    lines.extend(["", "## カテゴリ別比較"])
    for cond, data in summary.items():
        lines.append(f"### {cond}")
        lines.append("| Category | N | nDCG@10 | cond nDCG'@10 | Recall@10 | Judged@10 | Residual@10 | CSR@10 | PPC@10 | ForbMean | SemViol |")
        lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for cat, ov in data["by_category"].items():
            lines.append(
                f"| {cat} | {ov['n']} | {_fmt(ov['ndcg_10'])} | {_fmt(ov['condensed_ndcg_10'])} | "
                f"{_fmt(ov['recall_10'])} | {_fmt(ov['judged_10'])} | {_fmt(ov['residual_10'])} | "
                f"{_fmt(ov['csr_10'])} | {_fmt(ov['ppc_10'])} | {_fmt(ov['forbidden_mean'])} | {_fmt(ov['seminar_violation_rate'])} |"
            )
        if data.get("sanity"):
            san = data["sanity"]
            lines.append(
                f"| *(sanity)* | {san['n']} | - | - | - | - | - | - | - | {_fmt(san['forbidden_mean'])} | {_fmt(san['seminar_violation_rate'])} |"
            )
        lines.append("")
    return "\n".join(lines) + "\n"
