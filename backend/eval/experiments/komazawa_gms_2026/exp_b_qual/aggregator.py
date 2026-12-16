"""Stage 4 (`exp_b_qual`) Survey Aggregator & Quantitative-vs-Qualitative Alignment."""

from __future__ import annotations

import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from eval.experiments.komazawa_gms_2026.exp_a_quant.stats_and_audit import wilcoxon_signed_rank_p
from eval.experiments.komazawa_gms_2026.run_lineage import register_artifact
from eval.kansai_qualitative_pack import _kendall_w


def _average_ranks(values: list[float]) -> list[float]:
    """Compute 1-based average ranks (higher value = higher rank number) with tie averaging."""
    n = len(values)
    order = sorted(range(n), key=lambda i: values[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i + 1
        while j < n and values[order[j]] == values[order[i]]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        for k in range(i, j):
            ranks[order[k]] = avg_rank
        i = j
    return ranks


def _spearman_corr(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) != len(ys) or len(xs) < 2:
        return None
    if len(set(xs)) < 2 or len(set(ys)) < 2:
        return None
    rx = _average_ranks(xs)
    ry = _average_ranks(ys)
    mx = statistics.fmean(rx)
    my = statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den_x = math.sqrt(sum((a - mx) ** 2 for a in rx))
    den_y = math.sqrt(sum((b - my) ** 2 for b in ry))
    if den_x == 0 or den_y == 0:
        return None
    return num / (den_x * den_y)


def _load_latest_quant_records(
    runs_jsonl: Path | None,
) -> tuple[dict[tuple[str, str], dict[str, Any]], dict[str, str]]:
    """Load latest non-error Stage 3 records keyed by `(condition, question_id)`."""
    by_pair: dict[tuple[str, str], dict[str, Any]] = {}
    cat_by_qid: dict[str, str] = {}
    if not runs_jsonl or not runs_jsonl.exists():
        return by_pair, cat_by_qid
    for line in runs_jsonl.read_text("utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        qid = str(rec["question_id"])
        cat_by_qid.setdefault(qid, str(rec.get("category") or "unknown"))
        if rec.get("error"):
            continue
        by_pair[(str(rec["condition"]), qid)] = rec
    return by_pair, cat_by_qid


def _compute_kendall_w_mixed(
    per_qid_rater_vectors: dict[str, list[dict[str, float]]],
) -> float | None:
    """Compute Kendall's W even when questions have differing evaluated condition sets (e.g. smoke 3 vs 4)."""
    rank_matrices: list[list[list[float]]] = []
    for vecs in per_qid_rater_vectors.values():
        if len(vecs) < 2:
            continue
        common_conds = sorted(set.intersection(*(set(v.keys()) for v in vecs)))
        if len(common_conds) < 2:
            continue
        mat = [[float(v[c]) for c in common_conds] for v in vecs]
        rank_matrices.append(mat)
    return _kendall_w(rank_matrices)


def aggregate_komazawa_survey(
    *,
    responses_dir: Path,
    blind_key_path: Path,
    runs_jsonl: Path | None,
    run_dir: Path,
    target_cond: str = "A4_hybrid_graphrag_mcp",
    register_in_manifest: bool = True,
) -> dict[str, Any]:
    """Decode blind JSON evaluator responses, run tests, compare with Stage 3 quant metrics."""
    key_obj = json.loads(blind_key_path.read_text("utf-8"))
    mapping: dict[str, dict[str, str]] = key_obj["mapping"]

    response_files = sorted(responses_dir.glob("*.json"))
    if not response_files:
        raise FileNotFoundError(f"No JSON response files found in {responses_dir}")

    quant_by_pair, cat_by_qid = _load_latest_quant_records(runs_jsonl)

    ranks_by_cond: dict[str, list[int]] = defaultdict(list)
    ratings_by_cond: dict[str, list[int]] = defaultdict(list)
    wins_by_cond: Counter[str] = Counter()
    tags_by_top_cond: dict[str, Counter[str]] = defaultdict(Counter)
    by_cat_wins: dict[str, Counter[str]] = defaultdict(Counter)
    by_cat_ranks: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    by_cat_ratings: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    per_qid_rater_vectors: dict[str, list[dict[str, float]]] = defaultdict(list)
    pairwise_wins: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    pairwise_totals: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    paired_rank_diffs_vs_target: dict[str, list[float]] = defaultdict(list)
    paired_rating_diffs_vs_target: dict[str, list[float]] = defaultdict(list)
    evaluator_summaries: list[dict[str, Any]] = []
    comments_by_top_cond: dict[str, list[dict[str, str]]] = defaultdict(list)
    any_smoke_simulation = False
    evaluated_qids: set[str] = set()

    for rf in response_files:
        data = json.loads(rf.read_text("utf-8"))
        eval_id = str(data.get("evaluator_id") or rf.stem)
        is_sim = bool(data.get("is_smoke_simulation"))
        any_smoke_simulation = any_smoke_simulation or is_sim
        answers: dict[str, Any] = data.get("responses") or {}
        eval_completed = 0

        for qid, rec in answers.items():
            q_map = mapping.get(qid)
            if not q_map:
                continue
            r_ranks = rec.get("ranks") or {}
            r_ratings = rec.get("ratings") or {}
            cond_ranks: dict[str, int] = {}
            cond_ratings: dict[str, int] = {}
            top_cond: str | None = None
            cat = cat_by_qid.get(qid, "unknown")

            for blind_label, cond in q_map.items():
                if blind_label in r_ranks and r_ranks[blind_label]:
                    rk = int(r_ranks[blind_label])
                    cond_ranks[cond] = rk
                    ranks_by_cond[cond].append(rk)
                    by_cat_ranks[cat][cond].append(rk)
                    if rk == 1:
                        top_cond = cond
                        wins_by_cond[cond] += 1
                        by_cat_wins[cat][cond] += 1
                if blind_label in r_ratings and r_ratings[blind_label]:
                    sc = int(r_ratings[blind_label])
                    cond_ratings[cond] = sc
                    ratings_by_cond[cond].append(sc)
                    by_cat_ratings[cat][cond].append(sc)

            if cond_ranks:
                evaluated_qids.add(qid)
            if len(cond_ranks) == len(q_map):
                eval_completed += 1
                per_qid_rater_vectors[qid].append({k: float(v) for k, v in cond_ranks.items()})

            # Pairwise head-to-head + paired diffs against target condition
            for ca, rka in cond_ranks.items():
                for cb, rkb in cond_ranks.items():
                    if ca == cb:
                        continue
                    pairwise_totals[ca][cb] += 1
                    if rka < rkb:
                        pairwise_wins[ca][cb] += 1
            if target_cond in cond_ranks:
                for cond, rk in cond_ranks.items():
                    if cond != target_cond:
                        # Positive diff means target has better (smaller) rank number
                        paired_rank_diffs_vs_target[cond].append(float(rk - cond_ranks[target_cond]))
            if target_cond in cond_ratings:
                for cond, sc in cond_ratings.items():
                    if cond != target_cond:
                        paired_rating_diffs_vs_target[cond].append(float(cond_ratings[target_cond] - sc))

            if top_cond is not None:
                for tag in rec.get("reason_tags") or []:
                    tags_by_top_cond[top_cond][str(tag)] += 1
                cmt = str(rec.get("comment") or "").strip()
                if cmt:
                    comments_by_top_cond[top_cond].append(
                        {"question_id": qid, "evaluator_id": eval_id, "comment": cmt}
                    )

        evaluator_summaries.append(
            {
                "evaluator_id": eval_id,
                "file": rf.name,
                "ranked_questions": eval_completed,
                "is_smoke_simulation": is_sim,
            }
        )

    all_conds = sorted({c for qm in mapping.values() for c in qm.values()})
    kendall_w = _compute_kendall_w_mixed(per_qid_rater_vectors)
    total_wins = sum(wins_by_cond.values())

    cond_stats: dict[str, Any] = {}
    for cond in all_conds:
        rks = ranks_by_cond.get(cond, [])
        rts = ratings_by_cond.get(cond, [])
        cond_stats[cond] = {
            "n_ranked": len(rks),
            "wins_1st": wins_by_cond[cond],
            "win_rate": (wins_by_cond[cond] / total_wins) if total_wins else 0.0,
            "mean_rank": statistics.fmean(rks) if rks else None,
            "median_rank": statistics.median(rks) if rks else None,
            "mean_rating": statistics.fmean(rts) if rts else None,
            "std_rating": statistics.stdev(rts) if len(rts) > 1 else None,
            "top_reason_tags": dict(tags_by_top_cond[cond]),
        }

    cat_stats: dict[str, Any] = {}
    for cat in sorted(by_cat_ranks):
        cat_total_wins = sum(by_cat_wins[cat].values())
        cat_stats[cat] = {
            cond: {
                "n": len(by_cat_ranks[cat][cond]),
                "wins_1st": by_cat_wins[cat][cond],
                "win_rate": (by_cat_wins[cat][cond] / cat_total_wins) if cat_total_wins else 0.0,
                "mean_rank": statistics.fmean(by_cat_ranks[cat][cond]) if by_cat_ranks[cat][cond] else None,
                "mean_rating": statistics.fmean(by_cat_ratings[cat][cond]) if by_cat_ratings[cat][cond] else None,
            }
            for cond in all_conds
        }

    pairwise_win_rate: dict[str, dict[str, float | None]] = {}
    for ca in all_conds:
        pairwise_win_rate[ca] = {}
        for cb in all_conds:
            tot = pairwise_totals[ca][cb]
            pairwise_win_rate[ca][cb] = (pairwise_wins[ca][cb] / tot) if tot else None

    wilcoxon_vs_target: dict[str, Any] = {}
    for cond in all_conds:
        if cond == target_cond:
            continue
        r_diffs = paired_rank_diffs_vs_target.get(cond, [])
        sc_diffs = paired_rating_diffs_vs_target.get(cond, [])
        wilcoxon_vs_target[cond] = {
            "n_pairs": len(r_diffs),
            "rank_mean_advantage": statistics.fmean(r_diffs) if r_diffs else None,
            "rank_p_wilcoxon": wilcoxon_signed_rank_p(r_diffs) if r_diffs else None,
            "rating_mean_advantage": statistics.fmean(sc_diffs) if sc_diffs else None,
            "rating_p_wilcoxon": wilcoxon_signed_rank_p(sc_diffs) if sc_diffs else None,
        }

    # Quantitative vs Qualitative Alignment on the exact evaluated question slice
    quant_slice: dict[str, dict[str, float | None]] = {}
    for cond in all_conds:
        matched_metrics = [
            (quant_by_pair[(cond, qid)].get("metrics") or {})
            for qid in sorted(evaluated_qids)
            if (cond, qid) in quant_by_pair
        ]
        quant_slice[cond] = {}
        for key in ("ndcg_10", "condensed_ndcg_10", "tool_grounded_rate", "csr_10", "one_minus_pvr_10", "llm_calls"):
            vals = [float(m[key]) for m in matched_metrics if m.get(key) is not None]
            quant_slice[cond][key] = statistics.fmean(vals) if vals else None

    aligned_conds = [
        c
        for c in all_conds
        if cond_stats[c]["mean_rating"] is not None and quant_slice[c].get("ndcg_10") is not None
    ]
    spearman_rating_vs_ndcg = _spearman_corr(
        [float(cond_stats[c]["mean_rating"]) for c in aligned_conds],
        [float(quant_slice[c]["ndcg_10"]) for c in aligned_conds],
    )
    grounded_conds = [
        c
        for c in all_conds
        if cond_stats[c]["mean_rating"] is not None and quant_slice[c].get("tool_grounded_rate") is not None
    ]
    spearman_rating_vs_grounded = _spearman_corr(
        [float(cond_stats[c]["mean_rating"]) for c in grounded_conds],
        [float(quant_slice[c]["tool_grounded_rate"]) for c in grounded_conds],
    )

    summary = {
        "dataset_id": key_obj.get("dataset_id"),
        "is_smoke_simulation": any_smoke_simulation,
        "evaluators": evaluator_summaries,
        "evaluated_questions": len(evaluated_qids),
        "total_questions_ranked": total_wins,
        "kendall_w": kendall_w,
        "conditions": cond_stats,
        "by_category": cat_stats,
        "pairwise_win_rate": pairwise_win_rate,
        "wilcoxon_vs_target": wilcoxon_vs_target,
        "quant_slice": quant_slice,
        "alignment": {
            "spearman_rating_vs_ndcg10": spearman_rating_vs_ndcg,
            "spearman_rating_vs_tool_grounded": spearman_rating_vs_grounded,
        },
        "sample_comments_by_top_cond": {k: v[:5] for k, v in comments_by_top_cond.items()},
    }

    out_dir = run_dir / "outputs"
    rep_dir = run_dir / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)

    summary_json = out_dir / "exp_b_summary.json"
    summary_md = rep_dir / "exp_b_summary.md"
    align_md = rep_dir / "quant_vs_qual_report.md"

    summary_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary_md.write_text(_format_exp_b_summary_md(summary, target_cond=target_cond), encoding="utf-8")
    align_md.write_text(_format_quant_vs_qual_md(summary, all_conds=all_conds), encoding="utf-8")

    if register_in_manifest and (run_dir / "run_manifest.json").exists():
        register_artifact(run_dir, "exp_b_summary_json", summary_json)
        register_artifact(run_dir, "exp_b_summary_md", summary_md)
        register_artifact(run_dir, "quant_vs_qual_report", align_md)

    return summary


def _fmt(val: float | None, spec: str = ".2f") -> str:
    return "-" if val is None else format(val, spec)


def _format_exp_b_summary_md(summary: dict[str, Any], *, target_cond: str) -> str:
    lines: list[str] = ["# 定性実験 B (`exp_b_qual`) アンケート集計結果", ""]
    if summary.get("is_smoke_simulation"):
        lines.extend(
            [
                "> **[SMOKE SIMULATION]**: このレポートには Gemini API による模擬ブラインド評価結果が含まれます。"
                "パイプライン疎通確認専用であり、論文の本評価値（人間評価）としては使用しないでください。",
                "",
            ]
        )
    kw = summary.get("kendall_w")
    lines.extend(
        [
            f"- 評価者数: **{len(summary['evaluators'])}** 名 / 対象設問数: **{summary['evaluated_questions']}** 問 / 総 1 位投票数: **{summary['total_questions_ranked']}** 票",
            f"- 評価者間順位一致度 (Kendall's $W$): `{kw:.3f}`" if kw is not None else "- 評価者間順位一致度 (Kendall's $W$): N/A",
            "",
            "## 全体比較",
            "| Condition | N | 1st Wins | Win Rate | Mean Rank (lower=better) | Median Rank | Mean Rating (1-5) |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for cond, st in summary["conditions"].items():
        lines.append(
            f"| {cond} | {st['n_ranked']} | {st['wins_1st']} | {st['win_rate']:.1%} | "
            f"{_fmt(st['mean_rank'])} | {_fmt(st['median_rank'], '.1f')} | {_fmt(st['mean_rating'])} |"
        )

    lines.extend(["", f"## 対応あり Wilcoxon 符号順位検定（基準: `{target_cond}`）"])
    lines.extend(["| Baseline | Pairs | Rank Advantage (>0=Target良) | p (Rank) | Rating Advantage (>0=Target良) | p (Rating) |"])
    lines.extend(["| :--- | ---: | ---: | ---: | ---: | ---: |"])
    for cond, wt in summary["wilcoxon_vs_target"].items():
        lines.append(
            f"| {cond} | {wt['n_pairs']} | {_fmt(wt['rank_mean_advantage'], '+.2f')} | "
            f"{_fmt(wt['rank_p_wilcoxon'], '.5f')} | {_fmt(wt['rating_mean_advantage'], '+.2f')} | "
            f"{_fmt(wt['rating_p_wilcoxon'], '.5f')} |"
        )

    lines.extend(["", "## カテゴリ別結果"])
    for cat, cmap in summary["by_category"].items():
        lines.append(f"### {cat}")
        lines.append("| Condition | N | 1st Wins | Win Rate | Mean Rank | Mean Rating |")
        lines.append("| :--- | ---: | ---: | ---: | ---: | ---: |")
        for cond, st in cmap.items():
            lines.append(
                f"| {cond} | {st['n']} | {st['wins_1st']} | {st['win_rate']:.1%} | "
                f"{_fmt(st['mean_rank'])} | {_fmt(st['mean_rating'])} |"
            )
        lines.append("")

    return "\n".join(lines) + "\n"


def _format_quant_vs_qual_md(summary: dict[str, Any], *, all_conds: list[str]) -> str:
    lines: list[str] = ["# 定量実験 A 対 定性実験 B 統合比較レポート", ""]
    if summary.get("is_smoke_simulation"):
        lines.extend(
            [
                "> **[SMOKE SIMULATION]**: 模擬 LLM 評価者による疎通確認スライスの結果です。",
                "",
            ]
        )
    al = summary["alignment"]
    lines.extend(
        [
            f"- 同一設問スライス（{summary['evaluated_questions']} 問）における定量・定性比較",
            f"- 条件間 Spearman 順位相関（人間納得度 Mean Rating vs `nDCG@10`）: `{_fmt(al.get('spearman_rating_vs_ndcg10'), '.3f')}`",
            f"- 条件間 Spearman 順位相関（人間納得度 Mean Rating vs `ToolGrounded`）: `{_fmt(al.get('spearman_rating_vs_tool_grounded'), '.3f')}`",
            "",
            "| Condition | Qual Win Rate | Qual Mean Rank | Qual Mean Rating | Quant nDCG@10 | Quant cond nDCG'@10 | Quant ToolGrounded | Avg LLM Calls |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for cond in all_conds:
        qual = summary["conditions"][cond]
        quant = summary["quant_slice"].get(cond) or {}
        lines.append(
            f"| {cond} | {qual['win_rate']:.1%} | {_fmt(qual['mean_rank'])} | {_fmt(qual['mean_rating'])} | "
            f"{_fmt(quant.get('ndcg_10'), '.3f')} | {_fmt(quant.get('condensed_ndcg_10'), '.3f')} | "
            f"{_fmt(quant.get('tool_grounded_rate'), '.3f')} | {_fmt(quant.get('llm_calls'), '.2f')} |"
        )

    lines.extend(["", "## 1位獲得時に選択された主な理由タグ"])
    for cond in all_conds:
        tags = summary["conditions"][cond]["top_reason_tags"]
        tag_str = ", ".join(f"{k} ({v})" for k, v in sorted(tags.items(), key=lambda kv: -kv[1])) or "なし"
        lines.append(f"- **{cond}**: {tag_str}")

    return "\n".join(lines) + "\n"
