"""Unit tests for Stage 3 (`exp_a_quant`): loader, metrics, stats, Hole-Filling, LOU & mocked runner."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from eval.experiments.komazawa_gms_2026.cat1_gt.subject_catalog import (
    DEFAULT_KOMAZAWA_DIR,
    build_subject_catalog,
)
from eval.experiments.komazawa_gms_2026.exp_a_quant import runner as exp_a_runner
from eval.experiments.komazawa_gms_2026.exp_a_quant.benchmark_loader import (
    ExpAQuerySpec,
    build_smoke_sample_specs_offline,
    load_combined_benchmark,
)
from eval.experiments.komazawa_gms_2026.exp_a_quant.metrics import (
    aggregate_exp_a_records,
    build_exp_a_lookups,
    score_exp_a_run,
)
from eval.experiments.komazawa_gms_2026.exp_a_quant.stats_and_audit import (
    check_and_build_hole_filling,
    compare_conditions_statistically,
    paired_t_test,
    run_exp_a_lou_audit,
)
from eval.experiments.komazawa_gms_2026.run_lineage import init_run_dir, promote_run, register_artifact
from eval.kansai_retrievers import _semester_candidates, _year_candidates


def test_komazawa_retriever_candidates_include_komazawa_formats() -> None:
    assert "前期(春)" in _semester_candidates("春")
    assert "前期(春)" in _semester_candidates("前期")
    assert "後期(秋)" in _semester_candidates("秋")
    assert "後期(秋)" in _semester_candidates("後期")
    assert "１〜２年次" in _year_candidates("１年次")
    assert "２〜３年次" in _year_candidates("２年次")


def _resolve_komazawa_dir() -> Path | None:
    for cand in (DEFAULT_KOMAZAWA_DIR, Path("/tmp/komazawa_data")):
        if (cand / "gms_specialized_courses_detail.json").exists():
            return cand
    return None


@pytest.mark.skipif(
    _resolve_komazawa_dir() is None,
    reason="Komazawa parsed data not present",
)
def test_benchmark_loader_hash_verification_and_metrics(tmp_path: Path) -> None:
    data_dir = _resolve_komazawa_dir()
    assert data_dir is not None
    catalog = build_subject_catalog(data_dir)
    courses = json.loads((data_dir / "gms_specialized_courses_detail.json").read_text("utf-8"))
    graph = json.loads((data_dir / "curriculum_group_graph.json").read_text("utf-8"))
    reqs = json.loads((data_dir / "bulletin_gms_requirements.json").read_text("utf-8"))
    lookups = build_exp_a_lookups(courses, graph, catalog, reqs)

    # Create mock promoted Cat1 & Cat2_4 runs
    cat1_dir = tmp_path / "cat1_gt"
    cat24_dir = tmp_path / "cat2_4_gt"
    exp_a_dir = tmp_path / "exp_a_quant"
    for d in (cat1_dir, cat24_dir, exp_a_dir):
        d.mkdir()

    r1 = init_run_dir(cat1_dir, "r1")
    s0, s1 = catalog.subjects[0].subject_key, catalog.subjects[1].subject_key
    q_file = r1 / "outputs" / "queries.json"
    q_file.write_text(json.dumps([{"question_id": "gms_cat1_01", "question": "AI講義"}], ensure_ascii=False), encoding="utf-8")
    gt_file = r1 / "outputs" / "gt_final.json"
    gt_file.write_text(json.dumps({"judged_grades": {"gms_cat1_01": {s0: 2, s1: 0}}, "relevant_grades": {"gms_cat1_01": {s0: 2}}}), encoding="utf-8")
    register_artifact(r1, "queries", q_file)
    register_artifact(r1, "gt_final", gt_file)
    promote_run(cat1_dir, "r1")

    r24 = init_run_dir(cat24_dir, "r1")
    sid_online = next(str(c["syllabus_id"]) for c in courses if c.get("delivery_mode") == "online_hybrid" and str(c["syllabus_id"]) not in lookups["seminar_sids"])
    gt24_file = r24 / "outputs" / "gt_cat2_4.json"
    gt24_file.write_text(
        json.dumps(
            {
                "specs": [
                    {
                        "question_id": "gms_cat2_01",
                        "category": "cat2_attribute",
                        "question": "オンライン",
                        "relevance_grades": {sid_online: 2},
                        "filter": {"delivery_mode": "online_hybrid"},
                    }
                ],
                "sanity_specs": [
                    {
                        "question_id": "gms_sanity_01",
                        "category": "sanity_seminar_abstention",
                        "question": "ゼミ除く",
                        "forbidden_sids": catalog.seminar_sids[:3],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    register_artifact(r24, "gt_cat2_4", gt24_file)
    promote_run(cat24_dir, "r1")

    run_a = init_run_dir(exp_a_dir, "run_01")
    specs, _ = load_combined_benchmark(run_a, catalog, cat1_dir=cat1_dir, cat24_dir=cat24_dir)
    assert len(specs) == 3

    # Verify Cat1 :Subject dedup & seminar violation
    cat1_sp = specs[0]
    sub0_sids = catalog.subjects[0].syllabus_ids
    sem_sid = catalog.seminar_sids[0]
    m1 = score_exp_a_run(
        cat1_sp,
        cited_sids=[sem_sid, *sub0_sids, sub0_sids[0]],
        unverified_sids=[],
        tool_calls=[{"result_summary": f"{sem_sid} {sub0_sids[0]}"}],
        lookups=lookups,
    )
    assert m1.seminar_violation_rate == pytest.approx(1 / len({sem_sid, *sub0_sids}))
    assert m1.ndcg_10 == pytest.approx(1.0 / math.log2(3))  # sem_sid at rank 1, deduped s0 at rank 2
    assert m1.condensed_ndcg_10 == pytest.approx(1.0)
    assert m1.judged_10 is not None and m1.judged_10 < 1.0  # sem_sid unjudged

    # Verify Cat2 full CSR
    cat2_sp = specs[1]
    m2 = score_exp_a_run(
        cat2_sp,
        cited_sids=[sid_online],
        unverified_sids=[],
        tool_calls=[{"result_summary": sid_online}],
        lookups=lookups,
    )
    assert m2.csr_10 == pytest.approx(1.0)
    assert m2.exact_match == pytest.approx(1.0)


def test_stats_hole_filling_and_lou(tmp_path: Path) -> None:
    diffs = [0.2, 0.3, 0.25, 0.15, 0.22]
    _, p_t, dz = paired_t_test(diffs)
    assert dz > 2.0
    assert p_t < 0.01

    records = []
    for i in range(1, 6):
        qid = f"q{i}"
        records.append({"condition": "A4_hybrid_graphrag_mcp", "question_id": qid, "category": "cat1_semantic", "is_sanity": False, "error": None, "cited_codes": ["s1"], "metrics": {"ndcg_10": 0.8 + 0.02 * i}})
        records.append({"condition": "A1_pure_graph_mcp", "question_id": qid, "category": "cat1_semantic", "is_sanity": False, "error": None, "cited_codes": ["s2"], "metrics": {"ndcg_10": 0.4 + 0.02 * i}})

    agg = aggregate_exp_a_records(records)
    assert agg["A4_hybrid_graphrag_mcp"]["overall"]["ndcg_10"] == pytest.approx(0.86)
    st = compare_conditions_statistically(records, n_bootstrap=200)
    assert st["comparisons"]["A1_pure_graph_mcp"]["overall"]["mean_diff"] == pytest.approx(0.4)
    assert st["comparisons"]["A1_pure_graph_mcp"]["overall"]["p_ttest"] < 0.01

    data_dir = DEFAULT_KOMAZAWA_DIR if (DEFAULT_KOMAZAWA_DIR / "gms_specialized_courses_detail.json").exists() else Path("/tmp/komazawa_data")
    if not (data_dir / "gms_specialized_courses_detail.json").exists():
        return
    catalog = build_subject_catalog(data_dir)
    k0, k1, k2 = [s.subject_key for s in catalog.subjects[:3]]
    sid2 = catalog.subjects[2].syllabus_ids[0]
    sp = ExpAQuerySpec(question_id="gms_cat1_01", category="cat1_semantic", question="test", relevance_grades={k0: 2}, judged_keys=[k0, k1])
    hf_res = check_and_build_hole_filling(
        [sp],
        [{"condition": "A4_hybrid_graphrag_mcp", "question_id": "gms_cat1_01", "error": None, "cited_codes": [sid2]}],
        catalog,
        tmp_path / "hf.html",
        tmp_path / "hf.md",
    )
    assert hf_res["unjudged_pairs"] == 1
    assert (tmp_path / "hf.html").exists()

    pm = {"pools": {"gms_cat1_01": {"sources_by_subject": {k0: ["system:A4_hybrid_graphrag_mcp"], k1: ["bm25_lexical"]}}}}
    lou = run_exp_a_lou_audit(
        [sp],
        [{"condition": "A4_hybrid_graphrag_mcp", "question_id": "gms_cat1_01", "category": "cat1_semantic", "error": None, "cited_codes": [catalog.subjects[0].syllabus_ids[0]]}],
        pm,
        catalog,
        tmp_path / "lou.md",
    )
    assert lou is not None and (tmp_path / "lou.md").exists()


@pytest.mark.skipif(
    _resolve_komazawa_dir() is None,
    reason="Komazawa parsed data not present",
)
def test_exp_a_runner_re_score_and_promote(tmp_path: Path) -> None:
    exp_dir = tmp_path / "exp_a_quant"
    exp_dir.mkdir()
    (exp_dir / "runbook_template.md").write_text("# Stage 3 Runbook\n", encoding="utf-8")

    data_dir = _resolve_komazawa_dir()
    assert data_dir is not None
    catalog = build_subject_catalog(data_dir)
    smoke_specs = build_smoke_sample_specs_offline(catalog)
    run_dir = init_run_dir(exp_dir, "smoke_mock")
    (run_dir / "outputs" / "smoke_sample_queries.json").write_text(
        json.dumps([s.model_dump() for s in smoke_specs], ensure_ascii=False),
        encoding="utf-8",
    )
    sid0 = catalog.subjects[0].syllabus_ids[0]
    fake_rows = [
        {
            "condition": "A4_hybrid_graphrag_mcp",
            "question_id": sp.question_id,
            "category": sp.category,
            "is_sanity": sp.is_sanity,
            "question": sp.question,
            "cited_codes": [sid0],
            "unverified_codes": [],
            "tool_calls": [{"result_summary": sid0}],
            "metrics": {"llm_calls": 2, "input_tokens": 100, "output_tokens": 50, "latency_ms": 500},
            "error": None,
        }
        for sp in smoke_specs
    ]
    (run_dir / "outputs" / "eval_results.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in fake_rows) + "\n",
        encoding="utf-8",
    )

    exp_a_runner.main(
        ["--run-id", "smoke_mock", "--data-dir", str(data_dir), "--smoke-sample", "--re-score", "--promote"],
        experiment_dir=exp_dir,
    )
    assert (run_dir / "reports" / "eval_summary.md").exists()
    assert (run_dir / "reports" / "stats_report.md").exists()
    assert (exp_dir / "promoted.json").exists()


def test_search_hybrid_cypher_formatting(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio
    from eval import kansai_agent_tools as kat

    captured_cyphers: list[str] = []

    class _FakeRes:
        def __init__(self, rows: list[dict]) -> None:
            self._rows = rows

        async def data(self) -> list[dict]:
            return self._rows

    class _FakeSession:
        async def __aenter__(self) -> "_FakeSession":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def run(self, cypher: str, **kwargs: object) -> _FakeRes:
            captured_cyphers.append(cypher)
            return _FakeRes(
                [
                    {
                        "syllabus_id": "432551",
                        "course_code": "K1",
                        "title": "プログラミング基礎",
                        "class_name": None,
                        "year_range": "１〜４年次",
                        "semester": "前期(春)",
                        "term_schedule": "月2",
                        "credits": 2.0,
                        "description": "Python基礎",
                        "delivery_mode": "face_to_face",
                        "registration_method": "general",
                        "groups": ["専門教育（基礎1）"],
                        "prereq_groups": [],
                        "direct_prereqs": [],
                        "course_relations": [
                            {"type": "RECOMMENDS_PREREQUISITE", "target": "情報学基礎", "evidence": "ev", "reason": "r"}
                        ],
                        "seminars": [],
                        "score": 0.9,
                    }
                ]
            )

    class _FakeDriver:
        def session(self) -> _FakeSession:
            return _FakeSession()

    async def _fake_embed(q: str) -> list[float]:
        return [0.1, 0.2]

    monkeypatch.setattr(kat.deps, "neo4j_driver", lambda: _FakeDriver())
    monkeypatch.setattr(kat, "_embed_query_cached", _fake_embed)

    out = asyncio.run(kat.search_hybrid(query="Python データ", anchor_course_name="プログラミング基礎", top_k=5))
    assert out["method"] == "hybrid_graphrag"
    assert len(out["hits"]) == 1
    assert out["hits"][0]["syllabus_id"] == "432551"
    assert len(captured_cyphers) == 4  # vec, ft, graph, anchor
    for cypher in captured_cyphers:
        assert "{{" not in cypher and "}}" not in cypher
    for cypher in captured_cyphers[:3]:
        assert "{type: type(rp)," in cypher

