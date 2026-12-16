"""実験 A（MCP Agent E2E 比較）の定量的評価指標・集計モジュール。"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, Field

from experiments.exp03_kansai_2026.scripts.kansai_100_generator import Kansai100QuerySpec
from experiments.shared.metrics_base import (
    csr_at_k,
    forbidden_at_k,
    mean_defined,
    ndcg_at_k,
    ppc_at_k,
    pvr_at_k,
    recall_at_k,
)

_SIX_DIGIT_RE = re.compile(r"\b\d{6}\b")


class AgentRunMetrics(BaseModel):
    recall_10: float | None = None
    ndcg_10: float | None = None
    csr_10: float | None = None
    ppc_10: float | None = None
    pvr_10: float | None = None
    one_minus_pvr_10: float | None = None
    exact_syllabus_match: float | None = None
    forbidden_count: int = 0
    unverified_count: int = 0
    unverified_rate: float = 0.0
    tool_grounded_rate: float = 1.0
    empty_cited: int = 0
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tool_call_count: int = 0
    latency_ms: int = 0


def build_corpus_lookups(
    courses: Sequence[Mapping[str, Any]],
    curriculum_graph: Mapping[str, Any],
    direct_prereq_rules: Sequence[Mapping[str, str]],
) -> dict[str, Any]:
    sid_to_code: dict[str, str] = {}
    sid_meta: dict[str, dict[str, Any]] = {}
    meta_by_code: dict[str, dict[str, Any]] = {}
    for c in courses:
        sid = str(c["syllabus_id"])
        code = str(c["course_code"])
        sid_to_code[sid] = code
        sid_meta[sid] = dict(c)
        if code not in meta_by_code:
            meta_by_code[code] = {
                "year_range": c.get("year_range"),
                "semester": c.get("semester"),
                "term_schedule": c.get("term_schedule"),
            }

    group_prereq_groups: dict[str, list[str]] = {}
    for e in curriculum_graph.get("edges", []):
        src, tgt = str(e["source_group_id"]), str(e["target_group_id"])
        if not tgt.startswith("DP"):
            group_prereq_groups.setdefault(tgt, []).append(src)

    course_groups: dict[str, list[str]] = {}
    group_members: dict[str, list[str]] = {}
    for g in curriculum_graph.get("groups", []):
        gid = str(g["group_id"])
        if gid.startswith("DP"):
            continue
        for m in g.get("member_courses", []):
            sid = str(m.get("syllabus_id") or "")
            code = sid_to_code.get(sid)
            if code:
                course_groups.setdefault(code, []).append(gid)
                group_members.setdefault(gid, []).append(code)

    direct_prereqs: dict[str, list[str]] = {}
    for rule in direct_prereq_rules:
        t_codes = {str(c["course_code"]) for c in courses if str(c["subject_name"]).startswith(rule["target_name"])}
        p_codes = {str(c["course_code"]) for c in courses if str(c["subject_name"]).startswith(rule["prereq_name"])}
        for tc in t_codes:
            direct_prereqs.setdefault(tc, []).extend(sorted(p_codes))

    return {
        "sid_to_code": sid_to_code,
        "sid_meta": sid_meta,
        "meta_by_code": meta_by_code,
        "group_prereq_groups": group_prereq_groups,
        "course_groups": course_groups,
        "group_members": group_members,
        "direct_prereqs": direct_prereqs,
    }


def _extract_sids_from_tool_calls(tool_calls: Sequence[Mapping[str, Any]]) -> set[str]:
    """ツール応答 (JSON / summary) に出現した 6 桁 syllabus_id を全て抽出する。"""
    seen: set[str] = set()
    for tc in tool_calls:
        blob = json.dumps(tc.get("result_summary") or "", ensure_ascii=False)
        for m in _SIX_DIGIT_RE.findall(blob):
            seen.add(m)
    return seen


def _dedupe_preserve_order(items: Sequence[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def score_agent_run(
    spec: Kansai100QuerySpec,
    *,
    cited_sids: Sequence[str],
    unverified_sids: Sequence[str],
    tool_calls: Sequence[Mapping[str, Any]],
    lookups: Mapping[str, Any],
    llm_calls: int,
    input_tokens: int,
    output_tokens: int,
    latency_ms: int,
    k: int = 10,
) -> AgentRunMetrics:
    sid_to_code = lookups["sid_to_code"]
    ranked_sids = _dedupe_preserve_order([str(s) for s in cited_sids])
    ranked_codes = _dedupe_preserve_order([sid_to_code[s] for s in ranked_sids if s in sid_to_code])

    total_cited = len(ranked_sids) + len(unverified_sids)
    unverified_rate = len(unverified_sids) / total_cited if total_cited > 0 else 0.0

    tool_seen_sids = _extract_sids_from_tool_calls(tool_calls)
    if ranked_sids:
        grounded_hits = sum(1 for s in ranked_sids if s in tool_seen_sids)
        tool_grounded_rate = grounded_hits / len(ranked_sids)
    else:
        tool_grounded_rate = 1.0 if len(unverified_sids) == 0 else 0.0

    pvr = pvr_at_k(
        ranked_codes,
        group_prereq_groups=lookups["group_prereq_groups"],
        course_groups=lookups["course_groups"],
        group_members=lookups["group_members"],
        direct_prereqs=lookups["direct_prereqs"],
        taken_codes=spec.completed_codes,
        k=k,
    )

    exact_match: float | None = None
    if spec.expected_exact_syllabus_ids:
        expected_set = set(spec.expected_exact_syllabus_ids)
        exact_match = 1.0 if (set(ranked_sids[:k]) & expected_set) else 0.0

    # forbidden は course_code 単位＋seed 内の syllabus_id 衝突の両方を加算
    forbidden_cnt = forbidden_at_k(ranked_codes, spec.forbidden_codes, k=k)
    forbidden_sids = set(spec.seed_context_summary.get("forbidden_syllabus_ids") or [])
    if forbidden_sids:
        forbidden_cnt += sum(1 for s in ranked_sids[:k] if s in forbidden_sids)

    return AgentRunMetrics(
        recall_10=recall_at_k(ranked_codes, spec.relevance_grades, k=k),
        ndcg_10=ndcg_at_k(ranked_codes, spec.relevance_grades, k=k),
        csr_10=csr_at_k(ranked_codes, lookups["meta_by_code"], spec.target_year, spec.target_semester, k=k),
        ppc_10=ppc_at_k(ranked_codes, spec.required_prereqs, k=k),
        pvr_10=pvr,
        one_minus_pvr_10=(1.0 - pvr) if pvr is not None else None,
        exact_syllabus_match=exact_match,
        forbidden_count=forbidden_cnt,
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


def aggregate_records(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """条件別 × 全体/カテゴリ別の平均・件数・合計コストを集計する。"""
    by_cond: dict[str, list[Mapping[str, Any]]] = {}
    for rec in records:
        if rec.get("error"):
            continue
        by_cond.setdefault(str(rec["condition"]), []).append(rec)

    def _agg_slice(items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        ms = [it["metrics"] for it in items]
        return {
            "n": len(ms),
            "ndcg_10": mean_defined([m.get("ndcg_10") for m in ms]),
            "recall_10": mean_defined([m.get("recall_10") for m in ms]),
            "csr_10": mean_defined([m.get("csr_10") for m in ms]),
            "ppc_10": mean_defined([m.get("ppc_10") for m in ms]),
            "one_minus_pvr_10": mean_defined([m.get("one_minus_pvr_10") for m in ms]),
            "exact_syllabus_match": mean_defined([m.get("exact_syllabus_match") for m in ms]),
            "forbidden_mean": mean_defined([m.get("forbidden_count") for m in ms]),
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
        by_cat: dict[str, list[Mapping[str, Any]]] = {}
        for it in items:
            by_cat.setdefault(str(it["category"]), []).append(it)
        summary[cond] = {
            "overall": _agg_slice(items),
            "by_category": {cat: _agg_slice(cat_items) for cat, cat_items in sorted(by_cat.items())},
        }
    return summary


def format_summary_markdown(summary: Mapping[str, Any], *, model: str, temperature: float) -> str:
    def _fmt(v: float | None) -> str:
        return "-" if v is None else f"{v:.3f}"

    lines = [
        "# 実験 A: 実運用想定 100 問 × MCP Agent E2E 比較結果サマリ",
        "",
        f"- モデル: `{model}` / temperature: `{temperature}`",
        "",
        "## 全体比較",
        "| Condition | N | nDCG@10 | Recall@10 | CSR@10 | PPC@10 | 1-PVR@10 | ExactSid | Unverified | ToolGrounded | Avg LLM Calls | Avg Latency(ms) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cond, data in summary.items():
        ov = data["overall"]
        lines.append(
            f"| {cond} | {ov['n']} | {_fmt(ov['ndcg_10'])} | {_fmt(ov['recall_10'])} | "
            f"{_fmt(ov['csr_10'])} | {_fmt(ov['ppc_10'])} | {_fmt(ov['one_minus_pvr_10'])} | "
            f"{_fmt(ov['exact_syllabus_match'])} | {_fmt(ov['unverified_rate'])} | "
            f"{_fmt(ov['tool_grounded_rate'])} | {_fmt(ov['llm_calls_mean'])} | {_fmt(ov['latency_ms_mean'])} |"
        )
    lines.extend(["", "## カテゴリ別比較 (nDCG@10 / 主要指標)"])
    for cond, data in summary.items():
        lines.append(f"### {cond}")
        lines.append("| Category | N | nDCG@10 | Recall@10 | CSR@10 | PPC@10 | 1-PVR@10 | ForbiddenMean |")
        lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
        for cat, ov in data["by_category"].items():
            lines.append(
                f"| {cat} | {ov['n']} | {_fmt(ov['ndcg_10'])} | {_fmt(ov['recall_10'])} | "
                f"{_fmt(ov['csr_10'])} | {_fmt(ov['ppc_10'])} | {_fmt(ov['one_minus_pvr_10'])} | {_fmt(ov['forbidden_mean'])} |"
            )
        lines.append("")
    return "\n".join(lines) + "\n"
