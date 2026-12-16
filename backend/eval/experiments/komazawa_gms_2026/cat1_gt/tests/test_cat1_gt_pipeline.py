"""Tests for the Cat 1 Ground Truth generation & verification pipeline."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eval.experiments.komazawa_gms_2026.cat1_gt.irr_metrics import (
    compute_binary_irr,
    compute_ordinal_irr,
    evaluate_annotation_files,
)
from eval.experiments.komazawa_gms_2026.cat1_gt.pooling import (
    bm25_search_subjects,
    build_2pass_screening_batches,
    build_blind_pool,
    build_hole_filling_pool,
    render_blind_annotation_html,
    run_lou_audit,
)
from eval.experiments.komazawa_gms_2026.cat1_gt.query_pack import (
    Cat1QuerySpec,
    build_pre_seeding_html,
    check_prompt_zero_leakage,
)
from eval.experiments.komazawa_gms_2026.cat1_gt.subject_catalog import (
    DEFAULT_KOMAZAWA_DIR,
    EXPERIMENT_DIR,
    build_subject_catalog,
    is_seminar_name,
)
from eval.experiments.komazawa_gms_2026.run_lineage import (
    init_run_dir,
    promote_run,
    record_upstream_dependency,
    register_artifact,
)


def _sample_queries() -> list[Cat1QuerySpec]:
    return [
        Cat1QuerySpec(
            question_id="gms_cat1_01",
            topic_area="data_science",
            student_persona="2年次・データ分析志望",
            question="データサイエンスや統計分析の基礎から応用まで学べる講義を知りたいです。",
            paraphrases=["データマイニングや機械学習に関連する授業はありますか？"],
            nuggets_memo="データ解析・統計・機械学習を直接扱う講義を2、関連IT基礎を1とする。",
        ),
        Cat1QuerySpec(
            question_id="gms_cat1_02",
            topic_area="media_production",
            student_persona="1年次・映像制作志望",
            question="映像コンテンツやドキュメンタリー制作の理論と実践を学びたいです。",
            paraphrases=["動画制作や映画表現に関わる講義を探しています。"],
            nuggets_memo="映像制作・ドキュメンタリーを直接扱う講義を2、関連文化論を1とする。",
        ),
    ]


@pytest.mark.skipif(
    not (DEFAULT_KOMAZAWA_DIR / "gms_specialized_courses_detail.json").exists(),
    reason="Komazawa parsed data not present",
)
def test_subject_catalog_excludes_seminars_and_counts_153() -> None:
    catalog = build_subject_catalog(DEFAULT_KOMAZAWA_DIR)
    assert catalog.total_subjects_all == 160
    assert catalog.total_courses_all == 382
    assert catalog.excluded_seminar_subjects == 7
    assert catalog.excluded_seminar_courses == 134
    assert catalog.non_seminar_subjects_count == 153
    assert catalog.non_seminar_courses_count == 248
    assert len(catalog.subjects) == 153
    assert all(not is_seminar_name(s.name) for s in catalog.subjects)


@pytest.mark.skipif(
    not (DEFAULT_KOMAZAWA_DIR / "gms_specialized_courses_detail.json").exists(),
    reason="Komazawa parsed data not present",
)
def test_zero_leakage_query_gen_prompt() -> None:
    catalog = build_subject_catalog(DEFAULT_KOMAZAWA_DIR)
    prompt_text = (EXPERIMENT_DIR / "prompts" / "query_gen_cross_family.md").read_text("utf-8")
    leaks = check_prompt_zero_leakage(prompt_text, catalog)
    assert leaks == []


@pytest.mark.skipif(
    not (DEFAULT_KOMAZAWA_DIR / "gms_specialized_courses_detail.json").exists(),
    reason="Komazawa parsed data not present",
)
def test_2pass_screening_batches_coverage_and_permutation() -> None:
    catalog = build_subject_catalog(DEFAULT_KOMAZAWA_DIR)
    queries = _sample_queries()[:1]
    batches = build_2pass_screening_batches(queries, catalog.subjects, batch_size=22, seed=42)
    # 153 / 22 -> 7 batches per pass * 2 passes = 14 batches
    assert len(batches) == 14
    p1_keys = [s["subject_key"] for b in batches if b["pass_index"] == 1 for s in b["subjects"]]
    p2_keys = [s["subject_key"] for b in batches if b["pass_index"] == 2 for s in b["subjects"]]
    assert len(p1_keys) == 153
    assert len(p2_keys) == 153
    assert set(p1_keys) == set(p2_keys)
    assert p1_keys != p2_keys


@pytest.mark.skipif(
    not (DEFAULT_KOMAZAWA_DIR / "gms_specialized_courses_detail.json").exists(),
    reason="Komazawa parsed data not present",
)
def test_blind_pool_html_anti_rubber_stamp_and_pre_seeding() -> None:
    catalog = build_subject_catalog(DEFAULT_KOMAZAWA_DIR)
    queries = _sample_queries()

    pre_html = build_pre_seeding_html(queries, catalog)
    assert "gms_cat1_01" in pre_html
    assert "pre_seeds.json" in pre_html
    assert "SUBJECTS_BY_GROUP" in pre_html
    assert "toggleSubject(" in pre_html

    bm25_top = bm25_search_subjects(queries[0].question, catalog.subjects, top_k=5)
    assert len(bm25_top) == 5

    s0 = catalog.subjects[0].subject_key
    s1 = catalog.subjects[1].subject_key
    manifest = build_blind_pool(
        queries,
        catalog,
        pre_seeds={"gms_cat1_01": [s0]},
        system_runs={"A1": {"gms_cat1_01": [s1]}, "A4": {"gms_cat1_01": [s1]}},
        llm_candidates={"gms_cat1_01": [s0]},
        num_dummies=2,
        seed=123,
    )
    p1 = manifest["pools"]["gms_cat1_01"]
    assert len(p1["dummy_keys"]) == 2
    assert set(p1["dummy_keys"]).issubset(set(p1["candidate_keys_shuffled"]))

    blind_html = render_blind_annotation_html(manifest, catalog)
    for forbidden_tag in ("human_pre_seed", "system:A1", "system:A4", "bm25_lexical", "cross_family_llm", "attention_dummy"):
        assert forbidden_tag not in blind_html


@pytest.mark.skipif(
    not (DEFAULT_KOMAZAWA_DIR / "gms_specialized_courses_detail.json").exists(),
    reason="Komazawa parsed data not present",
)
def test_hole_filling_and_lou_audit() -> None:
    catalog = build_subject_catalog(DEFAULT_KOMAZAWA_DIR)
    queries = _sample_queries()[:1]
    k0, k1, k2, k3 = [s.subject_key for s in catalog.subjects[:4]]

    hf = build_hole_filling_pool(
        queries,
        catalog,
        judged_by_qid={"gms_cat1_01": {k0, k1}},
        system_runs={"A1": {"gms_cat1_01": [k0, k2]}, "A4": {"gms_cat1_01": [k1, k3]}},
        top_k=10,
        num_dummies=1,
    )
    hf_cands = set(hf["pools"]["gms_cat1_01"]["candidate_keys_shuffled"])
    assert k2 in hf_cands and k3 in hf_cands
    assert k0 not in hf_cands and k1 not in hf_cands

    manifest = {
        "pools": {
            "gms_cat1_01": {
                "sources_by_subject": {
                    k0: ["system:A1", "system:A4"],
                    k1: ["system:A4"],
                    k2: ["bm25_lexical"],
                }
            }
        }
    }
    gt_grades = {"gms_cat1_01": {k0: 2, k1: 2, k2: 0}}
    sys_runs = {"A1": {"gms_cat1_01": [k0, k2]}, "A4": {"gms_cat1_01": [k1, k0]}}
    lou = run_lou_audit(manifest, gt_grades, sys_runs, k=10)
    assert lou["leave_one_out"]["A4"]["removed_unique_relevants"] == 1
    assert lou["leave_one_out"]["A1"]["removed_unique_relevants"] == 0
    assert -1.0 <= lou["leave_one_out"]["A4"]["kendall_tau"] <= 1.0


def test_irr_metrics_prevalence_paradox_exact_values(tmp_path: Path) -> None:
    # Deep Research §6 Phase 4 sensitivity table exact check:
    # 15%: (10, 5, 5, 80) -> Po=0.90, kappa=0.608, AC1=0.866
    r1_15 = [1] * 10 + [1] * 5 + [0] * 5 + [0] * 80
    r2_15 = [1] * 10 + [0] * 5 + [1] * 5 + [0] * 80
    res_15 = compute_binary_irr(r1_15, r2_15)
    assert res_15["po"] == pytest.approx(0.90, abs=1e-3)
    assert res_15["cohens_kappa"] == pytest.approx(0.608, abs=1e-3)
    assert res_15["gwets_ac1"] == pytest.approx(0.866, abs=1e-3)

    # 10%: (6, 4, 4, 86) -> Po=0.92, kappa=0.556, AC1=0.902
    r1_10 = [1] * 6 + [1] * 4 + [0] * 4 + [0] * 86
    r2_10 = [1] * 6 + [0] * 4 + [1] * 4 + [0] * 86
    res_10 = compute_binary_irr(r1_10, r2_10)
    assert res_10["po"] == pytest.approx(0.92, abs=1e-3)
    assert res_10["cohens_kappa"] == pytest.approx(0.556, abs=1e-3)
    assert res_10["gwets_ac1"] == pytest.approx(0.902, abs=1e-3)

    # 5%: (2, 3, 3, 92) -> Po=0.94, kappa=0.368, AC1=0.934
    r1_05 = [1] * 2 + [1] * 3 + [0] * 3 + [0] * 92
    r2_05 = [1] * 2 + [0] * 3 + [1] * 3 + [0] * 92
    res_05 = compute_binary_irr(r1_05, r2_05)
    assert res_05["po"] == pytest.approx(0.94, abs=1e-3)
    assert res_05["cohens_kappa"] == pytest.approx(0.368, abs=1e-3)
    assert res_05["gwets_ac1"] == pytest.approx(0.934, abs=1e-3)

    ord_res = compute_ordinal_irr([2, 1, 0, 0, 0], [2, 0, 0, 0, 0])
    assert 0.0 <= ord_res["gwets_ac2"] <= 1.0

    f1 = tmp_path / "r1.json"
    f2 = tmp_path / "r2.json"
    f1.write_text(json.dumps({"q1": {"a": 2, "b": 0, "c": 0}}), encoding="utf-8")
    f2.write_text(json.dumps({"q1": {"a": 2, "b": 1, "c": 0}}), encoding="utf-8")
    report = evaluate_annotation_files(f1, f2)
    assert report["overlap_pairs"] == 3
    assert report["disagreements_count"] == 1


def test_run_lineage_manifest_hash_and_promotion(tmp_path: Path) -> None:
    exp_a = tmp_path / "cat1_gt"
    exp_b = tmp_path / "exp_a_quant"
    exp_a.mkdir()
    exp_b.mkdir()
    (exp_a / "runbook_template.md").write_text("# template\n", encoding="utf-8")

    run_a = init_run_dir(exp_a, "run_01")
    assert (run_a / "runbook.md").exists()
    gt_file = run_a / "outputs" / "gt_final.json"
    gt_file.write_text('{"q1": {"s1": 2}}', encoding="utf-8")
    digest = register_artifact(run_a, "gt_final", gt_file)
    assert len(digest) == 64

    promote_run(exp_a, "run_01")
    run_b = init_run_dir(exp_b, "run_01")
    resolved = record_upstream_dependency(run_b, exp_a, "gt_final")
    assert resolved == gt_file

    # Tamper upstream file -> SHA-256 verification must fail
    gt_file.write_text('{"q1": {"s1": 0}}', encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        record_upstream_dependency(run_b, exp_a, "gt_final")


@pytest.mark.skipif(
    not (DEFAULT_KOMAZAWA_DIR / "gms_specialized_courses_detail.json").exists(),
    reason="Komazawa parsed data not present",
)
def test_cat1_gt_cli_run_id_isolation(tmp_path: Path) -> None:
    from eval.experiments.komazawa_gms_2026.cat1_gt import irr_metrics, pooling, query_pack, subject_catalog

    exp_dir = tmp_path / "cat1_gt"
    exp_dir.mkdir()
    (exp_dir / "runbook_template.md").write_text("# Runbook\n", encoding="utf-8")

    subject_catalog.main(["--run-id", "run_test_01"], experiment_dir=exp_dir)
    run_dir = exp_dir / "runs" / "run_test_01"
    assert (run_dir / "runbook.md").exists()
    assert (run_dir / "outputs" / "subject_catalog.json").exists()

    q_path = run_dir / "outputs" / "queries.json"
    q_path.write_text(json.dumps([q.model_dump() for q in _sample_queries()], ensure_ascii=False), encoding="utf-8")
    query_pack.main(["--run-id", "run_test_01", "--build-pre-seed-html"], experiment_dir=exp_dir)
    assert (run_dir / "outputs" / "cat1_pre_seeding.html").exists()

    pooling.main(["--run-id", "run_test_01", "--export-2pass-batches", "--build-blind-html"], experiment_dir=exp_dir)
    assert (run_dir / "outputs" / "screening_batches_2pass.json").exists()
    assert (run_dir / "outputs" / "pool_manifest.json").exists()
    assert (run_dir / "outputs" / "cat1_blind_annotation.html").exists()

    ann_path = run_dir / "outputs" / "annotations_rater1.json"
    ann_path.write_text(json.dumps({"gms_cat1_01": {"s1": 2, "s2": 0}}), encoding="utf-8")
    ann2_path = run_dir / "outputs" / "annotations_rater2.json"
    ann2_path.write_text(json.dumps({"gms_cat1_01": {"s1": 2, "s2": 1}}), encoding="utf-8")
    irr_metrics.main(["--run-id", "run_test_01"], experiment_dir=exp_dir)
    assert (run_dir / "reports" / "irr_report.json").exists()

    pooling.main(["--run-id", "run_test_01", "--finalize-gt", str(ann_path), "--promote"], experiment_dir=exp_dir)
    assert (run_dir / "outputs" / "gt_final.json").exists()
    assert (exp_dir / "promoted.json").exists()

    manifest = json.loads((run_dir / "run_manifest.json").read_text("utf-8"))
    assert manifest["status"] == "promoted"
    for art in ("subject_catalog", "queries", "pre_seeding_html", "screening_batches_2pass", "pool_manifest", "blind_annotation_html", "irr_report", "gt_final"):
        assert art in manifest["artifacts"]
