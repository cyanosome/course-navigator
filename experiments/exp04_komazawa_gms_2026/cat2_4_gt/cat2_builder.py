"""Cat 2 (Attribute & Schedule Filtering, 25 queries) Deterministic Builder & SQL/Cypher Parity Verifier.

Grounded in Deep Research §5 and §6 Phase 1-1:
- Operates on the 248 non-seminar :Course offerings (:Course granularity).
- Samples diverse non-empty attribute combinations (2..15 matching offerings).
- Emits both Postgres SQL and Neo4j Cypher definitions for 100% parity verification.
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from experiments.exp04_komazawa_gms_2026.cat1_gt.subject_catalog import is_seminar_name

_SEMINAR_SQL_EXCLUSION = (
    "NOT (c.subject_name LIKE '基礎セミナー%' OR c.subject_name LIKE '入門演習%' "
    "OR c.subject_name LIKE '応用演習%' OR c.subject_name LIKE '卒業研究%')"
)
_SEMINAR_CYPHER_EXCLUSION = "NOT (c)-[:PART_OF_SEMINAR]->(:Seminar)"


def _normalize_sched_token(term_schedule: str | None) -> str:
    return (term_schedule or "").replace("・", "").strip()


def _year_allowed_ranges(target_year: int) -> list[str]:
    if target_year == 1:
        return ["１年次", "１〜２年次", "１〜４年次"]
    if target_year == 2:
        return ["２年次", "１〜２年次", "２〜３年次", "２〜４年次", "１〜４年次"]
    if target_year == 3:
        return ["３年次", "２〜３年次", "２〜４年次", "３〜４年次", "１〜４年次"]
    return ["４年次", "２〜４年次", "３〜４年次", "１〜４年次"]


def _build_sql_and_cypher(spec_filter: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    sem = spec_filter.get("semester_contains")  # "前期" | "後期" | None
    sched = spec_filter.get("sched_contains")   # e.g. "月・2" or "火・1"
    year_num = spec_filter.get("target_year_num")
    delivery = spec_filter.get("delivery_mode")
    req_type = spec_filter.get("req_type")

    sql_where = [_SEMINAR_SQL_EXCLUSION]
    sql_params: list[Any] = []
    cypher_where = [_SEMINAR_CYPHER_EXCLUSION]
    cypher_params: dict[str, Any] = {}

    if sem:
        sql_params.append(f"%{sem}%")
        sql_where.append(f"c.semester LIKE ${len(sql_params)}")
        cypher_params["sem"] = sem
        cypher_where.append("coalesce(c.semester, '') CONTAINS $sem")

    if sched:
        sql_params.append(f"%{sched}%")
        sql_where.append(f"c.term_schedule LIKE ${len(sql_params)}")
        cypher_params["sched"] = sched
        cypher_where.append("coalesce(c.term_schedule, '') CONTAINS $sched")

    if year_num is not None:
        yr_list = _year_allowed_ranges(int(year_num))
        sql_params.append(yr_list)
        sql_where.append(f"c.year_range = ANY(${len(sql_params)})")
        cypher_params["years"] = yr_list
        cypher_where.append("c.year_range IN $years")

    if delivery:
        sql_params.append(delivery)
        sql_where.append(f"c.delivery_mode = ${len(sql_params)}")
        cypher_params["delivery"] = delivery
        cypher_where.append("c.delivery_mode = $delivery")

    if req_type:
        sql_params.append(req_type)
        sql_join = "JOIN course_requirements cr ON cr.syllabus_id = c.syllabus_id "
        sql_where.append(f"cr.requirement_type = ${len(sql_params)}")
        cypher_match = "MATCH (c:Course)-[:INSTANCE_OF]->(sub:Subject) "
        cypher_params["req_type"] = req_type
        cypher_where.append("sub.req_type = $req_type")
    else:
        sql_join = ""
        cypher_match = "MATCH (c:Course) "

    sql_query = (
        f"SELECT DISTINCT c.syllabus_id FROM courses c {sql_join}"
        f"WHERE {' AND '.join(sql_where)} ORDER BY c.syllabus_id"
    )
    cypher_query = (
        f"{cypher_match}"
        f"WHERE {' AND '.join(cypher_where)} RETURN DISTINCT c.syllabus_id AS syllabus_id ORDER BY syllabus_id"
    )
    return {"query": sql_query, "params": sql_params}, {"query": cypher_query, "params": cypher_params}


def _eval_filter_offline(
    non_sem_courses: list[dict[str, Any]],
    req_by_sid: dict[str, str],
    spec_filter: dict[str, Any],
) -> list[str]:
    sem = spec_filter.get("semester_contains")
    sched = spec_filter.get("sched_contains")
    year_num = spec_filter.get("target_year_num")
    delivery = spec_filter.get("delivery_mode")
    req_type = spec_filter.get("req_type")
    yr_allowed = set(_year_allowed_ranges(int(year_num))) if year_num is not None else None

    out: list[str] = []
    for c in non_sem_courses:
        sid = str(c["syllabus_id"])
        if sem and sem not in str(c.get("semester") or ""):
            continue
        if sched and sched not in str(c.get("term_schedule") or ""):
            continue
        if yr_allowed is not None and str(c.get("year_range") or "") not in yr_allowed:
            continue
        if delivery and c.get("delivery_mode") != delivery:
            continue
        if req_type and req_by_sid.get(sid) != req_type:
            continue
        out.append(sid)
    return sorted(set(out))


def build_cat2_specs(
    courses: list[dict[str, Any]],
    reqs: dict[str, Any],
) -> list[dict[str, Any]]:
    """Build 25 deterministic non-empty Cat 2 attribute/schedule queries over 248 non-seminar :Course rows."""
    non_sem = [c for c in courses if not is_seminar_name(c.get("subject_name"))]
    req_by_sid: dict[str, str] = {}
    for m in reqs.get("courses", []):
        rt = str(m.get("requirement_type") or "")
        for s in m.get("matched_syllabus_ids", []):
            req_by_sid[str(s)] = rt

    candidates: list[tuple[dict[str, Any], str]] = []

    # 1) Online-hybrid queries (semester x delivery_mode)
    for sem_jp, sem_tok in (("前期（春学期）", "前期"), ("後期（秋学期）", "後期")):
        candidates.append(
            (
                {"semester_contains": sem_tok, "delivery_mode": "online_hybrid"},
                f"{sem_jp}に開講されているオンライン（ハイブリッド）形式のGMS一般専門科目（ゼミ除く）をすべて教えてください。",
            )
        )
    candidates.append(
        (
            {"delivery_mode": "online_hybrid", "target_year_num": 2},
            "2年次で履修可能なオンライン（ハイブリッド）形式のGMS一般専門科目（ゼミ除く）を教えてください。",
        )
    )

    # 2) Paired twice-weekly / multi-slot or specific req_type x semester
    for rt, rt_jp in (("elective_required", "選択必修"), ("required", "必修")):
        for sem_jp, sem_tok in (("前期", "前期"), ("後期", "後期")):
            candidates.append(
                (
                    {"semester_contains": sem_tok, "req_type": rt},
                    f"{sem_jp}に開講されているGMS{rt_jp}科目（一般開講・ゼミ除く）を一覧で教えてください。",
                )
            )

    # 3) Semester x exact term_schedule x optional year_range
    seen_combos: set[tuple[str, str, int | None]] = set()
    for c in sorted(non_sem, key=lambda x: str(x["syllabus_id"])):
        raw_sem = str(c.get("semester") or "")
        sem_tok = "前期" if "前期" in raw_sem else "後期" if "後期" in raw_sem else ""
        sched_raw = str(c.get("term_schedule") or "").replace("・", "").strip()
        if not sem_tok or len(sched_raw) < 2:
            continue
        sched_key = sched_raw[:2]  # e.g. "月2"
        if sched_key[0] not in "月火水木金土" or not sched_key[1].isdigit():
            continue
        for yr in (None, 1, 2, 3):
            combo = (sem_tok, sched_key, yr)
            if combo in seen_combos:
                continue
            seen_combos.add(combo)
            yr_txt = f"{yr}年次が履修可能で、" if yr is not None else ""
            candidates.append(
                (
                    {"semester_contains": sem_tok, "sched_contains": sched_key, "target_year_num": yr},
                    f"{yr_txt}{sem_tok}・{sched_key}限に開講されているGMS一般専門科目（ゼミ除く）を教えてください。",
                )
            )

    specs: list[dict[str, Any]] = []
    seen_answer_sets: set[tuple[str, ...]] = set()
    for flt, q_text in candidates:
        matched = _eval_filter_offline(non_sem, req_by_sid, flt)
        if not (2 <= len(matched) <= 15):
            continue
        sig = tuple(matched)
        if sig in seen_answer_sets:
            continue
        seen_answer_sets.add(sig)
        sql_spec, cypher_spec = _build_sql_and_cypher(flt)
        idx = len(specs) + 1
        specs.append(
            {
                "question_id": f"gms_cat2_{idx:02d}",
                "category": "cat2_attribute",
                "eval_granularity": "course",
                "question": q_text,
                "filter": flt,
                "sql_verification": sql_spec,
                "cypher_verification": cypher_spec,
                "relevance_grades": {sid: 2 for sid in matched},
                "expected_count": len(matched),
                "gt_rationale": f"非ゼミ248開講に対する決定論的属性フィルタ（件数={len(matched)}）。",
            }
        )
        if len(specs) == 25:
            break

    if len(specs) < 25:
        raise RuntimeError(f"Expected 25 Cat 2 queries with 2..15 results, got {len(specs)}")
    return specs
