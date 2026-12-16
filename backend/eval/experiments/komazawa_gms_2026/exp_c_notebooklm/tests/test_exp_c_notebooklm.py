"""Unit tests for Stage 5 (`exp_c_notebooklm`): 12-Q sampling, citation/hallucination parsing, C-a & C-b & mocked smoke."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from eval.experiments.komazawa_gms_2026.cat1_gt.subject_catalog import (
    DEFAULT_KOMAZAWA_DIR,
    build_subject_catalog,
)
from eval.experiments.komazawa_gms_2026.exp_a_quant.benchmark_loader import ExpAQuerySpec
from eval.experiments.komazawa_gms_2026.exp_c_notebooklm import runner as exp_c_runner
from eval.experiments.komazawa_gms_2026.exp_c_notebooklm.parser_and_scorer import (
    extract_notebooklm_citations,
    load_notebooklm_responses,
)
from eval.experiments.komazawa_gms_2026.exp_c_notebooklm.sample_12 import select_12_questions
from eval.experiments.komazawa_gms_2026.run_lineage import init_run_dir, promote_run, register_artifact


def _resolve_komazawa_dir() -> Path | None:
    for cand in (DEFAULT_KOMAZAWA_DIR, Path("/tmp/komazawa_data")):
        if (cand / "gms_specialized_courses_detail.json").exists():
            return cand
    return None


def test_select_12_questions_stratified_and_deterministic() -> None:
    specs: list[ExpAQuerySpec] = []
    for cat in ("cat1_semantic", "cat2_attribute", "cat3_prereq", "cat4_alternative"):
        for i in range(1, 7):
            specs.append(
                ExpAQuerySpec(
                    question_id=f"{cat}_{i:02d}",
                    category=cat,
                    question=f"q {cat} {i}",
                )
            )
    specs.append(ExpAQuerySpec(question_id="san_01", category="sanity_seminar_abstention", question="san", is_sanity=True))

    picked_a = select_12_questions(specs, per_category=3, seed=42)
    picked_b = select_12_questions(specs, per_category=3, seed=42)
    assert [s.question_id for s in picked_a] == [s.question_id for s in picked_b]
    assert len(picked_a) == 12
    assert all(not s.is_sanity for s in picked_a)
    for cat in ("cat1_semantic", "cat2_attribute", "cat3_prereq", "cat4_alternative"):
        assert sum(1 for s in picked_a if s.category == cat) == 3


@pytest.mark.skipif(
    _resolve_komazawa_dir() is None,
    reason="Komazawa parsed data not present",
)
def test_extract_citations_hallucinations_and_markdown_parser(tmp_path: Path) -> None:
    data_dir = _resolve_komazawa_dir()
    assert data_dir is not None
    catalog = build_subject_catalog(data_dir)
    courses = json.loads((data_dir / "gms_specialized_courses_detail.json").read_text("utf-8"))
    sid_meta = {str(c["syllabus_id"]): c for c in courses}

    sub_prog = next(s for s in catalog.subjects if "プログラミング基礎" in s.name)
    sub_db = next(s for s in catalog.subjects if "メディアとデータベース" in s.name)
    sid_prog = sub_prog.syllabus_ids[0]
    sid_comp = "406701"

    md_file = tmp_path / "notebooklm_responses.md"
    md_file.write_text(
        f"""# Header
## [q1]
<!-- PASTE_START -->
履修済みの [{sid_comp}] を除いた上で、おすすめは プログラミング基礎（{sid_prog}）と {sub_db.name} です。
注意: 卒業研究 や 基礎セミナーａ は選抜制のため除外してください。
なお、存在しない架空コード 999999 も参照しました。
<!-- PASTE_END -->
""",
        encoding="utf-8",
    )
    loaded, is_sim = load_notebooklm_responses(tmp_path, expected_qids=["q1"])
    assert not is_sim
    ext = extract_notebooklm_citations(
        loaded["q1"]["answer"],
        sid_meta=sid_meta,
        catalog=catalog,
        completed_codes=[sid_comp],
    )
    assert sid_prog in ext["verified_id_codes"]
    assert sid_comp not in ext["cited_codes"]  # exclusion-line echo skipped
    assert ext["matched_by_name_count"] == 1  # sub_db matched by title fallback, NOT seminar on exclusion line
    assert ext["unverified_codes"] == ["999999"]
    assert all(c not in catalog.seminar_sids for c in ext["cited_codes"])


@pytest.mark.skipif(
    _resolve_komazawa_dir() is None,
    reason="Komazawa parsed data not present",
)
def test_exp_c_prepare_score_cb_and_mocked_smoke(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from eval.experiments.komazawa_gms_2026.exp_b_qual import survey_kit as sk

    data_dir = _resolve_komazawa_dir()
    assert data_dir is not None
    catalog = build_subject_catalog(data_dir)
    s0, s1 = catalog.subjects[0], catalog.subjects[1]
    sid0, sid1 = s0.syllabus_ids[0], s1.syllabus_ids[0]

    # Setup upstream cat1_gt, cat2_4_gt, exp_a_quant
    cat1_dir = tmp_path / "cat1_gt"
    cat24_dir = tmp_path / "cat2_4_gt"
    exp_a_dir = tmp_path / "exp_a_quant"
    exp_c_dir = tmp_path / "exp_c_notebooklm"
    for d in (cat1_dir, cat24_dir, exp_a_dir, exp_c_dir):
        d.mkdir()

    r1 = init_run_dir(cat1_dir, "r1")
    q_list = [{"question_id": f"c1_{i}", "question": f"AI query {i}"} for i in range(1, 5)]
    gt_rel = {f"c1_{i}": {s0.subject_key: 2} for i in range(1, 5)}
    (r1 / "outputs" / "queries.json").write_text(json.dumps(q_list, ensure_ascii=False), encoding="utf-8")
    (r1 / "outputs" / "gt_final.json").write_text(
        json.dumps({"judged_grades": gt_rel, "relevant_grades": gt_rel}, ensure_ascii=False),
        encoding="utf-8",
    )
    register_artifact(r1, "queries", r1 / "outputs" / "queries.json")
    register_artifact(r1, "gt_final", r1 / "outputs" / "gt_final.json")
    promote_run(cat1_dir, "r1")

    r24 = init_run_dir(cat24_dir, "r1")
    specs_24 = [
        {"question_id": f"c2_{i}", "category": "cat2_attribute", "question": f"Q c2 {i}", "relevance_grades": {sid0: 2}, "filter": {}}
        for i in range(1, 5)
    ] + [
        {"question_id": f"c3_{i}", "category": "cat3_prereq", "question": f"Q c3 {i}", "relevance_subject_grades": {s0.subject_key: 2}}
        for i in range(1, 5)
    ] + [
        {"question_id": f"c4_{i}", "category": "cat4_alternative", "question": f"Q c4 {i}", "completed_subject_keys": [s1.subject_key], "relevance_subject_grades": {s0.subject_key: 2}, "forbidden_subject_keys": [s1.subject_key], "forbidden_sids": s1.syllabus_ids}
        for i in range(1, 5)
    ]
    (r24 / "outputs" / "gt_cat2_4.json").write_text(
        json.dumps({"specs": specs_24, "sanity_specs": []}, ensure_ascii=False),
        encoding="utf-8",
    )
    register_artifact(r24, "gt_cat2_4", r24 / "outputs" / "gt_cat2_4.json")
    promote_run(cat24_dir, "r1")

    # Upstream exp_a_quant promoted run
    ra = init_run_dir(exp_a_dir, "r_a")
    all_qids = [f"c1_{i}" for i in range(1, 5)] + [f"c2_{i}" for i in range(1, 5)] + [f"c3_{i}" for i in range(1, 5)] + [f"c4_{i}" for i in range(1, 5)]
    exp_a_rows = []
    for qid in all_qids:
        cat = "cat1_semantic" if qid.startswith("c1") else ("cat2_attribute" if qid.startswith("c2") else ("cat3_prereq" if qid.startswith("c3") else "cat4_alternative"))
        for cond in ("A1_pure_graph_mcp", "A4_hybrid_graphrag_mcp"):
            exp_a_rows.append(
                {
                    "condition": cond,
                    "question_id": qid,
                    "category": cat,
                    "is_sanity": False,
                    "question": f"Question {qid}",
                    "answer": f"System answer [{sid0}]",
                    "cited_codes": [sid0],
                    "cited_titles": [s0.name],
                    "unverified_codes": [],
                    "tool_calls": [{"result_summary": sid0}],
                    "metrics": {"ndcg_10": 1.0, "llm_calls": 4},
                    "error": None,
                }
            )
    (ra / "outputs" / "eval_results.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in exp_a_rows) + "\n",
        encoding="utf-8",
    )
    register_artifact(ra, "eval_results", ra / "outputs" / "eval_results.jsonl")
    promote_run(exp_a_dir, "r_a")

    # 1) Prepare 12 questions
    prep_res = exp_c_runner.main(
        ["--run-id", "run_test", "--action", "prepare", "--data-dir", str(data_dir), "--per-category", "3"],
        experiment_dir=exp_c_dir,
        cat1_dir=cat1_dir,
        cat24_dir=cat24_dir,
        exp_a_dir=exp_a_dir,
        bundle_dir=tmp_path / "no_bundle",
    )
    assert prep_res["prepare"]["question_count"] == 12
    run_dir = exp_c_dir / "runs" / "run_test"
    picked_qids = prep_res["prepare"]["question_ids"]

    # Fill human NotebookLM markdown responses (10 exact + 1 hallucinated id)
    sections = ["# NotebookLM"]
    for idx, qid in enumerate(picked_qids):
        hall = " 888888" if idx == 0 else ""
        sections.append(f"## [{qid}]\n<!-- PASTE_START -->\nおすすめは {s0.name} [{sid0}]{hall} です。\n<!-- PASTE_END -->\n")
    (run_dir / "inputs" / "notebooklm_responses.md").write_text("\n".join(sections), encoding="utf-8")

    # 2) Score C-a & build C-b kit
    score_res = exp_c_runner.main(
        ["--run-id", "run_test", "--action", "score", "--data-dir", str(data_dir), "--c-a-conditions", "A1,A4", "--compare-conditions", "A4_hybrid_graphrag_mcp"],
        experiment_dir=exp_c_dir,
        cat1_dir=cat1_dir,
        cat24_dir=cat24_dir,
        exp_a_dir=exp_a_dir,
    )
    assert score_res["c_a_quant"]["notebooklm_diagnostics"]["hallucinated_id_total"] == 1
    assert score_res["c_b_build"]["questions_included"] == 12
    assert (run_dir / "c_a_quant" / "reports" / "c_a_summary.md").exists()

    cb_zip = Path(score_res["c_b_build"]["zip_path"])
    with zipfile.ZipFile(cb_zip, "r") as zf:
        assert set(zf.namelist()) == {"exp_b_survey_kit/index.html", "exp_b_survey_kit/README.txt"}
    html_text = (run_dir / "c_b_qual" / "outputs" / "exp_b_survey_kit" / "index.html").read_text("utf-8")
    assert "NotebookLM" not in html_text
    assert "A4_hybrid_graphrag_mcp" not in html_text

    # 3) Aggregate C-b & promote
    mapping = json.loads((run_dir / "c_b_qual" / "internal" / "blind_key.json").read_text("utf-8"))["mapping"]
    resp_dir = run_dir / "c_b_qual" / "inputs" / "responses"
    resp_dir.mkdir(parents=True, exist_ok=True)
    for rater in ("human_1", "human_2"):
        ans = {}
        for qid, qmap in mapping.items():
            ans[qid] = {
                "ranks": {lbl: (1 if cond == "A4_hybrid_graphrag_mcp" else 2) for lbl, cond in qmap.items()},
                "ratings": {lbl: (5 if cond == "A4_hybrid_graphrag_mcp" else 3) for lbl, cond in qmap.items()},
                "reason_tags": ["根拠となる科目番号が信頼できる"],
                "comment": "clear",
            }
        (resp_dir / f"resp_{rater}.json").write_text(
            json.dumps({"evaluator_id": rater, "responses": ans}, ensure_ascii=False),
            encoding="utf-8",
        )

    agg_res = exp_c_runner.main(
        ["--run-id", "run_test", "--action", "aggregate-qual", "--promote"],
        experiment_dir=exp_c_dir,
        cat1_dir=cat1_dir,
        cat24_dir=cat24_dir,
        exp_a_dir=exp_a_dir,
    )
    assert agg_res["promoted"] is True
    assert agg_res["c_b_qual"]["kendall_w"] == pytest.approx(1.0)
    assert agg_res["c_b_qual"]["win_rates"]["A4_hybrid_graphrag_mcp"] == pytest.approx(1.0)
    assert (exp_c_dir / "promoted.json").exists()

    # 4) Mocked smoke test end-to-end
    smoke_q = [
        ExpAQuerySpec(question_id="sm1", category="cat1_semantic", question="Q1", relevance_grades={s0.subject_key: 2}).model_dump(),
    ]
    smoke_dir = init_run_dir(exp_a_dir, "smoke_01")
    (smoke_dir / "outputs" / "smoke_sample_queries.json").write_text(json.dumps(smoke_q), encoding="utf-8")
    register_artifact(smoke_dir, "smoke_sample_queries", smoke_dir / "outputs" / "smoke_sample_queries.json")
    smoke_eval = [
        {"condition": "A4_hybrid_graphrag_mcp", "question_id": "sm1", "category": "cat1_semantic", "is_sanity": False, "question": "Q1", "answer": f"Ans [{sid0}]", "cited_codes": [sid0], "cited_titles": [s0.name], "unverified_codes": [], "tool_calls": [], "metrics": {"ndcg_10": 1.0, "llm_calls": 3}, "error": None}
    ]
    (smoke_dir / "outputs" / "eval_results.jsonl").write_text(json.dumps(smoke_eval[0]) + "\n", encoding="utf-8")
    register_artifact(smoke_dir, "eval_results", smoke_dir / "outputs" / "eval_results.jsonl")

    class _FakeNlmModels:
        def generate_content(self, **kwargs: object) -> SimpleNamespace:
            contents = str(kwargs.get("contents", ""))
            if "Method A" in contents:
                return SimpleNamespace(
                    text=json.dumps(
                        {
                            "ranked_labels_best_to_worst": ["Method A", "Method B"],
                            "ratings": [{"label": "Method A", "score": 5}, {"label": "Method B", "score": 3}],
                            "reason_tags": ["根拠となる科目番号が信頼できる"],
                            "comment": "ok",
                        }
                    )
                )
            return SimpleNamespace(text=f"参考科目は {s0.name} [{sid0}] です。")

    fake_client = lambda: SimpleNamespace(models=_FakeNlmModels())
    monkeypatch.setattr(exp_c_runner, "make_genai_client", fake_client)
    monkeypatch.setattr(exp_c_runner, "apply_eval_runtime_env", lambda **kw: {})
    monkeypatch.setattr(sk, "make_genai_client", fake_client)
    monkeypatch.setattr(sk, "apply_eval_runtime_env", lambda **kw: {})

    sm_res = exp_c_runner.main(
        ["--run-id", "smoke_mock", "--exp-a-run", "smoke_01", "--action", "smoke", "--data-dir", str(data_dir), "--simulate-llm-raters", "2"],
        experiment_dir=exp_c_dir,
        exp_a_dir=exp_a_dir,
        bundle_dir=tmp_path / "no_bundle",
    )
    assert sm_res["c_b_build"]["questions_included"] == 1
    assert sm_res["c_b_qual"]["evaluated_questions"] == 1

    with pytest.raises(RuntimeError, match="Refusing to --promote"):
        exp_c_runner.main(
            ["--run-id", "smoke_mock", "--action", "aggregate-qual", "--promote"],
            experiment_dir=exp_c_dir,
            exp_a_dir=exp_a_dir,
        )
