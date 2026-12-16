"""Unit tests for Stage 4 (`exp_b_qual`): SHA-256 lineage, blind kit isolation, sampling, aggregation, Quant-vs-Qual & mocked smoke."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from eval.experiments.komazawa_gms_2026.exp_b_qual import runner as exp_b_runner
from eval.experiments.komazawa_gms_2026.exp_b_qual.aggregator import aggregate_komazawa_survey
from eval.experiments.komazawa_gms_2026.exp_b_qual.survey_kit import (
    build_komazawa_survey_kit,
    simulate_llm_raters_smoke,
)
from eval.experiments.komazawa_gms_2026.run_lineage import init_run_dir, promote_run, register_artifact

CONDS = (
    "A1_pure_graph_mcp",
    "A2_pure_vector_tool",
    "A3_vector_metadata_tool",
    "A4_hybrid_graphrag_mcp",
)


def _create_mock_exp_a_run(exp_a_dir: Path, run_id: str = "r_a") -> Path:
    run_dir = init_run_dir(exp_a_dir, run_id)
    out_jsonl = run_dir / "outputs" / "eval_results.jsonl"
    rows: list[dict] = []
    qspecs = [
        ("q_c1_01", "cat1_semantic", False),
        ("q_c1_02", "cat1_semantic", False),
        ("q_c2_01", "cat2_attribute", False),
        ("q_c3_01", "cat3_prereq", False),
        ("q_c4_01", "cat4_alternative", False),
        ("q_san_01", "sanity_seminar_abstention", True),
    ]
    ndcg_by_cond = {
        "A4_hybrid_graphrag_mcp": 0.90,
        "A1_pure_graph_mcp": 0.70,
        "A3_vector_metadata_tool": 0.55,
        "A2_pure_vector_tool": 0.35,
    }
    tg_by_cond = {
        "A4_hybrid_graphrag_mcp": 1.00,
        "A1_pure_graph_mcp": 0.95,
        "A3_vector_metadata_tool": 0.85,
        "A2_pure_vector_tool": 0.75,
    }
    for qid, cat, is_san in qspecs:
        for cond in CONDS:
            # Inject an older error line for q_c1_01 to verify dedupe keeps the later valid record
            if qid == "q_c1_01" and cond == "A4_hybrid_graphrag_mcp":
                rows.append({"condition": cond, "question_id": qid, "category": cat, "is_sanity": is_san, "error": "stale error"})
            rows.append(
                {
                    "condition": cond,
                    "question_id": qid,
                    "category": cat,
                    "is_sanity": is_san,
                    "question": f"Komazawa question {qid}",
                    "answer": f"BLIND_BODY_{cond}_{qid}".replace(cond, f"OPT_{CONDS.index(cond)}"),
                    "cited_codes": ["432551"],
                    "cited_titles": ["プログラミング基礎"],
                    "metrics": {
                        "ndcg_10": ndcg_by_cond[cond],
                        "condensed_ndcg_10": ndcg_by_cond[cond],
                        "tool_grounded_rate": tg_by_cond[cond],
                        "llm_calls": 4 + CONDS.index(cond),
                    },
                    "error": None,
                }
            )
    out_jsonl.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    register_artifact(run_dir, "eval_results", out_jsonl)
    promote_run(exp_a_dir, run_id)
    return out_jsonl


def test_build_kit_sampling_blind_isolation_and_sha_tamper_detection(tmp_path: Path) -> None:
    exp_a_dir = tmp_path / "exp_a_quant"
    exp_b_dir = tmp_path / "exp_b_qual"
    exp_a_dir.mkdir()
    exp_b_dir.mkdir()
    eval_jsonl = _create_mock_exp_a_run(exp_a_dir)

    # 1) Normal CLI build with per_category=1 (should drop sanity and pick 1 per main category = 4 questions)
    res = exp_b_runner.main(
        ["--run-id", "b_run1", "--action", "build", "--per-category", "1", "--seed", "77"],
        experiment_dir=exp_b_dir,
        exp_a_dir=exp_a_dir,
    )
    assert res["build"]["questions_included"] == 4

    run_dir = exp_b_dir / "runs" / "b_run1"
    html_text = (run_dir / "outputs" / "exp_b_survey_kit" / "index.html").read_text("utf-8")
    payload_text = (run_dir / "outputs" / "survey_payload_blinded.json").read_text("utf-8")
    for cond in CONDS:
        assert cond not in html_text
        assert cond not in payload_text
    assert "cat2_attribute" in html_text
    assert "cat4_alternative" in html_text
    assert "komazawa_exp_b_" in html_text

    # ZIP must not include blind_key
    with zipfile.ZipFile(run_dir / "outputs" / "exp_b_survey_kit.zip", "r") as zf:
        names = set(zf.namelist())
        assert names == {"exp_b_survey_kit/index.html", "exp_b_survey_kit/README.txt"}
        assert all("blind_key" not in n for n in names)

    # 2) Tampering upstream eval_results.jsonl must raise ValueError due to SHA-256 verification
    eval_jsonl.write_text(eval_jsonl.read_text("utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        exp_b_runner.main(
            ["--run-id", "b_run2", "--action", "build"],
            experiment_dir=exp_b_dir,
            exp_a_dir=exp_a_dir,
        )


def test_aggregate_quant_vs_qual_and_promote_safety(tmp_path: Path) -> None:
    exp_a_dir = tmp_path / "exp_a_quant"
    exp_b_dir = tmp_path / "exp_b_qual"
    exp_a_dir.mkdir()
    exp_b_dir.mkdir()
    _create_mock_exp_a_run(exp_a_dir)

    exp_b_runner.main(
        ["--run-id", "b_human", "--action", "build"],
        experiment_dir=exp_b_dir,
        exp_a_dir=exp_a_dir,
    )
    run_dir = exp_b_dir / "runs" / "b_human"
    key_obj = json.loads((run_dir / "internal" / "blind_key.json").read_text("utf-8"))
    mapping = key_obj["mapping"]
    assert len(mapping) == 5  # 2 cat1 + 1 cat2 + 1 cat3 + 1 cat4 (sanity excluded)

    pref = {
        "A4_hybrid_graphrag_mcp": (1, 5),
        "A1_pure_graph_mcp": (2, 4),
        "A3_vector_metadata_tool": (3, 3),
        "A2_pure_vector_tool": (4, 2),
    }
    resp_dir = run_dir / "inputs" / "responses"
    resp_dir.mkdir(parents=True, exist_ok=True)
    for rater in ("human_a", "human_b"):
        answers = {}
        for qid, qmap in mapping.items():
            answers[qid] = {
                "ranks": {lbl: pref[cond][0] for lbl, cond in qmap.items()},
                "ratings": {lbl: pref[cond][1] for lbl, cond in qmap.items()},
                "reason_tags": ["履修順序・前提の説明が的確"],
                "comment": "A4 clear",
            }
        (resp_dir / f"exp_b_response_{rater}.json").write_text(
            json.dumps({"evaluator_id": rater, "responses": answers}, ensure_ascii=False),
            encoding="utf-8",
        )

    agg_res = exp_b_runner.main(
        ["--run-id", "b_human", "--action", "aggregate", "--promote"],
        experiment_dir=exp_b_dir,
        exp_a_dir=exp_a_dir,
    )
    assert agg_res["promoted"] is True
    assert agg_res["summary"]["kendall_w"] == pytest.approx(1.0)
    assert agg_res["summary"]["alignment"]["spearman_rating_vs_ndcg10"] == pytest.approx(1.0)
    assert (exp_b_dir / "promoted.json").exists()
    assert (run_dir / "reports" / "quant_vs_qual_report.md").exists()

    summary_json = json.loads((run_dir / "outputs" / "exp_b_summary.json").read_text("utf-8"))
    assert summary_json["conditions"]["A4_hybrid_graphrag_mcp"]["win_rate"] == pytest.approx(1.0)
    assert summary_json["pairwise_win_rate"]["A4_hybrid_graphrag_mcp"]["A1_pure_graph_mcp"] == pytest.approx(1.0)
    assert summary_json["wilcoxon_vs_target"]["A1_pure_graph_mcp"]["rank_p_wilcoxon"] < 0.01


def test_smoke_simulation_mocked_and_promote_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from eval.experiments.komazawa_gms_2026.exp_b_qual import survey_kit as sk

    exp_a_dir = tmp_path / "exp_a_quant"
    exp_b_dir = tmp_path / "exp_b_qual"
    exp_a_dir.mkdir()
    exp_b_dir.mkdir()
    _create_mock_exp_a_run(exp_a_dir, run_id="smoke_01")
    # Remove promoted.json so `--exp-a-run smoke_01` is explicitly tested
    (exp_a_dir / "promoted.json").unlink()

    class _FakeModels:
        def generate_content(self, **kwargs: object) -> SimpleNamespace:
            payload = json.dumps(
                {
                    "ranked_labels_best_to_worst": ["Method B", "Method A", "Method D", "Method C"],
                    "ratings": [
                        {"label": "Method B", "score": 5},
                        {"label": "Method A", "score": 4},
                        {"label": "Method D", "score": 3},
                        {"label": "Method C", "score": 2},
                    ],
                    "reason_tags": ["根拠となる科目番号が信頼できる"],
                    "comment": "mock simulation",
                },
                ensure_ascii=False,
            )
            return SimpleNamespace(text=payload)

    monkeypatch.setattr(sk, "make_genai_client", lambda: SimpleNamespace(models=_FakeModels()))
    monkeypatch.setattr(sk, "apply_eval_runtime_env", lambda **kwargs: {})

    res = exp_b_runner.main(
        ["--run-id", "smoke_01", "--exp-a-run", "smoke_01", "--action", "smoke", "--simulate-llm-raters", "2"],
        experiment_dir=exp_b_dir,
        exp_a_dir=exp_a_dir,
    )
    assert res["build"]["questions_included"] == 6  # includes sanity in smoke mode
    assert len(res["simulated_files"]) == 2
    assert res["summary"]["evaluated_questions"] == 6

    summary_md = (exp_b_dir / "runs" / "smoke_01" / "reports" / "exp_b_summary.md").read_text("utf-8")
    assert "[SMOKE SIMULATION]" in summary_md

    with pytest.raises(RuntimeError, match="Refusing to --promote simulated smoke responses"):
        exp_b_runner.main(
            ["--run-id", "smoke_01", "--exp-a-run", "smoke_01", "--action", "aggregate", "--promote"],
            experiment_dir=exp_b_dir,
            exp_a_dir=exp_a_dir,
        )
