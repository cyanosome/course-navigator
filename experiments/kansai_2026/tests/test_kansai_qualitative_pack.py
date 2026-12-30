"""実験 B（スタンドアロン HTML/ZIP キット生成・ブラインド鍵隔離・JSON 集計）の単体テスト。"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from experiments.shared.qualitative_pack import BLIND_LABELS, aggregate_survey_responses, build_survey_kit


def test_build_survey_kit_and_aggregate_roundtrip(tmp_path: Path):
    runs_jsonl = tmp_path / "exp_a.jsonl"
    conds = ("A1_pure_graph_mcp", "A2_pure_vector_tool", "A3_vector_metadata_tool", "A4_hybrid_graphrag_mcp")
    lines = []
    for qid, cat in (("q01", "cat1_semantic"), ("q02", "cat3_prereq")):
        for idx, cond in enumerate(conds):
            lines.append(
                json.dumps(
                    {
                        "condition": cond,
                        "question_id": qid,
                        "category": cat,
                        "question": f"{qid} の相談",
                        "answer": f"ANSWER_BODY_OPT{idx}_{qid}",
                        "cited_codes": ["162246"],
                        "cited_titles": ["物理化学１"],
                        "error": None,
                    },
                    ensure_ascii=False,
                )
            )
    runs_jsonl.write_text("\n".join(lines) + "\n", "utf-8")

    kit_dir = tmp_path / "survey_kit"
    zip_path = tmp_path / "survey_kit.zip"
    key_path = tmp_path / "internal" / "blind_key.json"
    res = build_survey_kit(
        runs_jsonl=runs_jsonl,
        kit_dir=kit_dir,
        zip_path=zip_path,
        blind_key_path=key_path,
    )
    assert res["questions_included"] == 2
    assert key_path.is_file()
    html_text = (kit_dir / "index.html").read_text("utf-8")
    assert "ANSWER_BODY_OPT3_q01" in html_text
    # 実際の条件名はブラインド化されていること
    for cond in conds:
        assert cond not in html_text

    # ZIP に blind_key が含まれないことを検証
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        assert "exp_b_survey_kit/index.html" in names
        assert "exp_b_survey_kit/README.txt" in names
        assert all("blind_key" not in n for n in names)

    # 2 人の回答 JSON をシミュレート（常に A4 を 1 位、A1 を 2 位、A3 を 3 位、A2 を 4 位にする）
    mapping = json.loads(key_path.read_text("utf-8"))["mapping"]
    pref_order = {
        "A4_hybrid_graphrag_mcp": (1, 5),
        "A1_pure_graph_mcp": (2, 4),
        "A3_vector_metadata_tool": (3, 3),
        "A2_pure_vector_tool": (4, 2),
    }
    resp_dir = tmp_path / "responses"
    resp_dir.mkdir()
    for rater in ("alice", "bob"):
        responses = {}
        for qid, qmap in mapping.items():
            ranks = {}
            ratings = {}
            for blind_label, cond in qmap.items():
                rk, sc = pref_order[cond]
                ranks[blind_label] = rk
                ratings[blind_label] = sc
            responses[qid] = {
                "ranks": ranks,
                "ratings": ratings,
                "reason_tags": ["履修順序・前提の説明が的確"],
                "comment": "good",
            }
        (resp_dir / f"exp_b_response_{rater}.json").write_text(
            json.dumps({"evaluator_id": rater, "responses": responses}, ensure_ascii=False),
            "utf-8",
        )

    agg = aggregate_survey_responses(
        responses_dir=resp_dir,
        blind_key_path=key_path,
        runs_jsonl=runs_jsonl,
        summary_md_path=tmp_path / "exp_b_summary.md",
        summary_json_path=tmp_path / "exp_b_summary.json",
    )
    assert agg["total_questions_ranked"] == 4
    assert agg["kendall_w"] == pytest.approx(1.0)
    assert agg["conditions"]["A4_hybrid_graphrag_mcp"]["win_rate"] == pytest.approx(1.0)
    assert agg["conditions"]["A4_hybrid_graphrag_mcp"]["mean_rank"] == pytest.approx(1.0)
    assert agg["conditions"]["A2_pure_vector_tool"]["mean_rating"] == pytest.approx(2.0)
