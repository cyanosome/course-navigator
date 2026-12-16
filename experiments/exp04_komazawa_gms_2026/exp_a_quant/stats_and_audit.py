"""Stage 3 (`exp_a_quant`) Statistical Tests, Post-hoc Hole-Filling & LOU Circularity Audit."""

from __future__ import annotations

import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from experiments.exp04_komazawa_gms_2026.cat1_gt.pooling import (
    build_hole_filling_pool,
    render_blind_annotation_html,
    run_lou_audit,
)
from experiments.exp04_komazawa_gms_2026.cat1_gt.query_pack import Cat1QuerySpec
from experiments.exp04_komazawa_gms_2026.cat1_gt.subject_catalog import SubjectCatalog
from experiments.exp04_komazawa_gms_2026.exp_a_quant.benchmark_loader import ExpAQuerySpec
from experiments.shared.metrics_base import deduplicate_by_subject


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction evaluation for regularized incomplete beta function."""
    max_iter = 200
    eps = 3.0e-12
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < 1e-30:
        d = 1e-30
    d = 1.0 / d
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30:
            d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < 1e-30:
            d = 1e-30
        c = 1.0 + aa / c
        if abs(c) < 1e-30:
            c = 1e-30
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def paired_t_test(diffs: list[float]) -> tuple[float, float, float]:
    """Return (t_stat, two_sided_p_value, cohens_dz)."""
    n = len(diffs)
    if n < 2:
        return 0.0, 1.0, 0.0
    mean_d = statistics.fmean(diffs)
    sd = statistics.stdev(diffs)
    if sd == 0.0:
        return 0.0, 1.0, 0.0
    dz = mean_d / sd
    t_stat = mean_d / (sd / math.sqrt(n))
    df = n - 1
    x = df / (df + t_stat * t_stat)
    p_val = _betainc(df / 2.0, 0.5, x)
    return t_stat, min(1.0, max(0.0, p_val)), dz


def wilcoxon_signed_rank_p(diffs: list[float]) -> float:
    """Two-sided Wilcoxon signed-rank p-value (normal approximation with tie adjustment)."""
    nz = [d for d in diffs if abs(d) > 1e-12]
    n = len(nz)
    if n == 0:
        return 1.0
    indexed = sorted(enumerate(nz), key=lambda kv: abs(kv[1]))
    ranks = [0.0] * n
    tie_adj = 0.0
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(abs(indexed[j + 1][1]) - abs(indexed[i][1])) <= 1e-12:
            j += 1
        avg_r = (i + 1 + j + 1) / 2.0
        t_cnt = j - i + 1
        tie_adj += t_cnt * (t_cnt * t_cnt - 1)
        for m in range(i, j + 1):
            ranks[indexed[m][0]] = avg_r
        i = j + 1

    w_plus = sum(r for r, d in zip(ranks, nz) if d > 0)
    mu = n * (n + 1) / 4.0
    var = (n * (n + 1) * (2 * n + 1) - 0.5 * tie_adj) / 24.0
    if var <= 0.0:
        return 1.0
    z = (w_plus - mu) / math.sqrt(var)
    p_val = math.erfc(abs(z) / math.sqrt(2.0))
    return min(1.0, max(0.0, p_val))


def bootstrap_mean_ci(
    diffs: list[float],
    *,
    n_resamples: int = 2000,
    seed: int = 42,
) -> tuple[float, float]:
    if not diffs:
        return 0.0, 0.0
    rng = random.Random(seed)
    n = len(diffs)
    means: list[float] = []
    for _ in range(n_resamples):
        sample = [diffs[rng.randrange(n)] for _ in range(n)]
        means.append(sum(sample) / n)
    means.sort()
    lo = means[max(0, int(0.025 * len(means)))]
    hi = means[min(len(means) - 1, int(0.975 * len(means)))]
    return lo, hi


def compare_conditions_statistically(
    records: list[dict[str, Any]],
    *,
    target_cond: str = "A4_hybrid_graphrag_mcp",
    metric_key: str = "ndcg_10",
    n_bootstrap: int = 2000,
) -> dict[str, Any]:
    """Run paired comparisons of target_cond vs each baseline (overall + per-category)."""
    by_cond_qid: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    for rec in records:
        if rec.get("error") or rec.get("is_sanity"):
            continue
        by_cond_qid[str(rec["condition"])][str(rec["question_id"])] = rec

    if target_cond not in by_cond_qid:
        return {"target_cond": target_cond, "metric_key": metric_key, "comparisons": {}}

    baselines = sorted(c for c in by_cond_qid if c != target_cond)
    comparisons: dict[str, Any] = {}

    for base in baselines:
        common_qids = sorted(set(by_cond_qid[target_cond]) & set(by_cond_qid[base]))

        def _slice_stats(qids: list[str]) -> dict[str, Any]:
            diffs: list[float] = []
            for qid in qids:
                vt = by_cond_qid[target_cond][qid]["metrics"].get(metric_key)
                vb = by_cond_qid[base][qid]["metrics"].get(metric_key)
                if vt is not None and vb is not None:
                    diffs.append(float(vt) - float(vb))
            if not diffs:
                return {"n": 0}
            t_stat, p_t, dz = paired_t_test(diffs)
            p_w = wilcoxon_signed_rank_p(diffs)
            ci_lo, ci_hi = bootstrap_mean_ci(diffs, n_resamples=n_bootstrap)
            return {
                "n": len(diffs),
                "mean_diff": round(statistics.fmean(diffs), 4),
                "ci_95": [round(ci_lo, 4), round(ci_hi, 4)],
                "cohens_dz": round(dz, 4),
                "t_stat": round(t_stat, 4),
                "p_ttest": round(p_t, 5),
                "p_wilcoxon": round(p_w, 5),
            }

        by_cat_qids: dict[str, list[str]] = defaultdict(list)
        for qid in common_qids:
            cat = str(by_cond_qid[target_cond][qid]["category"])
            by_cat_qids[cat].append(qid)

        comparisons[base] = {
            "overall": _slice_stats(common_qids),
            "by_category": {cat: _slice_stats(qs) for cat, qs in sorted(by_cat_qids.items())},
        }

    return {"target_cond": target_cond, "metric_key": metric_key, "comparisons": comparisons}


def format_stats_markdown(stats_result: dict[str, Any]) -> str:
    lines = [
        f"# 統計検定レポート（基準条件: `{stats_result['target_cond']}` / 指標: `{stats_result['metric_key']}`）",
        "",
        "| Baseline | Scope | N | Mean Diff | 95% Bootstrap CI | Cohen's dz | p (t-test) | p (Wilcoxon) |",
        "| :--- | :--- | ---: | ---: | :--- | ---: | ---: | ---: |",
    ]
    for base, payload in stats_result.get("comparisons", {}).items():
        ov = payload.get("overall", {})
        if ov.get("n"):
            lines.append(
                f"| `{base}` | overall | {ov['n']} | {ov['mean_diff']:+.4f} | [{ov['ci_95'][0]:+.4f}, {ov['ci_95'][1]:+.4f}] | "
                f"{ov['cohens_dz']:+.3f} | {ov['p_ttest']:.5f} | {ov['p_wilcoxon']:.5f} |"
            )
        for cat, cstat in payload.get("by_category", {}).items():
            if cstat.get("n"):
                lines.append(
                    f"| `{base}` | {cat} | {cstat['n']} | {cstat['mean_diff']:+.4f} | [{cstat['ci_95'][0]:+.4f}, {cstat['ci_95'][1]:+.4f}] | "
                    f"{cstat['cohens_dz']:+.3f} | {cstat['p_ttest']:.5f} | {cstat['p_wilcoxon']:.5f} |"
                )
    return "\n".join(lines) + "\n"


def check_and_build_hole_filling(
    specs: list[ExpAQuerySpec],
    records: list[dict[str, Any]],
    catalog: SubjectCatalog,
    out_html: Path,
    out_log: Path,
    *,
    top_k: int = 10,
) -> dict[str, Any]:
    """Detect any unjudged Top-K :Subject citations in judged-pool categories and emit blind HTML."""
    sid_to_sub = catalog.sid_to_subject_key
    pooled_specs = [s for s in specs if s.judged_keys]
    if not pooled_specs:
        summary = {"unjudged_queries": 0, "unjudged_pairs": 0}
        out_log.write_text("# Post-hoc Blind Hole-Filling Log\n\n- 対象設問なし（judged_keys 未定義）\n", encoding="utf-8")
        return summary

    judged_by_qid = {s.question_id: set(s.judged_keys) for s in pooled_specs}
    system_runs: dict[str, dict[str, list[str]]] = defaultdict(dict)
    for rec in records:
        if rec.get("error"):
            continue
        cond = str(rec["condition"])
        qid = str(rec["question_id"])
        ranked_sub = deduplicate_by_subject([str(c) for c in rec.get("cited_codes", [])], sid_to_sub)
        system_runs[cond][qid] = ranked_sub

    cat1_q = [Cat1QuerySpec(question_id=s.question_id, question=s.question) for s in pooled_specs]
    hf_manifest = build_hole_filling_pool(
        cat1_q,
        catalog,
        judged_by_qid=judged_by_qid,
        system_runs=system_runs,
        top_k=top_k,
        num_dummies=1,
    )
    unjudged_pairs = sum(
        len(p["candidate_keys_shuffled"]) - len(p["dummy_keys"])
        for p in hf_manifest["pools"].values()
    )
    if hf_manifest["query_count"] > 0:
        out_html.write_text(
            render_blind_annotation_html(hf_manifest, catalog, title="Post-hoc Blind Hole-Filling Annotation"),
            encoding="utf-8",
        )
    log_lines = [
        "# Post-hoc Blind Hole-Filling Log",
        "",
        f"- 対象設問数: {len(pooled_specs)}",
        f"- 未判定が出現した設問数: **{hf_manifest['query_count']}**",
        f"- 追加盲検判定が必要なペア数（ダミー除く）: **{unjudged_pairs}**",
    ]
    out_log.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    return {"unjudged_queries": hf_manifest["query_count"], "unjudged_pairs": unjudged_pairs}


def run_exp_a_lou_audit(
    specs: list[ExpAQuerySpec],
    records: list[dict[str, Any]],
    pool_manifest: dict[str, Any],
    catalog: SubjectCatalog,
    out_md: Path,
    *,
    k: int = 10,
) -> dict[str, Any] | None:
    """Run Leave-One-Out audit on Cat 1 runs if pool_manifest is available."""
    cat1_specs = [s for s in specs if s.category == "cat1_semantic"]
    if not cat1_specs or not pool_manifest:
        return None
    sid_to_sub = catalog.sid_to_subject_key
    gt_grades = {
        s.question_id: {**{jk: 0 for jk in s.judged_keys}, **s.relevance_grades}
        for s in cat1_specs
    }
    sys_runs: dict[str, dict[str, list[str]]] = defaultdict(dict)
    for rec in records:
        if rec.get("error") or rec.get("category") != "cat1_semantic":
            continue
        sys_runs[str(rec["condition"])][str(rec["question_id"])] = deduplicate_by_subject(
            [str(c) for c in rec.get("cited_codes", [])], sid_to_sub
        )
    if not sys_runs:
        return None
    lou = run_lou_audit(pool_manifest, gt_grades, sys_runs, k=k)
    lines = [
        "# Leave-One-Out (LOU) 循環バイアス監査レポート",
        "",
        f"- ベースライン `condensed nDCG'@{k}`: `{lou['baseline_condensed_ndcg']}`",
        "",
        "| Left-Out System | Removed Unique Relevants | Kendall's tau | Max Score Delta (%) |",
        "| :--- | ---: | ---: | ---: |",
    ]
    for sys_name, info in lou["leave_one_out"].items():
        max_delta = max((abs(v) for v in info["pct_deltas"].values()), default=0.0)
        lines.append(
            f"| `{sys_name}` | {info['removed_unique_relevants']} | {info['kendall_tau']:.4f} | {max_delta:.2f}% |"
        )
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lou
