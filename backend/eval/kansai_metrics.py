"""関西大学シラバス比較実験の決定論的評価メトリクス（prereg_kansai_eval.md §5 準拠）。"""

from __future__ import annotations

import math
import statistics
from typing import Any, Mapping, Sequence

from eval.kansai_corpus import matches_constraints

__all__ = [
    "csr_at_k",
    "forbidden_at_k",
    "iqr_ms",
    "ndcg_at_k",
    "ppc_at_k",
    "pvr_at_k",
    "recall_at_k",
    "score_query_run",
]


def recall_at_k(ranked_codes: Sequence[str], expected_codes: Sequence[str], k: int) -> float | None:
    """Recall@K = |R_K ∩ Expected| / |Expected|。Expected が空なら None。"""
    exp = set(expected_codes)
    if not exp:
        return None
    top = set(ranked_codes[:k])
    return len(top & exp) / len(exp)


def ndcg_at_k(
    ranked_codes: Sequence[str],
    relevance_map: Mapping[str, int],
    k: int,
) -> float | None:
    """NDCG@K（rel ∈ {0, 1, 2}）。関連科目が存在しない質問なら None。"""
    ideal_rels = sorted((rel for rel in relevance_map.values() if rel > 0), reverse=True)[:k]
    if not ideal_rels:
        return None

    def _dcg(rels: Sequence[int]) -> float:
        return sum(((2**rel) - 1) / math.log2(idx + 2) for idx, rel in enumerate(rels))

    idcg = _dcg(ideal_rels)
    if idcg == 0.0:
        return None
    actual_rels = [relevance_map.get(code, 0) for code in ranked_codes[:k]]
    return _dcg(actual_rels) / idcg


def pvr_at_k(
    ranked_codes: Sequence[str],
    prereq_map: Mapping[str, set[str]],
    taken_codes: set[str],
    k: int,
) -> float:
    """前提条件違反率 PVR@K = Σ I(Prereq(c) \\ S_taken != ∅) / K。"""
    if k <= 0:
        return 0.0
    top = list(ranked_codes[:k])
    violations = sum(1 for code in top if bool(prereq_map.get(code, set()) - taken_codes))
    return violations / k


def ppc_at_k(
    ranked_codes: Sequence[str],
    prereq_closure: Sequence[str],
    k: int,
) -> float | None:
    """前提パス網羅度 PPC@K = |R_K ∩ G_pre(target)| / |G_pre(target)|。"""
    closure = set(prereq_closure)
    if not closure:
        return None
    top = set(ranked_codes[:k])
    return len(top & closure) / len(closure)


def csr_at_k(
    ranked_codes: Sequence[str],
    constraints: Mapping[str, Any] | None,
    course_meta_by_code: Mapping[str, Mapping[str, Any]],
    k: int,
) -> float | None:
    """制約適合率 CSR@K = |{c ∈ R_K | c |= Cond}| / K。制約が無い場合は None。"""
    if not constraints:
        return None
    if k <= 0:
        return 0.0
    top = list(ranked_codes[:k])
    satisfied = sum(
        1
        for code in top
        if (meta := course_meta_by_code.get(code)) is not None and matches_constraints(meta, constraints)
    )
    return satisfied / k


def forbidden_at_k(ranked_codes: Sequence[str], forbidden_codes: Sequence[str], k: int) -> int:
    """上位 K 件に含まれた Forbidden 科目数。"""
    forb = set(forbidden_codes)
    return sum(1 for code in ranked_codes[:k] if code in forb)


def iqr_ms(values: Sequence[float]) -> float:
    """四分位範囲 (Q3 - Q1) を返す。"""
    if len(values) < 2:
        return 0.0
    qs = statistics.quantiles(values, n=4, method="inclusive")
    return float(qs[2] - qs[0])


def score_query_run(
    *,
    ranked_codes: Sequence[str],
    expected_codes: Sequence[str],
    secondary_codes: Sequence[str],
    forbidden_codes: Sequence[str],
    prereq_closure_codes: Sequence[str],
    taken_codes: set[str],
    constraints: Mapping[str, Any] | None,
    prereq_map: Mapping[str, set[str]],
    course_meta_by_code: Mapping[str, Mapping[str, Any]],
    ks: Sequence[int] = (5, 10),
) -> dict[str, Any]:
    """1 クエリ・1 手法の結果を K=[5, 10] で一括採点する。"""
    rel_map: dict[str, int] = {}
    for code in secondary_codes:
        rel_map[code] = 1
    for code in expected_codes:
        rel_map[code] = 2

    metrics: dict[str, Any] = {}
    for k in ks:
        metrics[f"recall@{k}"] = recall_at_k(ranked_codes, expected_codes, k)
        metrics[f"ndcg@{k}"] = ndcg_at_k(ranked_codes, rel_map, k)
        metrics[f"pvr@{k}"] = pvr_at_k(ranked_codes, prereq_map, taken_codes, k)
        metrics[f"ppc@{k}"] = ppc_at_k(ranked_codes, prereq_closure_codes, k)
        metrics[f"csr@{k}"] = csr_at_k(ranked_codes, constraints, course_meta_by_code, k)
        metrics[f"forbidden@{k}"] = forbidden_at_k(ranked_codes, forbidden_codes, k)
        metrics[f"returned@{k}"] = min(len(ranked_codes), k)
    return metrics
