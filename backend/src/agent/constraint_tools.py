"""[EXPERIMENTAL - Exp C] 制度制約（卒業要件・科目区分・決定論的プラン状態集計）ツール群。

注意:
- 本モジュールは DBS184 実験 C（制度制約 LLM 自己推論）向けの実験的機能です。
- 数値計算（単位合算・残単位・卒業研究着手判定・空きコマ/曜限衝突の特定）を LLM に推論させず、
  `summarize_plan_status` 内の純粋関数 `compute_plan_status` で決定論的に計算して返します。
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from agent import deps
from agent.grounding import normalize_codes
from course_core.repositories import (
    postgres_courses_repo,
    postgres_departments_repo,
    postgres_requirements_repo,
)
from course_core.university import UniversityManager

__all__ = [
    "compute_plan_status",
    "get_graduation_requirements",
    "lookup_course_classifications",
    "summarize_plan_status",
]

_DAYS = ("月", "火", "水", "木", "金")
_PERIODS = ("1", "2", "3", "4", "5")
_ALL_STANDARD_SLOTS = [f"{d}{p}" for d in _DAYS for p in _PERIODS]
_SLOT_TOKEN_RE = re.compile(r"([月火水木金])\s*([1-6])")


def _to_float(val: Any) -> float:
    if val is None:
        return 0.0
    return float(val)


def _extract_slots(term_schedule: str | None, paired_slots: Any = None) -> list[str]:
    slots: list[str] = []
    if term_schedule:
        slots.extend(f"{m.group(1)}{m.group(2)}" for m in _SLOT_TOKEN_RE.finditer(str(term_schedule)))
    if paired_slots:
        if isinstance(paired_slots, str):
            try:
                paired_slots = json.loads(paired_slots)
            except Exception:
                paired_slots = [paired_slots]
        if isinstance(paired_slots, (list, tuple)):
            for ps in paired_slots:
                for m in _SLOT_TOKEN_RE.finditer(str(ps).replace("・", "")):
                    tok = f"{m.group(1)}{m.group(2)}"
                    if tok not in slots:
                        slots.append(tok)
    return slots


def _expand_semesters(semester: str | None, *, use_zenki_kouki: bool = False) -> list[str]:
    s = (semester or "").strip()
    if s == "通年":
        return ["前期", "後期"] if use_zenki_kouki else ["春", "秋"]
    if "前期" in s or "春" in s:
        return ["前期"] if use_zenki_kouki else ["春"]
    if "後期" in s or "秋" in s:
        return ["後期"] if use_zenki_kouki else ["秋"]
    return [s] if s else []


def _classify_credit_bucket(row: Mapping[str, Any]) -> str:
    """科目行と course_requirements メタデータから単位バケットを決定論的に分類する。"""
    req_type = row.get("requirement_type") or row.get("kind")
    bcode = str(row.get("bulletin_code") or "")
    field = str(row.get("field_category") or "")
    name = str(row.get("subject_name") or "")

    # 一般教養・指定科目 (関西大: bulletin_code が GEC* または 専門以外の field_category)
    if bcode.startswith("GEC") or (field and not field.startswith("【専門") and not field.startswith("【卒業")):
        return "general_designated"
    if req_type == "required":
        return "major_required"
    if req_type == "elective_required":
        return "major_elective_required"
    if req_type == "elective":
        return "major_elective"

    depts = set(row.get("department_codes") or [])
    if "00901" in depts or any(lang in name for lang in ("英語", "ドイツ語", "フランス語", "中国語", "コリア語")):
        if "基礎化学英語" in name or "外国書講読" in name:
            return "major_elective"
        if any(lang in name for lang in ("英語", "ドイツ語", "フランス語", "中国語", "コリア語")):
            return "foreign_language"
        return "general_other"
    return "major_elective"


def compute_plan_status(
    *,
    completed_rows: Sequence[Mapping[str, Any]],
    planned_rows: Sequence[Mapping[str, Any]],
    grad_req: Mapping[str, Any],
    master_classifications: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """[EXPERIMENTAL - Exp C] 履修済み・計画中科目の区分単位、残単位、卒研着手要件、空きコマを決定論的に集計する。"""
    thesis = grad_req.get("thesis_requirements") or {}
    if isinstance(thesis, str):
        thesis = json.loads(thesis)

    seen_course_codes: dict[str, str] = {}
    duplicate_warnings: list[str] = []

    def _accumulate(rows: Sequence[Mapping[str, Any]], label: str) -> dict[str, float]:
        totals: dict[str, float] = {
            "total": 0.0,
            "general_designated": 0.0,
            "general_other": 0.0,
            "foreign_language": 0.0,
            "major_required": 0.0,
            "major_elective_required": 0.0,
            "major_elective": 0.0,
        }
        for r in rows:
            sid = str(r["syllabus_id"])
            ccode = str(r.get("course_code") or sid)
            credits = _to_float(r.get("credits"))
            if ccode in seen_course_codes:
                duplicate_warnings.append(
                    f"{r.get('subject_name')} ({sid} / course_code={ccode}) は既カウント済み ({seen_course_codes[ccode]}) と重複しています"
                )
                continue
            seen_course_codes[ccode] = f"{label}:{sid}"
            bucket = _classify_credit_bucket(r)
            totals[bucket] = round(totals[bucket] + credits, 1)
            totals["total"] = round(totals["total"] + credits, 1)
        return totals

    comp_totals = _accumulate(completed_rows, "completed")
    plan_totals = _accumulate(planned_rows, "planned")

    projected: dict[str, float] = {
        k: round(comp_totals[k] + plan_totals[k], 1) for k in comp_totals
    }

    dept_code = str(grad_req.get("department_code") or "031")
    university_code = str(
        grad_req.get("university_code") or ("komazawa" if dept_code == "GM" else "kansai")
    )
    policy = UniversityManager.get(university_code)
    is_gms = university_code == "komazawa"

    # rules_notes: 大学別ポリシーで指定科目・選択必修超過分の配分を決定
    gen_des_req = _to_float(grad_req.get("general_designated_credits") or (0.0 if is_gms else 12.0))
    total_req = _to_float(grad_req.get("total_credits") or (132.0 if is_gms else 128.0))
    gen_total_req = _to_float(grad_req.get("general_education_credits") or (14.0 if is_gms else 20.0))
    fl_req = _to_float(grad_req.get("foreign_language_credits") or (0.0 if is_gms else 12.0))
    major_req_total = _to_float(grad_req.get("major_credits") or (98.0 if is_gms else 96.0))
    major_compulsory_req = _to_float(grad_req.get("major_required_credits") or (22.0 if is_gms else 53.0))
    major_el_req_req = _to_float(grad_req.get("major_elective_required_credits") or (12.0 if is_gms else 30.0))
    wide_req = _to_float(grad_req.get("wide_elective_credits") or (20.0 if is_gms else 0.0))

    overflow = policy.allocate_elective_overflow(
        general_designated_earned=projected["general_designated"],
        general_designated_required=gen_des_req,
        major_elective_required_earned=projected["major_elective_required"],
        major_elective_required_target=major_el_req_req,
        wide_elective_target=wide_req,
    )
    excess_gen_des = overflow.designated_overflow_to_elective
    projected_major_elective_effective = round(
        projected["major_elective"]
        + excess_gen_des
        + overflow.elective_required_overflow_to_wide
        + overflow.major_elective_overflow_to_elective,
        1,
    )
    if is_gms:
        major_elective_target = max(0.0, round(major_req_total - major_compulsory_req - major_el_req_req, 1))
        wide_earned = max(0.0, round(projected_major_elective_effective - major_elective_target, 1))
        projected_gen_effective = round(projected["general_designated"] + projected["general_other"], 1)
    else:
        wide_earned = 0.0
        projected_gen_effective = round(
            min(projected["general_designated"], gen_des_req) + projected["general_other"], 1
        )

    projected_major_total = round(
        projected["major_required"] + projected["major_elective_required"] + projected_major_elective_effective,
        1,
    )

    remaining = {
        "total_credits": max(0.0, round(total_req - projected["total"], 1)),
        "general_education_credits": max(0.0, round(gen_total_req - projected_gen_effective, 1)),
        "general_designated_credits": max(0.0, round(gen_des_req - projected["general_designated"], 1)),
        "foreign_language_credits": max(0.0, round(fl_req - projected["foreign_language"], 1)),
        "major_credits": max(0.0, round(major_req_total - projected_major_total, 1)),
        "major_required_credits": max(0.0, round(major_compulsory_req - projected["major_required"], 1)),
        "major_elective_required_credits": max(0.0, round(major_el_req_req - projected["major_elective_required"], 1)),
    }
    if is_gms:
        remaining["wide_elective_credits"] = max(0.0, round(wide_req - wide_earned, 1))

    # 未達必修 / 未達選択必修・特別研究着手要件の集計
    comp_sids = {str(r["syllabus_id"]) for r in completed_rows}
    comp_names = {str(r.get("subject_name") or "") for r in completed_rows}
    proj_sids = comp_sids | {str(r["syllabus_id"]) for r in planned_rows}
    proj_names = comp_names | {str(r.get("subject_name") or "") for r in planned_rows}

    # マスター上の専門必修・一般指定必修を重複名なしで整理（卒研除く通常必修の未達カウント）
    unfulfilled_required_comp_only: list[dict[str, Any]] = []
    unfulfilled_required_with_plan: list[dict[str, Any]] = []
    elective_req_remaining: list[dict[str, Any]] = []
    seen_master_names: set[str] = set()

    for m in master_classifications:
        m_name = str(m.get("subject_name_bulletin") or m.get("subject_name") or "")
        if not m_name or m_name in seen_master_names:
            continue
        seen_master_names.add(m_name)
        m_sids = {str(s) for s in (m.get("matched_syllabus_ids") or [m.get("syllabus_id")] if (m.get("matched_syllabus_ids") or m.get("syllabus_id")) else [])}
        m_type = str(m.get("requirement_type") or "")
        m_bcode = str(m.get("bulletin_code") or "")
        m_credits = _to_float(m.get("credits"))
        m_year = m.get("assigned_year")

        in_comp = bool(m_sids & comp_sids) or any(m_name.replace("Ⅰ", "１").replace("Ⅱ", "２") in cn for cn in comp_names)
        in_proj = bool(m_sids & proj_sids) or any(m_name.replace("Ⅰ", "１").replace("Ⅱ", "２") in pn for pn in proj_names)

        # 特別研究Ⅰ/Ⅱ は卒研着手要件の「未修得専門必修」母数から通常除外するが一覧には残す
        is_major_req = m_type == "required" and not m_bcode.startswith("GEC") and not m.get("field_category")
        if is_major_req and not m_name.startswith("特別研究"):
            info = {"subject_name": m_name, "credits": m_credits, "assigned_year": m_year, "syllabus_ids": sorted(m_sids)}
            if not in_comp:
                unfulfilled_required_comp_only.append(info)
            if not in_proj:
                unfulfilled_required_with_plan.append(info)
        elif m_type == "elective_required" and not in_proj:
            elective_req_remaining.append(
                {"subject_name": m_name, "credits": m_credits, "assigned_year": m_year, "syllabus_ids": sorted(m_sids)}
            )

    def _thesis_check(
        *,
        unearned_items: list[dict[str, Any]],
        elective_req_credits: float,
        taken_names: set[str],
    ) -> dict[str, Any]:
        max_courses = int(thesis.get("max_unearned_required_courses", 4))
        max_credits = _to_float(thesis.get("max_unearned_required_credits", 8))
        min_el_req = _to_float(thesis.get("min_major_elective_required_credits", 24.0))
        mandatory = list(thesis.get("mandatory_courses_completed") or ["化学工学実験", "有機化学実験"])

        unearned_count = len(unearned_items)
        unearned_credits = round(sum(_to_float(i["credits"]) for i in unearned_items), 1)
        missing_mandatory = [
            req_name
            for req_name in mandatory
            if not any(
                unicodedata.normalize("NFKC", req_name).lower() in unicodedata.normalize("NFKC", tn).lower()
                for tn in taken_names
            )
        ]
        cond_courses = unearned_count <= max_courses
        cond_credits = unearned_credits <= max_credits
        cond_el_req = elective_req_credits >= min_el_req
        cond_mandatory = len(missing_mandatory) == 0
        has_kenkyu1 = any(("特別研究１" in tn or "特別研究Ⅰ" in tn) for tn in taken_names)

        return {
            "eligible_for_thesis_1": cond_courses and cond_credits and cond_el_req and cond_mandatory,
            "eligible_for_thesis_2": cond_courses and cond_credits and cond_el_req and cond_mandatory and has_kenkyu1,
            "unearned_major_required_courses": unearned_count,
            "max_unearned_required_courses": max_courses,
            "unearned_major_required_credits": unearned_credits,
            "max_unearned_required_credits": max_credits,
            "major_elective_required_credits": elective_req_credits,
            "min_major_elective_required_credits": min_el_req,
            "missing_mandatory_labs": missing_mandatory,
            "thesis_1_completed": has_kenkyu1,
        }

    thesis_completed_only = _thesis_check(
        unearned_items=unfulfilled_required_comp_only,
        elective_req_credits=comp_totals["major_elective_required"],
        taken_names=comp_names,
    )
    thesis_with_planned = _thesis_check(
        unearned_items=unfulfilled_required_with_plan,
        elective_req_credits=projected["major_elective_required"],
        taken_names=proj_names,
    )

    # 時間割（planned_rows）の空きコマ・曜限重複チェック（週2回 paired_slots 対応）
    sem_keys = ("前期", "後期") if is_gms else ("春", "秋")
    occupied: dict[str, dict[str, list[dict[str, Any]]]] = {s: defaultdict(list) for s in sem_keys}
    for r in planned_rows:
        sems = _expand_semesters(r.get("semester"), use_zenki_kouki=is_gms)
        slots = _extract_slots(r.get("term_schedule"), r.get("paired_slots"))
        for sem in sems:
            if sem not in occupied:
                occupied[sem] = defaultdict(list)
            for sl in slots:
                occupied[sem][sl].append(
                    {
                        "syllabus_id": str(r["syllabus_id"]),
                        "subject_name": r.get("subject_name"),
                        "year_range": r.get("year_range"),
                    }
                )

    conflicts: list[dict[str, Any]] = []
    free_slots: dict[str, list[str]] = {}
    for sem in sem_keys:
        sem_occ = occupied.get(sem, {})
        free_slots[sem] = [sl for sl in _ALL_STANDARD_SLOTS if sl not in sem_occ]
        for sl, entries in sorted(sem_occ.items()):
            if len(entries) > 1:
                conflicts.append({"semester": sem, "slot": sl, "courses": entries})

    # 選択必修①〜④、年間上限、オンライン68単位上限、抽選/登録方法リスク（RDB制約値から計算）
    el_groups_req = grad_req.get("elective_required_groups_json") or {}
    if isinstance(el_groups_req, str):
        el_groups_req = json.loads(el_groups_req)
    el_groups_status: dict[str, dict[str, float]] = {}
    if el_groups_req:
        earned_by_grp: dict[str, float] = defaultdict(float)
        for r in (*completed_rows, *planned_rows):
            grp = str(r.get("elective_required_group") or "").strip()
            if grp:
                earned_by_grp[grp] = round(earned_by_grp[grp] + _to_float(r.get("credits")), 1)
        for grp, req_cr in sorted(el_groups_req.items()):
            req_f = _to_float(req_cr)
            earned_f = round(earned_by_grp.get(str(grp), 0.0), 1)
            el_groups_status[str(grp)] = {
                "required": req_f,
                "earned": earned_f,
                "remaining": max(0.0, round(req_f - earned_f, 1)),
            }

    annual_cap = grad_req.get("annual_credit_cap")
    annual_cap_status = None
    if annual_cap is not None:
        cap_i = int(annual_cap)
        annual_cap_status = {
            "planned_total_credits": plan_totals["total"],
            "annual_credit_cap": cap_i,
            "exceeded": plan_totals["total"] > cap_i,
        }

    online_cap = grad_req.get("online_credit_cap")
    online_cap_status = None
    if online_cap is not None:
        ocap_i = int(online_cap)
        online_earned = round(
            sum(
                _to_float(r.get("credits"))
                for r in (*completed_rows, *planned_rows)
                if r.get("delivery_mode") in ("online_hybrid", "online_ondemand")
            ),
            1,
        )
        online_cap_status = {
            "online_credits": online_earned,
            "online_credit_cap": ocap_i,
            "exceeded": online_earned > ocap_i,
        }

    registration_risks: list[str] = []
    for r in planned_rows:
        tt = str(r.get("teaching_type") or "")
        rm = str(r.get("registration_method") or "")
        if "◎抽" in tt:
            registration_risks.append(f"{r.get('subject_name')} ({r.get('syllabus_id')}): 抽選科目(◎抽)")
        if rm in ("A", "B", "C"):
            registration_risks.append(f"{r.get('subject_name')} ({r.get('syllabus_id')}): 履修方法{rm}（事前クラス分け/選抜対象）")

    return {
        "department_code": dept_code,
        "completed_credits": comp_totals,
        "planned_credits": plan_totals,
        "projected_credits": {**projected, "excess_general_designated_overflow": excess_gen_des},
        "remaining_credits": remaining,
        "elective_required_groups_status": el_groups_status,
        "annual_credit_cap_status": annual_cap_status,
        "online_credit_cap_status": online_cap_status,
        "registration_risks": registration_risks,
        "thesis_eligibility_completed_only": thesis_completed_only,
        "thesis_eligibility_with_planned": thesis_with_planned,
        "unfulfilled_required_courses_after_plan": unfulfilled_required_with_plan[:25],
        "elective_required_remaining_sample": elective_req_remaining[:20],
        "timetable_summary": {
            "occupied_slots": {sem: {k: v for k, v in sorted(d.items())} for sem, d in occupied.items()},
            "free_slots": free_slots,
            "schedule_conflicts": conflicts,
        },
        "duplicate_course_warnings": duplicate_warnings,
    }


async def _fetch_grad_req_and_master(
    department_code: str,
    *,
    university_code: str | None = None,
    academic_year: int = 2026,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    pool = deps.db_pool()
    if pool is not None:
        async with pool.acquire() as conn:
            tables = await postgres_requirements_repo.requirements_tables_exist(conn)
            if tables.graduation:
                resolved_univ = university_code
                resolved_fac: str | None = None
                resolved_year = academic_year
                if await postgres_departments_repo.departments_table_exists(conn):
                    for drow in await postgres_departments_repo.fetch_departments(conn):
                        if drow["pg_department_code"] == department_code and (
                            resolved_univ is None or drow["university_code"] == resolved_univ
                        ):
                            resolved_univ = drow["university_code"]
                            resolved_fac = drow["pg_faculty_code"]
                            resolved_year = int(drow["pg_academic_year"])
                            break
                if resolved_fac is None:
                    resolved_fac = "GMS" if department_code == "GM" else "320"
                if resolved_univ is None:
                    resolved_univ = "komazawa" if department_code == "GM" else "kansai"
                row = await postgres_requirements_repo.fetch_graduation_requirements(
                    conn,
                    resolved_year,
                    resolved_fac,
                    department_code,
                    university_code=resolved_univ,
                )
                if row is not None:
                    grad = dict(row)
                    if isinstance(grad.get("thesis_requirements"), str):
                        grad["thesis_requirements"] = json.loads(grad["thesis_requirements"])
                    cr_rows: list[dict[str, Any]] = []
                    if tables.course:
                        rows = await conn.fetch(
                            """
                            SELECT cr.syllabus_id, cr.subject_name_bulletin, cr.requirement_type,
                                   cr.credits, cr.assigned_year, cr.bulletin_code, cr.field_category,
                                   cr.elective_required_group,
                                   c.subject_name, c.course_code, c.year_range, c.semester, c.term_schedule,
                                   c.delivery_mode, c.registration_method, c.paired_slots
                            FROM course_requirements cr
                            JOIN courses c
                              ON c.university_code = cr.university_code
                             AND c.academic_year = cr.academic_year
                             AND c.syllabus_id = cr.syllabus_id
                            WHERE cr.university_code = $1
                              AND cr.academic_year = $2
                              AND cr.department_code = $3
                            ORDER BY cr.assigned_year NULLS LAST, cr.syllabus_id
                            """,
                            resolved_univ,
                            resolved_year,
                            department_code,
                        )
                        grouped: dict[tuple[str, str], dict[str, Any]] = {}
                        for rr in rows:
                            key = (str(rr["subject_name_bulletin"]), str(rr["requirement_type"]))
                            if key not in grouped:
                                grouped[key] = {
                                    "subject_name_bulletin": rr["subject_name_bulletin"],
                                    "requirement_type": rr["requirement_type"],
                                    "credits": float(rr["credits"]),
                                    "assigned_year": rr["assigned_year"],
                                    "bulletin_code": rr["bulletin_code"],
                                    "field_category": rr["field_category"],
                                    "elective_required_group": rr["elective_required_group"],
                                    "matched_syllabus_ids": [],
                                }
                            grouped[key]["matched_syllabus_ids"].append(str(rr["syllabus_id"]))
                        cr_rows = list(grouped.values())
                    return grad, cr_rows

    # Fallback: Neo4j :GraduationRequirement / :CLASSIFIED_AS
    driver = deps.neo4j_driver()
    if driver is None:
        return None, []
    async with driver.session() as session:
        gres = await session.run(
            "MATCH (gr:GraduationRequirement {department_code: $dept}) RETURN gr LIMIT 1",
            dept=department_code,
        )
        grec = await gres.single()
        if grec is None:
            return None, []
        props = dict(grec["gr"])
        thesis_raw = props.get("thesis_requirements_json")
        grad = {
            **props,
            "thesis_requirements": json.loads(thesis_raw) if thesis_raw else {},
        }
        cres = await session.run(
            """
            MATCH (c:Course)-[r:CLASSIFIED_AS {department_code: $dept}]->(rc:RequirementCategory)
            RETURN coalesce(r.subject_name_bulletin, c.name) AS subject_name_bulletin,
                   r.requirement_type AS requirement_type,
                   coalesce(r.credits, c.credits) AS credits,
                   r.assigned_year AS assigned_year,
                   r.bulletin_code AS bulletin_code,
                   r.field_category AS field_category,
                   collect(DISTINCT c.syllabus_id) AS matched_syllabus_ids
            """,
            dept=department_code,
        )
        cr_rows = [dict(r) for r in await cres.data()]
        return grad, cr_rows


async def get_graduation_requirements(department_code: str = "031") -> dict[str, Any]:
    """[EXPERIMENTAL - Exp C] 学科の卒業要件・単位基準・特別研究着手条件・規則注記を取得する。

    Args:
        department_code: 学科コード（既定 "031": エネルギー環境・化学工学科）。
    """
    grad, master = await _fetch_grad_req_and_master(department_code)
    if grad is None:
        return {"error": f"department_code={department_code} の卒業要件データが見つかりません。"}
    by_type_counts: dict[str, int] = defaultdict(int)
    for m in master:
        by_type_counts[str(m.get("requirement_type") or "unknown")] += 1
    def _num(key: str, default: float) -> float:
        val = grad.get(key)
        return float(val) if val is not None else default

    el_groups = grad.get("elective_required_groups_json") or {}
    if isinstance(el_groups, str):
        el_groups = json.loads(el_groups)

    return {
        "requirement_id": grad.get("requirement_id"),
        "academic_year": grad.get("academic_year"),
        "faculty_name": grad.get("faculty_name"),
        "department_name": grad.get("department_name"),
        "credit_requirements": {
            "total_credits": _num("total_credits", 128.0),
            "general_education_credits": _num("general_education_credits", 20.0),
            "general_designated_credits": _num("general_designated_credits", 12.0),
            "foreign_language_credits": _num("foreign_language_credits", 12.0),
            "foreign_lang_first_credits": _num("foreign_lang_first_credits", 8.0),
            "foreign_lang_second_credits": _num("foreign_lang_second_credits", 4.0),
            "major_credits": _num("major_credits", 96.0),
            "major_required_credits": _num("major_required_credits", 53.0),
            "major_elective_required_credits": _num("major_elective_required_credits", 30.0),
            "wide_elective_credits": _num("wide_elective_credits", 0.0),
        },
        "annual_credit_cap": int(grad["annual_credit_cap"]) if grad.get("annual_credit_cap") is not None else None,
        "online_credit_cap": int(grad["online_credit_cap"]) if grad.get("online_credit_cap") is not None else None,
        "elective_required_groups": el_groups,
        "thesis_requirements": grad.get("thesis_requirements") or {},
        "rules_notes": list(grad.get("rules_notes") or []),
        "classified_master_subject_counts": dict(by_type_counts),
    }


async def lookup_course_classifications(
    syllabus_ids_or_names: list[str], department_code: str = "031"
) -> dict[str, Any]:
    """[EXPERIMENTAL - Exp C] 科目ごとの必修/選択必修/選択区分・単位・配当・前提関係を一括確認する。"""
    queries = [str(x).strip() for x in syllabus_ids_or_names if str(x).strip()][:25]
    if not queries:
        return {"courses": [], "not_found": []}

    pool = deps.db_pool()
    driver = deps.neo4j_driver()
    results: list[dict[str, Any]] = []
    matched_tokens: set[str] = set()

    if pool is not None:
        async with pool.acquire() as conn:
            tables = await postgres_requirements_repo.requirements_tables_exist(conn)
            for token in queries:
                if token.isdigit() and len(token) == 6:
                    sql = (
                        "SELECT c.syllabus_id, c.course_code, c.subject_name, c.credits, c.year_range, "
                        "c.semester, c.term_schedule, c.department_codes, "
                        + (
                            "cr.requirement_type, cr.assigned_year, cr.bulletin_code, cr.field_category, cr.elective_required_group "
                            "FROM courses c LEFT JOIN course_requirements cr "
                            "ON cr.syllabus_id = c.syllabus_id AND cr.department_code = $2 "
                            if tables.course
                            else "NULL::text AS requirement_type, NULL::int AS assigned_year, NULL::text AS bulletin_code, NULL::text AS field_category, NULL::text AS elective_required_group FROM courses c "
                        )
                        + "WHERE c.syllabus_id = $1 OR c.course_code = $1 LIMIT 10"
                    )
                    rows = await (conn.fetch(sql, token, department_code) if tables.course else conn.fetch(sql, token))
                else:
                    sql = (
                        "SELECT c.syllabus_id, c.course_code, c.subject_name, c.credits, c.year_range, "
                        "c.semester, c.term_schedule, c.department_codes, "
                        + (
                            "cr.requirement_type, cr.assigned_year, cr.bulletin_code, cr.field_category, cr.elective_required_group "
                            "FROM courses c LEFT JOIN course_requirements cr "
                            "ON cr.syllabus_id = c.syllabus_id AND cr.department_code = $2 "
                            if tables.course
                            else "NULL::text AS requirement_type, NULL::int AS assigned_year, NULL::text AS bulletin_code, NULL::text AS field_category, NULL::text AS elective_required_group FROM courses c "
                        )
                        + "WHERE c.subject_name ILIKE $1 ORDER BY c.syllabus_id LIMIT 10"
                    )
                    rows = await (conn.fetch(sql, f"%{token}%", department_code) if tables.course else conn.fetch(sql, f"%{token}%"))
                if rows:
                    matched_tokens.add(token)
                    for r in rows:
                        d = dict(r)
                        d["credits"] = float(d["credits"]) if d.get("credits") is not None else None
                        d["credit_bucket"] = _classify_credit_bucket(d)
                        results.append(d)

    # Deduplicate by syllabus_id & attach Neo4j prerequisite info
    by_sid: dict[str, dict[str, Any]] = {}
    for r in results:
        by_sid.setdefault(str(r["syllabus_id"]), r)

    if driver is not None and by_sid:
        async with driver.session() as session:
            nres = await session.run(
                """
                UNWIND $sids AS sid
                MATCH (c:Course {syllabus_id: sid})
                OPTIONAL MATCH (c)-[:INSTANCE_OF]->(:Subject)-[rp:REQUIRES_PREREQUISITE|RECOMMENDS_PREREQUISITE|COREQUISITE_OR_SERIES|INCOMPATIBLE_WITH]->(psub:Subject)
                OPTIONAL MATCH (c)-[rp_dir:REQUIRES_PREREQUISITE]->(pc:Course)
                OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup)
                OPTIONAL MATCH (pg:CourseGroup)-[:PREREQUISITE_FOR]->(g)
                OPTIONAL MATCH (c)-[:PART_OF_SEMINAR]->(sem:Seminar)
                RETURN c.syllabus_id AS syllabus_id,
                       collect(DISTINCT CASE WHEN type(rp) = 'REQUIRES_PREREQUISITE' THEN psub.name WHEN rp_dir IS NOT NULL THEN pc.name ELSE null END) AS direct_prereq_names,
                       collect(DISTINCT coalesce(rp.evidence, rp_dir.rule)) AS direct_prereq_rules,
                       collect(DISTINCT g.label) AS group_labels,
                       collect(DISTINCT pg.label) AS prereq_group_labels,
                       collect(DISTINCT sem.name) AS seminar_names
                """,
                sids=list(by_sid),
            )
            for nr in await nres.data():
                sid = str(nr["syllabus_id"])
                if sid in by_sid:
                    by_sid[sid]["direct_prereq_names"] = [x for x in nr["direct_prereq_names"] if x]
                    by_sid[sid]["direct_prereq_rules"] = [x for x in nr["direct_prereq_rules"] if x]
                    by_sid[sid]["group_labels"] = [x for x in nr["group_labels"] if x]
                    by_sid[sid]["prereq_group_labels"] = [x for x in nr["prereq_group_labels"] if x]
                    by_sid[sid]["seminar_names"] = [x for x in nr["seminar_names"] if x]

    return {
        "department_code": department_code,
        "courses": list(by_sid.values()),
        "not_found": [t for t in queries if t not in matched_tokens],
    }


async def summarize_plan_status(
    completed_syllabus_ids: list[str],
    planned_syllabus_ids: list[str] | None = None,
    department_code: str = "031",
) -> dict[str, Any]:
    """[EXPERIMENTAL - Exp C] 履修済み・計画中 syllabus_id 配列から単位・残単位・卒研着手・空きコマを決定論的に返す。"""
    comp_ids = normalize_codes(completed_syllabus_ids)
    plan_ids = normalize_codes(planned_syllabus_ids or [])
    grad, master = await _fetch_grad_req_and_master(department_code)
    if grad is None:
        return {"error": f"department_code={department_code} の卒業要件データが見つかりません。"}

    pool = deps.db_pool()
    if pool is None:
        return {"error": "PostgreSQL 接続プールが未設定のためプラン集計を実行できません。"}

    all_ids = normalize_codes([*comp_ids, *plan_ids])
    async with pool.acquire() as conn:
        tables = await postgres_requirements_repo.requirements_tables_exist(conn)
        grad_univ = grad.get("university_code")
        grad_year = int(grad.get("academic_year") or 2026)
        rows = await postgres_courses_repo.fetch_courses_by_ids(
            conn,
            all_ids,
            kinds_department_code=department_code if tables.course else None,
            university_code=grad_univ,
            academic_year=grad_year,
        )
        extra_meta: dict[str, dict[str, Any]] = {}
        if tables.course and all_ids:
            mrows = await conn.fetch(
                "SELECT c.syllabus_id, c.delivery_mode, c.registration_method, c.paired_slots, c.teaching_type, "
                "cr.bulletin_code, cr.field_category, cr.assigned_year, cr.elective_required_group "
                "FROM courses c LEFT JOIN course_requirements cr "
                "ON cr.university_code = c.university_code "
                "AND cr.academic_year = c.academic_year "
                "AND cr.syllabus_id = c.syllabus_id "
                "AND cr.department_code = $1 "
                "WHERE c.university_code = $2 AND c.academic_year = $3 AND c.syllabus_id = ANY($4::text[])",
                department_code,
                grad_univ,
                grad_year,
                all_ids,
            )
            extra_meta = {str(mr["syllabus_id"]): dict(mr) for mr in mrows}

    row_by_sid: dict[str, dict[str, Any]] = {}
    for r in rows:
        sid = str(r["syllabus_id"])
        merged = dict(r)
        merged["requirement_type"] = r.get("kind")
        if sid in extra_meta:
            merged.update(extra_meta[sid])
        row_by_sid[sid] = merged

    completed_rows = [row_by_sid[s] for s in comp_ids if s in row_by_sid]
    planned_rows = [row_by_sid[s] for s in plan_ids if s in row_by_sid and s not in set(comp_ids)]
    not_found = [s for s in all_ids if s not in row_by_sid]

    summary = compute_plan_status(
        completed_rows=completed_rows,
        planned_rows=planned_rows,
        grad_req=grad,
        master_classifications=master,
    )
    summary["not_found_syllabus_ids"] = not_found
    return summary
