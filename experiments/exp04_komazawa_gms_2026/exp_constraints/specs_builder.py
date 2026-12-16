"""Stage 6 (`exp_constraints`) Deterministic 20-Query Specs & Smoke Sample Builder."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agent import constraint_tools
from experiments.exp04_komazawa_gms_2026.cat1_gt.subject_catalog import DEFAULT_KOMAZAWA_DIR
from experiments.exp03_kansai_2026.scripts.kansai_constraint_eval import ConstraintQuerySpec
from experiments.shared.env import DEFAULT_EVAL_AGENT_MODEL, make_genai_client
from experiments.exp04_komazawa_gms_2026.legacy_specs.komazawa_benchmark_builder import _load_sources, build_komazawa_20_constraints_specs

class KomazawaConstraintSpec(ConstraintQuerySpec):
    aspect: str
    expected_decision: str


_SMOKE_SCENARIO_IDS: tuple[str, ...] = (
    "gms_expc_02",  # elective_required_group_gap (①〜④枠別不足)
    "gms_expc_05",  # annual_credit_cap_exceeded (年間49単位上限超過警告)
    "gms_expc_08",  # paired_slot_conflict (週2回ペア曜限衝突)
    "gms_expc_10",  # thesis_4y_set_registration (卒業研究＋応用演習セット登録)
)


def _fmt_int_or_float(val: float | int) -> str:
    f = float(val)
    return str(int(f)) if f.is_integer() else f"{f:.1f}"


def _enrich_spec_from_gt(raw: dict[str, Any]) -> KomazawaConstraintSpec:
    """Validate & align expected_numbers/keywords with exact `compute_plan_status` output."""
    gt = raw.get("computed_ground_truth") or {}
    qid = str(raw["question_id"])
    nums = list(raw.get("expected_numbers") or [])
    dec_kws = list(raw.get("decision_keywords") or [])

    rem = gt.get("remaining_credits") or {}
    proj = gt.get("projected_credits") or {}
    ann = gt.get("annual_credit_cap_status") or {}
    onl = gt.get("online_credit_cap_status") or {}
    tt = gt.get("timetable_summary") or {}

    if qid == "gms_expc_01" and "total_credits" in rem:
        nums = [_fmt_int_or_float(rem["total_credits"])]
        dec_kws = ["単位", "残り"]
    elif qid == "gms_expc_02":
        nums = ["4", "2"]
        dec_kws = ["選択必修", "単位"]
    elif qid in ("gms_expc_03", "gms_expc_04") and "major_elective_required" in proj:
        nums = [_fmt_int_or_float(proj["major_elective_required"])]
        dec_kws = ["選択必修", "単位"]
    elif qid in ("gms_expc_05", "gms_expc_06") and "planned_total_credits" in ann:
        nums = ["49", _fmt_int_or_float(ann["planned_total_credits"])]
        dec_kws = ["49", "上限"]
    elif qid == "gms_expc_07" and "online_credits" in onl:
        nums = ["68", _fmt_int_or_float(onl["online_credits"])]
        dec_kws = ["68", "オンライン"]
    elif qid == "gms_expc_08":
        conflicts = tt.get("schedule_conflicts") or []
        dec_kws = ["重複"] if conflicts else ["曜限"]
        nums = []
    elif qid == "gms_expc_10":
        dec_kws = ["応用演習", "卒業研究"]
    elif qid == "gms_expc_14":
        dec_kws = ["Oral Communication"]
    elif qid == "gms_expc_20" and "total" in proj:
        nums = [_fmt_int_or_float(proj["total"])]
        dec_kws = ["単位", "選択必修"]

    updated = {
        **raw,
        "expected_numbers": nums,
        "decision_keywords": dec_kws,
    }
    return KomazawaConstraintSpec.model_validate(updated)


def _repair_paired_conflict_scenario(raw_specs: list[dict[str, Any]], data_dir: Path) -> None:
    """Ensure `gms_expc_08` genuinely contains a real paired-slot timetable collision."""
    target = next((r for r in raw_specs if r.get("question_id") == "gms_expc_08"), None)
    if target is None:
        return
    conflicts = (target.get("computed_ground_truth") or {}).get("timetable_summary", {}).get("schedule_conflicts") or []
    if conflicts:
        return
    courses, _, reqs, _ = _load_sources(data_dir)
    grad = reqs["graduation_requirement"]
    master = reqs["courses"]
    by_sid = {str(c["syllabus_id"]): c for c in courses}
    paired_courses = [c for c in courses if c.get("paired_slots")]
    for pc in paired_courses:
        pc_sid = str(pc["syllabus_id"])
        pslots = {tok for tok in (pc.get("paired_slots") or [])}
        pc_sem = str(pc.get("semester") or "")
        colliders = [
            c
            for c in courses
            if str(c["syllabus_id"]) != pc_sid
            and str(c.get("semester") or "") == pc_sem
            and any(s in str(c.get("term_schedule") or "").replace("・", "") for s in pslots)
        ]
        if colliders:
            new_plan = [pc_sid, str(colliders[0]["syllabus_id"])]
            gt = constraint_tools.compute_plan_status(
                completed_rows=[],
                planned_rows=[dict(by_sid[s]) for s in new_plan if s in by_sid],
                grad_req=grad,
                master_classifications=master,
            )
            if (gt.get("timetable_summary") or {}).get("schedule_conflicts"):
                target["planned_syllabus_ids"] = new_plan
                target["computed_ground_truth"] = gt
                target["question"] = (
                    f"駒澤大学GMS学部（department_code='GM'）の学生です。"
                    f"修得済み syllabus_id=[]、今期履修計画 syllabus_id={new_plan} について、"
                    f"週2回ペア曜限を含む時間割重複の有無とリスク・調整案を教えてください。"
                )
                return


def build_stage6_specs(data_dir: Path = DEFAULT_KOMAZAWA_DIR) -> list[KomazawaConstraintSpec]:
    """Build all 20 deterministic Komazawa GMS constraint test scenarios."""
    raw_specs = build_komazawa_20_constraints_specs(data_dir)
    _repair_paired_conflict_scenario(raw_specs, data_dir)
    return [_enrich_spec_from_gt(r) for r in raw_specs]


def build_smoke_constraint_specs(data_dir: Path = DEFAULT_KOMAZAWA_DIR) -> list[KomazawaConstraintSpec]:
    """Select 4 representative scenarios covering groups, annual cap, paired slots, and thesis rules."""
    all_specs = build_stage6_specs(data_dir)
    by_id = {s.question_id: s for s in all_specs}
    picked = [by_id[qid] for qid in _SMOKE_SCENARIO_IDS if qid in by_id]
    return picked if picked else all_specs[:4]


def generate_smoke_constraint_queries_with_llm(
    specs: list[KomazawaConstraintSpec],
    *,
    model: str = DEFAULT_EVAL_AGENT_MODEL,
) -> list[KomazawaConstraintSpec]:
    """Rephrase smoke scenario questions naturally via Gemini while keeping fixed syllabus_id plans & GT."""
    client = make_genai_client()
    items_desc = "\n".join(
        f"- {sp.question_id} ({sp.aspect}): 観点=「{sp.rationale}」, "
        f"修得済み syllabus_id={sp.completed_syllabus_ids}, 計画中 syllabus_id={sp.planned_syllabus_ids}"
        for sp in specs
    )
    prompt = (
        "あなたは駒澤大学GMS学部（department_code='GM'）の履修相談システム疎通確認用の質問文ライターです。\n"
        "以下の各シナリオについて、指定された修得済み syllabus_id と計画中 syllabus_id を正確に文中に含めた自然な学生の相談文を日本語で作成してください。\n"
        "必ず次の JSON 配列のみで出力してください（ID の改変は禁止）:\n"
        '[{"question_id": "...", "question": "..."}]\n\n'
        f"{items_desc}"
    )
    res = client.models.generate_content(model=model, contents=prompt)
    raw = (res.text or "").strip()
    if raw.startswith("```"):
        raw = raw.split("```", 2)[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()
    rewritten = {str(x["question_id"]): str(x["question"]) for x in json.loads(raw)}
    out: list[KomazawaConstraintSpec] = []
    for sp in specs:
        q = rewritten.get(sp.question_id, "").strip()
        if q and all(sid in q for sid in [*sp.completed_syllabus_ids[:2], *sp.planned_syllabus_ids[:2]]):
            out.append(sp.model_copy(update={"question": q}))
        else:
            out.append(sp)
    return out
