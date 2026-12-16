"""Stage 6 (`exp_constraints`) Constraint Evaluation Auditor & Statistical Report Generator."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from experiments.exp04_komazawa_gms_2026.exp_constraints.specs_builder import KomazawaConstraintSpec
from experiments.exp03_kansai_2026.scripts.kansai_constraint_eval import (
    audit_constraint_answer,
    summarize_exp_c,
)


def _exact_mcnemar_p(b_c1_only: int, c_c0_only: int) -> float | None:
    """Exact two-sided binomial (McNemar) p-value on discordant pairs."""
    n = b_c1_only + c_c0_only
    if n == 0:
        return 1.0
    k = min(b_c1_only, c_c0_only)
    prob = sum(math.comb(n, i) for i in range(k + 1)) * (0.5**n) * 2.0
    return min(1.0, prob)


def audit_and_summarize_stage6(
    specs: Sequence[KomazawaConstraintSpec],
    records: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Re-audit records against latest specs, summarize C0 vs C1, and run paired McNemar tests."""
    spec_by_id = {s.question_id: s for s in specs}
    latest_valid: dict[tuple[str, str], dict[str, Any]] = {}
    errors: list[dict[str, Any]] = []

    for rec in records:
        if rec.get("error"):
            errors.append(dict(rec))
            continue
        cond = str(rec["condition"])
        qid = str(rec["question_id"])
        sp = spec_by_id.get(qid)
        if sp is None:
            continue
        aud = audit_constraint_answer(
            sp,
            answer=str(rec.get("answer") or ""),
            cited_sids=list(rec.get("cited_codes") or []),
            unverified_sids=list(rec.get("unverified_codes") or []),
            tool_calls=list(rec.get("tool_calls") or []),
        )
        latest_valid[(cond, qid)] = {**rec, "audit": aud}

    valid_list = list(latest_valid.values())
    base_summary = summarize_exp_c(valid_list)

    # Augment with latency & LLM call stats + by_aspect
    by_cond: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_cond_aspect: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for r in valid_list:
        by_cond[str(r["condition"])].append(r)
        by_cond_aspect[str(r["condition"])][str(r.get("aspect") or "unknown")].append(r)

    summary: dict[str, Any] = {}
    for cond, st in base_summary.items():
        items = by_cond[cond]
        llms = [int(it["llm_calls"]) for it in items if it.get("llm_calls") is not None]
        lats = [int(it["latency_ms"]) for it in items if it.get("latency_ms") is not None]
        summary[cond] = {
            **st,
            "avg_llm_calls": statistics.fmean(llms) if llms else None,
            "avg_latency_ms": statistics.fmean(lats) if lats else None,
        }

    # Paired McNemar comparison: C1 vs C0
    mcnemar: dict[str, Any] = {}
    for metric_field in ("decision_ok", "risk_properly_annotated"):
        c1_only = 0
        c0_only = 0
        both_ok = 0
        both_fail = 0
        for sp in specs:
            r0 = latest_valid.get(("C0_baseline_restricted", sp.question_id))
            r1 = latest_valid.get(("C1_proposed_constraint_reasoning", sp.question_id))
            if not r0 or not r1:
                continue
            v0 = bool(r0["audit"][metric_field])
            v1 = bool(r1["audit"][metric_field])
            if v1 and not v0:
                c1_only += 1
            elif v0 and not v1:
                c0_only += 1
            elif v0 and v1:
                both_ok += 1
            else:
                both_fail += 1
        mcnemar[metric_field] = {
            "n_pairs": c1_only + c0_only + both_ok + both_fail,
            "both_ok": both_ok,
            "c1_only_ok": c1_only,
            "c0_only_ok": c0_only,
            "both_fail": both_fail,
            "p_mcnemar_exact": _exact_mcnemar_p(c1_only, c0_only),
        }

    return {
        "summary": summary,
        "mcnemar_c1_vs_c0": mcnemar,
        "error_count": len(errors),
        "audited_records": valid_list,
    }


def _fmt(v: float | None, spec: str = ".3f") -> str:
    return "-" if v is None else format(v, spec)


def format_stage6_summary_markdown(
    result: Mapping[str, Any],
    *,
    model: str,
    temperature: float,
    is_smoke: bool = False,
) -> str:
    lines = ["# Stage 6 (`exp_constraints`): 駒澤 GMS 制度制約自己推論 評価サマリ", ""]
    if is_smoke:
        lines.append("> **モード**: `--smoke-sample`（代表シナリオによる実機システム疎通確認）\n")
    lines.extend(
        [
            f"- モデル: `{model}` / temperature: `{temperature}` / 対象学科: `GM`（駒澤 GMS）",
            f"- エラー記録数: **{result['error_count']}** 件",
            "",
            "## 条件別比較（C0 Baseline vs C1 Proposed）",
            "| Condition | N | DecisionAcc | NumericAcc | ToolUsed | SummarizeUsed | RiskAnnotatedOK | RefusedRate | UnverifiedSum | Avg LLM |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for cond, st in result["summary"].items():
        lines.append(
            f"| {cond} | {st['n']} | {_fmt(st['decision_accuracy'])} | {_fmt(st['numeric_match_rate'])} | "
            f"{_fmt(st['tool_used_rate'])} | {_fmt(st['summarize_used_rate'])} | {_fmt(st['risk_annotation_rate'])} | "
            f"{_fmt(st['refusal_rate'])} | {st['unverified_sum']} | {_fmt(st.get('avg_llm_calls'), '.2f')} |"
        )

    lines.extend(["", "## McNemar 正確検定（`C1` 対 `C0` ペア比較）"])
    lines.extend(["| Metric | Pairs | C1のみ正答 | C0のみ正答 | 両者正答 | 両者不正答 | p (McNemar exact) |"])
    lines.extend(["| :--- | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for key, mc in result["mcnemar_c1_vs_c0"].items():
        lines.append(
            f"| {key} | {mc['n_pairs']} | {mc['c1_only_ok']} | {mc['c0_only_ok']} | "
            f"{mc['both_ok']} | {mc['both_fail']} | {_fmt(mc['p_mcnemar_exact'], '.5f')} |"
        )
    return "\n".join(lines) + "\n"


def format_per_question_audit_markdown(
    specs: Sequence[KomazawaConstraintSpec],
    audited_records: Sequence[Mapping[str, Any]],
) -> str:
    by_pair = {(str(r["condition"]), str(r["question_id"])): r for r in audited_records}
    lines = ["# 設問別 詳細監査ログ（C0 vs C1）", ""]
    for sp in specs:
        lines.extend(
            [
                f"## [{sp.question_id}] ({sp.aspect})",
                f"- **観点**: {sp.rationale}",
                f"- **質問**: {sp.question}",
                f"- **期待数値**: `{sp.expected_numbers}` / **期待キーワード**: `{sp.decision_keywords}` / **リスク注記必須**: `{sp.risk_annotation_required}`",
                "",
            ]
        )
        for cond in ("C0_baseline_restricted", "C1_proposed_constraint_reasoning"):
            rec = by_pair.get((cond, sp.question_id))
            if rec is None:
                lines.append(f"### {cond}\n- *(未実行またはエラー)*\n")
                continue
            aud = rec["audit"]
            tools = [t["name"] for t in (rec.get("tool_calls") or [])]
            excerpt = " ".join(str(rec.get("answer") or "").split())[:260]
            lines.extend(
                [
                    f"### {cond}",
                    f"- **DecisionOK**: `{aud['decision_ok']}` | **NumericRate**: `{aud['numeric_match_rate']}` | **RiskStatus**: `{aud['risk_status']}` | **Refused**: `{aud['refused_as_unimplemented']}`",
                    f"- **Tools**: `{tools}` | **LLM Calls**: `{rec.get('llm_calls')}`",
                    f"- **回答抜粋**: {excerpt}",
                    "",
                ]
            )
    return "\n".join(lines) + "\n"
