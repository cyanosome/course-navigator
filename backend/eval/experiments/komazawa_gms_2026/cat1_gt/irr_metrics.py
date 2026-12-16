"""Inter-Rater Reliability (IRR) metrics handling the Prevalence Paradox.

Grounded in Deep Research §6 Phase 4:
- Computes observed agreement Po, marginal positive rates (p1, p2),
  Cohen's kappa (binary & weighted), Gwet's AC1 (binary), and Gwet's AC2 (ordinal).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from eval.experiments.komazawa_gms_2026.cat1_gt.subject_catalog import EXPERIMENT_DIR
from eval.experiments.komazawa_gms_2026.run_lineage import init_run_dir, register_artifact


def compute_binary_irr(r1: list[int], r2: list[int]) -> dict[str, float]:
    """Compute Po, Cohen's kappa, and Gwet's AC1 for binary labels {0, 1}."""
    if len(r1) != len(r2) or not r1:
        raise ValueError("Rater label lists must be non-empty and equal length.")
    n = len(r1)
    a = sum(1 for x, y in zip(r1, r2) if x == 1 and y == 1)
    b = sum(1 for x, y in zip(r1, r2) if x == 1 and y == 0)
    c = sum(1 for x, y in zip(r1, r2) if x == 0 and y == 1)
    d = sum(1 for x, y in zip(r1, r2) if x == 0 and y == 0)

    po = (a + d) / n
    p1 = (a + b) / n
    p2 = (a + c) / n

    pe_kappa = (p1 * p2) + ((1.0 - p1) * (1.0 - p2))
    kappa = (po - pe_kappa) / (1.0 - pe_kappa) if pe_kappa < 1.0 else 1.0

    pi_plus = (p1 + p2) / 2.0
    pe_ac1 = 2.0 * pi_plus * (1.0 - pi_plus)
    ac1 = (po - pe_ac1) / (1.0 - pe_ac1) if pe_ac1 < 1.0 else 1.0

    return {
        "n": float(n),
        "po": round(po, 4),
        "p1_pos": round(p1, 4),
        "p2_pos": round(p2, 4),
        "cohens_kappa": round(kappa, 4),
        "gwets_ac1": round(ac1, 4),
    }


def compute_ordinal_irr(
    r1: list[int],
    r2: list[int],
    *,
    categories: tuple[int, ...] = (0, 1, 2),
    weight_scheme: str = "quadratic",
) -> dict[str, float]:
    """Compute weighted agreement Po_w, weighted Cohen's kappa, and Gwet's AC2."""
    if len(r1) != len(r2) or not r1:
        raise ValueError("Rater label lists must be non-empty and equal length.")
    n = len(r1)
    k = len(categories)
    idx_map = {cat: i for i, cat in enumerate(categories)}
    span = max(1, k - 1)

    weights = [[0.0] * k for _ in range(k)]
    for i in range(k):
        for j in range(k):
            if weight_scheme == "linear":
                weights[i][j] = 1.0 - abs(i - j) / span
            else:
                weights[i][j] = 1.0 - ((i - j) ** 2) / (span**2)

    pa = sum(weights[idx_map[x]][idx_map[y]] for x, y in zip(r1, r2)) / n
    po_exact = sum(1 for x, y in zip(r1, r2) if x == y) / n

    p1_dist = [sum(1 for x in r1 if x == cat) / n for cat in categories]
    p2_dist = [sum(1 for y in r2 if y == cat) / n for cat in categories]

    pe_kappa = sum(
        weights[i][j] * p1_dist[i] * p2_dist[j]
        for i in range(k)
        for j in range(k)
    )
    weighted_kappa = (pa - pe_kappa) / (1.0 - pe_kappa) if pe_kappa < 1.0 else 1.0

    tw = sum(weights[i][j] for i in range(k) for j in range(k))
    pi_avg = [(p1_dist[c] + p2_dist[c]) / 2.0 for c in range(k)]
    pe_ac2 = (tw / (k * (k - 1))) * sum(p * (1.0 - p) for p in pi_avg) if k > 1 else 0.0
    gwets_ac2 = (pa - pe_ac2) / (1.0 - pe_ac2) if pe_ac2 < 1.0 else 1.0

    return {
        "n": float(n),
        "po_exact": round(po_exact, 4),
        "pa_weighted": round(pa, 4),
        "weighted_kappa": round(weighted_kappa, 4),
        "gwets_ac2": round(gwets_ac2, 4),
    }


def evaluate_annotation_files(rater1_path: Path, rater2_path: Path) -> dict[str, Any]:
    """Compare two blind annotation JSON exports on overlapping (question_id, subject_key) pairs."""
    a1: dict[str, dict[str, int]] = json.loads(rater1_path.read_text("utf-8"))
    a2: dict[str, dict[str, int]] = json.loads(rater2_path.read_text("utf-8"))

    r1_ord: list[int] = []
    r2_ord: list[int] = []
    disagreements: list[dict[str, Any]] = []
    for qid in sorted(set(a1) & set(a2)):
        for skey in sorted(set(a1[qid]) & set(a2[qid])):
            v1 = int(a1[qid][skey])
            v2 = int(a2[qid][skey])
            r1_ord.append(v1)
            r2_ord.append(v2)
            if v1 != v2:
                disagreements.append({"question_id": qid, "subject_key": skey, "r1": v1, "r2": v2})

    r1_bin = [1 if v > 0 else 0 for v in r1_ord]
    r2_bin = [1 if v > 0 else 0 for v in r2_ord]
    return {
        "overlap_pairs": len(r1_ord),
        "binary_0_vs_12": compute_binary_irr(r1_bin, r2_bin),
        "ordinal_0_1_2": compute_ordinal_irr(r1_ord, r2_ord),
        "disagreements_count": len(disagreements),
        "disagreements": disagreements,
    }


def main(argv: list[str] | None = None, *, experiment_dir: Path = EXPERIMENT_DIR) -> None:
    parser = argparse.ArgumentParser(description="Compute IRR (Po, Cohen's kappa, Gwet's AC1/AC2).")
    parser.add_argument("--run-id", type=str, default=None, help="Run ID under runs/<run_id>/")
    parser.add_argument("--rater1", type=Path, default=None)
    parser.add_argument("--rater2", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    run_dir = init_run_dir(experiment_dir, args.run_id) if args.run_id else None
    r1_path = args.rater1 or (run_dir / "outputs" / "annotations_rater1.json" if run_dir else None)
    r2_path = args.rater2 or (run_dir / "outputs" / "annotations_rater2.json" if run_dir else None)
    if r1_path is None or r2_path is None:
        raise ValueError("Both --rater1 and --rater2 (or --run-id with outputs/annotations_rater*.json) are required.")

    result = evaluate_annotation_files(r1_path, r2_path)
    out_path = args.out or (run_dir / "reports" / "irr_report.json" if run_dir else None)
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if run_dir is not None:
            register_artifact(run_dir, "irr_report", out_path)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
