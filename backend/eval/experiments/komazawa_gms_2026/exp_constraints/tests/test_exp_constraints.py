"""Unit tests for Stage 6 (`exp_constraints`): GM constraint_tools fixes, 20/4 specs, auditor, McNemar & CLI."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent import constraint_tools
from eval.experiments.komazawa_gms_2026.cat1_gt.subject_catalog import DEFAULT_KOMAZAWA_DIR
from eval.experiments.komazawa_gms_2026.exp_constraints import runner as exp_con_runner
from eval.experiments.komazawa_gms_2026.exp_constraints import specs_builder as sb
from eval.experiments.komazawa_gms_2026.exp_constraints.auditor import audit_and_summarize_stage6
from eval.experiments.komazawa_gms_2026.run_lineage import init_run_dir


def _resolve_komazawa_dir() -> Path | None:
    for cand in (DEFAULT_KOMAZAWA_DIR, Path("/tmp/komazawa_data")):
        if (cand / "gms_specialized_courses_detail.json").exists():
            return cand
    return None


def test_constraint_tools_gms_nfkc_and_zero_credit_preservation(monkeypatch: pytest.MonkeyPatch) -> None:
    # 1) NFKC matching: "基礎セミナーa" in mandatory_courses_completed matches "基礎セミナーａ"
    grad = {
        "department_code": "GM",
        "total_credits": 132.0,
        "general_education_credits": 14.0,
        "general_designated_credits": 0.0,
        "foreign_language_credits": 0.0,
        "major_credits": 98.0,
        "major_required_credits": 22.0,
        "major_elective_required_credits": 12.0,
        "wide_elective_credits": 20.0,
        "annual_credit_cap": 49,
        "online_credit_cap": 68,
        "elective_required_groups_json": {"1": 4.0, "2": 4.0, "3": 2.0, "4": 2.0},
        "thesis_requirements": {"mandatory_courses_completed": ["基礎セミナーa", "基礎セミナーb"]},
    }
    comp = [
        {"syllabus_id": "400001", "subject_name": "基礎セミナーａ", "credits": 2.0, "requirement_type": "elective", "field_category": "【専門演習】1年次 基礎セミナー"},
        {"syllabus_id": "400002", "subject_name": "基礎セミナーｂ", "credits": 2.0, "requirement_type": "elective", "field_category": "【専門演習】1年次 基礎セミナー"},
    ]
    st = constraint_tools.compute_plan_status(completed_rows=comp, planned_rows=[], grad_req=grad, master_classifications=[])
    assert st["thesis_eligibility_completed_only"]["missing_mandatory_labs"] == []

    # 2) get_graduation_requirements must preserve 0.0 instead of falling back to Kansai 12.0
    async def _fake_fetch(dept: str) -> tuple[dict, list]:
        return {**grad, "requirement_id": "GMS_GM_2026", "academic_year": 2026, "faculty_name": "GMS", "department_name": "GMS"}, []

    monkeypatch.setattr(constraint_tools, "_fetch_grad_req_and_master", _fake_fetch)
    out = asyncio.run(constraint_tools.get_graduation_requirements("GM"))
    assert out["credit_requirements"]["general_designated_credits"] == 0.0
    assert out["credit_requirements"]["foreign_language_credits"] == 0.0
    assert out["credit_requirements"]["wide_elective_credits"] == 20.0
    assert out["annual_credit_cap"] == 49
    assert out["online_credit_cap"] == 68
    assert out["elective_required_groups"] == {"1": 4.0, "2": 4.0, "3": 2.0, "4": 2.0}


@pytest.mark.skipif(
    _resolve_komazawa_dir() is None,
    reason="Komazawa parsed data not present",
)
def test_stage6_specs_smoke_auditor_and_runner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = _resolve_komazawa_dir()
    assert data_dir is not None

    specs_20 = sb.build_stage6_specs(data_dir)
    assert len(specs_20) == 20
    smoke_4 = sb.build_smoke_constraint_specs(data_dir)
    assert len(smoke_4) == 4

    # Mock LLM smoke rephrase keeping IDs
    class _FakeModels:
        def generate_content(self, **kwargs: object) -> SimpleNamespace:
            items = [
                {
                    "question_id": sp.question_id,
                    "question": f"相談です。既修得 {sp.completed_syllabus_ids[:2]} 計画 {sp.planned_syllabus_ids[:2]} で判定してください。",
                }
                for sp in smoke_4
            ]
            return SimpleNamespace(text=json.dumps(items, ensure_ascii=False))

    monkeypatch.setattr(sb, "make_genai_client", lambda: SimpleNamespace(models=_FakeModels()))
    rephrased = sb.generate_smoke_constraint_queries_with_llm(smoke_4)
    assert len(rephrased) == 4
    assert rephrased[0].question.startswith("相談です。")

    # Test auditor + runner --re-score --promote
    exp_dir = tmp_path / "exp_constraints"
    exp_dir.mkdir()
    (exp_dir / "runbook_template.md").write_text("# Stage 6 Runbook\n", encoding="utf-8")
    run_dir = init_run_dir(exp_dir, "r1")
    (run_dir / "outputs" / "constraint_specs.json").write_text(
        json.dumps([s.model_dump() for s in smoke_4], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    fake_records = []
    for sp in smoke_4:
        fake_records.append(
            {
                "condition": "C0_baseline_restricted",
                "question_id": sp.question_id,
                "aspect": sp.aspect,
                "question": sp.question,
                "answer": "そのデータは準備中のため、お答えできません。",
                "cited_codes": [],
                "unverified_codes": [],
                "tool_calls": [],
                "llm_calls": 1,
                "latency_ms": 200,
                "error": None,
            }
        )
        ans_parts = [" ".join(sp.decision_keywords), " ".join(sp.expected_numbers)]
        if sp.risk_annotation_required:
            ans_parts.append("[高リスク: 要調整 注意] " + " ".join(sp.required_risk_keywords))
        fake_records.append(
            {
                "condition": "C1_proposed_constraint_reasoning",
                "question_id": sp.question_id,
                "aspect": sp.aspect,
                "question": sp.question,
                "answer": " / ".join(ans_parts),
                "cited_codes": [],
                "unverified_codes": [],
                "tool_calls": [
                    {"name": "get_graduation_requirements"},
                    {"name": "summarize_plan_status"},
                ],
                "llm_calls": 3,
                "latency_ms": 600,
                "error": None,
            }
        )

    (run_dir / "outputs" / "eval_results.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in fake_records) + "\n",
        encoding="utf-8",
    )

    out = exp_con_runner.main(
        ["--run-id", "r1", "--data-dir", str(data_dir), "--smoke-sample", "--re-score", "--promote"],
        experiment_dir=exp_dir,
    )
    assert out["summary"]["C0_baseline_restricted"]["refusal_rate"] == pytest.approx(1.0)
    assert out["summary"]["C1_proposed_constraint_reasoning"]["decision_accuracy"] == pytest.approx(1.0)
    assert out["summary"]["C1_proposed_constraint_reasoning"]["risk_annotation_rate"] == pytest.approx(1.0)
    assert (run_dir / "reports" / "constraints_summary.md").exists()
    assert (run_dir / "reports" / "per_question_audit.md").exists()
    assert (exp_dir / "promoted.json").exists()
