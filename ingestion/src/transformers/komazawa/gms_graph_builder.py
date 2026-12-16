"""Komazawa GMS Curriculum Graph & Graduation Requirements Builder.

Transforms `2026_21.pdf` (GMS 履修系統図), `areacode.pdf`, and `courses_detail.json`
into the canonical schemas consumed by existing Postgres / Neo4j loaders:
  - `curriculum_group_graph.json` (CourseGroup, DiplomaPolicy, PREREQUISITE_FOR, CONTRIBUTES_TO)
  - `bulletin_gms_requirements.json` (graduation_requirement, courses classifications)
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from src.schema.canonical_graph import CanonicalCurriculumGraph, build_course_key, build_seminar_key, build_subject_key
from src.transformers.komazawa.areacode_parser import parse_areacode_pdf
from src.transformers.komazawa.curriculum_block_parser import normalize_string
from src.transformers.komazawa.curriculum_matrix_parser import parse_matrix_pdf
from src.transformers.komazawa.gms_edge_builder import GMS_STRICT_HANDBOOK_EDGES
from src.transformers.komazawa.title_normalizer import normalize_komazawa_title

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_RAW_DIR = BASE_DIR / "data" / "raw" / "university" / "komazawa" / "2026"
DEFAULT_PARSED_DIR = BASE_DIR / "data" / "parsed" / "university" / "komazawa" / "2026"
DEFAULT_MANUAL_DIR = BASE_DIR / "data" / "manual" / "komazawa" / "2026"

# Backward-compatible export for Layer 1 strict handbook rules (no title-number auto-chaining)
GMS_DIRECT_PREREQ_RULES: list[tuple[str, str, str]] = [
    (e["source_title"], e["target_title"], e["evidence"]) for e in GMS_STRICT_HANDBOOK_EDGES
]

_GROUP_DEFINITIONS: dict[str, tuple[str, int]] = {
    "G_Basic1_Req_1Y": ("【専門教育（基礎1）】1年次必修（英語・リテラシー・情報基礎・経営）", 1),
    "G_Basic1_Req_2Y": ("【専門教育（基礎1）】2年次必修（発展英語コミュニケーション）", 2),
    "G_Basic2_LawPol": ("【専門教育（基礎2）】法律・政治・国際関係（選択必修①・4単位）", 1),
    "G_Basic2_EconBiz": ("【専門教育（基礎2）】経済・経営（選択必修②・4単位）", 1),
    "G_Basic2_Info": ("【専門教育（基礎2）】情報（選択必修③・2単位）", 1),
    "G_Basic2_Culture": ("【専門教育（基礎2）】文化（選択必修④・2単位）", 2),
    "G_Applied_LawPol": ("【専門教育（応用）】法律・政治分野", 2),
    "G_Applied_Intl": ("【専門教育（応用）】国際関係分野", 2),
    "G_Applied_Econ": ("【専門教育（応用）】経済・キャリア分野", 2),
    "G_Applied_Biz": ("【専門教育（応用）】経営・マーケティング分野", 2),
    "G_Applied_Info": ("【専門教育（応用）】情報・コンピュータ・データサイエンス分野", 2),
    "G_Applied_CultureMedia": ("【専門教育（応用）】文化・メディア・コミュニケーション分野", 2),
    "G_Applied_English": ("【専門教育（応用）】英語・ジャーナリズム分野", 2),
    "G_Seminar_1Y": ("【専門演習】1年次 基礎セミナー", 1),
    "G_Seminar_2Y": ("【専門演習】2年次 入門演習", 2),
    "G_Seminar_3Y": ("【専門演習】3年次 応用演習", 3),
    "G_Thesis_4Y": ("【卒業研究】4年次 卒業研究", 4),
}

_GROUP_EDGES: list[tuple[str, str, str]] = [
    ("G_Basic1_Req_1Y", "G_Basic1_Req_2Y", "prerequisite"),
    ("G_Basic1_Req_1Y", "G_Basic2_LawPol", "prerequisite"),
    ("G_Basic1_Req_1Y", "G_Basic2_EconBiz", "prerequisite"),
    ("G_Basic1_Req_1Y", "G_Basic2_Info", "prerequisite"),
    ("G_Basic1_Req_1Y", "G_Basic2_Culture", "prerequisite"),
    ("G_Basic2_LawPol", "G_Applied_LawPol", "prerequisite"),
    ("G_Basic2_LawPol", "G_Applied_Intl", "prerequisite"),
    ("G_Basic2_EconBiz", "G_Applied_Econ", "prerequisite"),
    ("G_Basic2_EconBiz", "G_Applied_Biz", "prerequisite"),
    ("G_Basic2_Info", "G_Applied_Info", "prerequisite"),
    ("G_Basic2_Culture", "G_Applied_CultureMedia", "prerequisite"),
    ("G_Basic1_Req_2Y", "G_Applied_English", "prerequisite"),
    ("G_Seminar_1Y", "G_Seminar_2Y", "prerequisite"),
    ("G_Seminar_2Y", "G_Seminar_3Y", "prerequisite"),
    ("G_Seminar_3Y", "G_Thesis_4Y", "prerequisite"),
]


def _clean_pdf_course_name(raw_name: str) -> str:
    # 折り返し行に DP / curriculum_code が混入した文字列 (例: Global Management of 2・3 3711049040 Technology) を補正
    cleaned = re.sub(r"\s+\d(?:・\d)+\s+\d{8,11}\s+", " ", raw_name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


_SEMINAR_STAGES: tuple[str, ...] = ("基礎セミナー", "入門演習", "応用演習", "卒業研究")


def _extract_seminar_stage(subject_name: str) -> str | None:
    name = (subject_name or "").strip()
    for stage in _SEMINAR_STAGES:
        if name.startswith(stage):
            return stage
    return None


def _build_seminars_payload(
    courses: list[dict[str, Any]],
    university_code: str,
    academic_year: int,
) -> list[dict[str, Any]]:
    by_instructor: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for c in courses:
        stage = _extract_seminar_stage(str(c.get("subject_name") or ""))
        if stage is None:
            continue
        for inst in c.get("instructors") or []:
            inst_name = (
                str(inst.get("name") or "").strip()
                if isinstance(inst, dict)
                else str(inst or "").strip()
            )
            if inst_name:
                by_instructor[inst_name].append((stage, c))
                break

    seminars: list[dict[str, Any]] = []
    stage_order = {s: idx for idx, s in enumerate(_SEMINAR_STAGES)}
    for inst_name in sorted(by_instructor):
        entries = sorted(
            by_instructor[inst_name],
            key=lambda item: (stage_order.get(item[0], 99), str(item[1].get("syllabus_id") or "")),
        )
        present_stages = [s for s in _SEMINAR_STAGES if any(st == s for st, _ in entries)]
        seminars.append(
            {
                "seminar_key": build_seminar_key(university_code, academic_year, inst_name),
                "name": f"{inst_name}ゼミ",
                "instructor_name": inst_name,
                "university_code": university_code,
                "academic_year": academic_year,
                "stages": present_stages,
                "courses": [
                    {
                        "syllabus_id": str(c["syllabus_id"]),
                        "course_key": c.get("course_key") or build_course_key(university_code, academic_year, str(c["syllabus_id"])),
                        "stage": st,
                    }
                    for st, c in entries
                ],
            }
        )
    return seminars


def _assign_group_id(name: str, field_code: str | None, req_type: str, year: int) -> str:
    if "基礎セミナー" in name:
        return "G_Seminar_1Y"
    if "入門演習" in name:
        return "G_Seminar_2Y"
    if "応用演習" in name:
        return "G_Seminar_3Y"
    if "卒業研究" in name:
        return "G_Thesis_4Y"

    if req_type == "必修":
        return "G_Basic1_Req_2Y" if year >= 2 else "G_Basic1_Req_1Y"

    fc = field_code or ""
    if req_type == "選択必修":
        if fc.startswith(("34", "35")):
            return "G_Basic2_LawPol"
        if fc.startswith(("36", "37")):
            return "G_Basic2_EconBiz"
        if fc.startswith("11"):
            return "G_Basic2_Info"
        return "G_Basic2_Culture"

    # 選択（専門応用）
    if fc.startswith(("34", "351", "113")):
        return "G_Applied_LawPol"
    if fc.startswith(("352", "181", "3113")):
        return "G_Applied_Intl"
    if fc.startswith(("36", "301")):
        return "G_Applied_Econ"
    if fc.startswith(("37", "11410")):
        return "G_Applied_Biz"
    if fc.startswith(("111", "112", "113", "114", "243")):
        return "G_Applied_Info"
    if fc.startswith(("231", "233")):
        return "G_Applied_English"
    return "G_Applied_CultureMedia"


def _collect_course_edges(
    parsed_dir: Path,
    manual_dir: Path,
    norm_to_syllabus_names: dict[str, list[str]],
) -> list[dict[str, Any]]:
    """Merge Layer 1 strict handbook edges, optional LLM judgments, and optional manual edges.

    Strictly separates primary source `evidence` (verbatim syllabus/handbook text)
    from secondary LLM interpretation `reason`.
    """
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}

    # Load primary verbatim evidence by candidate_id if gms_edge_candidates.json exists
    cand_evidence_map: dict[str, str] = {}
    cand_path = parsed_dir / "gms_edge_candidates.json"
    if cand_path.exists():
        cand_data = json.loads(cand_path.read_text(encoding="utf-8"))
        for c in cand_data.get("layer2_citation_candidates", []):
            cid = c.get("candidate_id")
            snippets = c.get("snippets") or []
            if cid and snippets:
                cand_evidence_map[cid] = snippets[0].get("matched_sentence", "")
        for c in cand_data.get("layer3_semester_overlap_candidates", []):
            cid = c.get("candidate_id")
            if cid:
                cand_evidence_map[cid] = (
                    f"同一教員({c.get('instructor')}) 前期/後期シラバス3-gram={c.get('text_trigram_jaccard')}"
                )

    def _add_edge(
        src_title: str,
        tgt_title: str,
        edge_type: str,
        *,
        is_mandatory: bool,
        same_instructor: bool,
        evidence: str,
        reason: str,
        source_origin: str,
    ) -> None:
        if edge_type == "NONE" or not src_title or not tgt_title:
            return
        src_norm = normalize_komazawa_title(src_title)
        tgt_norm = normalize_komazawa_title(tgt_title)
        src_names = norm_to_syllabus_names.get(src_norm) or [src_title]
        tgt_names = norm_to_syllabus_names.get(tgt_norm) or [tgt_title]
        key = (src_norm, tgt_norm, edge_type)
        merged[key] = {
            "source_name": src_names[0],
            "target_name": tgt_names[0],
            "source_norm": src_norm,
            "target_norm": tgt_norm,
            "edge_type": edge_type,
            "is_mandatory": is_mandatory,
            "same_instructor": same_instructor,
            "evidence": evidence,
            "reason": reason,
            "source_origin": source_origin,
        }

    # 1. Layer 1: Strict handbook edges
    for e in GMS_STRICT_HANDBOOK_EDGES:
        _add_edge(
            e["source_title"],
            e["target_title"],
            e["edge_type"],
            is_mandatory=bool(e.get("is_mandatory", True)),
            same_instructor=bool(e.get("same_instructor", False)),
            evidence=e.get("evidence", ""),
            reason="",
            source_origin="handbook_strict",
        )

    # 2. Layer 2/3: Optional LLM/GUI judgments (keep primary evidence separate from LLM reason)
    judgments_path = parsed_dir / "gms_edge_llm_judgments.json"
    if not judgments_path.exists():
        judgments_path = parsed_dir / "gms_edge_llm_judgements.json"
    if judgments_path.exists():
        j_data = json.loads(judgments_path.read_text(encoding="utf-8"))
        for j in j_data.get("judgments", []):
            etype = j.get("edge_type", "NONE")
            if etype == "NONE":
                continue
            cid = j.get("candidate_id", "")
            primary_ev = j.get("evidence") or cand_evidence_map.get(cid, "")
            llm_reason = j.get("reason", "")
            _add_edge(
                j["source_title"],
                j["target_title"],
                etype,
                is_mandatory=(etype == "REQUIRES_PREREQUISITE"),
                same_instructor=bool(j.get("same_instructor", False)),
                evidence=primary_ev,
                reason=llm_reason,
                source_origin=j.get("layer", "llm_judgment"),
            )

    # 3. Manual edges (highest priority)
    manual_path = manual_dir / "gms_manual_edges.json"
    if manual_path.exists():
        m_data = json.loads(manual_path.read_text(encoding="utf-8"))
        raw_manual = m_data if isinstance(m_data, list) else m_data.get("edges", [])
        for m in raw_manual:
            etype = m.get("edge_type", "RECOMMENDS_PREREQUISITE")
            _add_edge(
                m["source_title"],
                m["target_title"],
                etype,
                is_mandatory=bool(m.get("is_mandatory", etype == "REQUIRES_PREREQUISITE")),
                same_instructor=bool(m.get("same_instructor", False)),
                evidence=m.get("evidence", "manual curation"),
                reason=m.get("reason", ""),
                source_origin="manual",
            )

    return list(merged.values())


def build_gms_graph_and_requirements(
    *,
    raw_dir: Path = DEFAULT_RAW_DIR,
    parsed_dir: Path = DEFAULT_PARSED_DIR,
    manual_dir: Path = DEFAULT_MANUAL_DIR,
) -> dict[str, Any]:
    detail_path = parsed_dir / "courses_detail.json"
    if not detail_path.exists():
        raise FileNotFoundError(f"courses_detail.json not found: {detail_path}")

    courses_detail: list[dict[str, Any]] = json.loads(detail_path.read_text("utf-8"))
    sids_by_norm_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    norm_to_syllabus_names: dict[str, list[str]] = defaultdict(list)
    for c in courses_detail:
        sids_by_norm_name[normalize_string(c["subject_name"])].append(c)
        kn = normalize_komazawa_title(c["subject_name"])
        if c["subject_name"] not in norm_to_syllabus_names[kn]:
            norm_to_syllabus_names[kn].append(c["subject_name"])

    # areacode 解析（任意参考）
    area_path = raw_dir / "curriculum" / "areacode.pdf"
    if area_path.exists():
        areacodes = [a.model_dump() for a in parse_areacode_pdf(area_path)]
        curr_dir = parsed_dir / "curriculum"
        curr_dir.mkdir(parents=True, exist_ok=True)
        (curr_dir / "areacodes.json").write_text(json.dumps(areacodes, ensure_ascii=False, indent=2) + "\n", "utf-8")

    group_members: dict[str, list[dict[str, Any]]] = defaultdict(list)
    subjects_payload: list[dict[str, Any]] = []
    req_courses_out: list[dict[str, Any]] = []
    matched_titles = 0
    unmatched_titles: list[str] = []
    academic_year = 2026
    university_code = "komazawa"

    master_path = parsed_dir / "gms_specialized_courses_master.json"
    req_jp_map = {"required": "必修", "elective_required": "選択必修", "elective": "選択"}
    year_labels = {1: "１年次", 2: "２年次", 3: "３年次", 4: "４年次"}

    detail_by_sid = {str(c.get("syllabus_id", "")).strip(): c for c in courses_detail}
    specialized_detail_out: list[dict[str, Any]] = []
    seen_specialized_sids: set[str] = set()

    if master_path.exists():
        master_data = json.loads(master_path.read_text("utf-8"))
        raw_items_count = len(master_data.get("nodes", []))
        for node in master_data.get("nodes", []):
            title = node["canonical_title"]
            req_type = node.get("req_type", "elective")
            req_jp = req_jp_map.get(req_type, "選択")
            cur_code = node.get("curriculum_code")
            field_code = str(cur_code)[:3] if cur_code else None
            elig_years = node.get("eligible_years") or []
            primary_year = node.get("curriculum_recommended_year") or (elig_years[0] if elig_years else 1)

            gid = _assign_group_id(title, field_code, req_jp, int(primary_year))

            offerings = node.get("offerings_2026") or []
            sids = [str(o["rishu_code"]) for o in offerings]
            if sids:
                matched_titles += 1
            else:
                unmatched_titles.append(title)

            yr_label = (
                year_labels.get(elig_years[0], "１〜４年次")
                if len(elig_years) == 1
                else f"{min(elig_years)}〜{max(elig_years)}年次".translate(str.maketrans("1234", "１２３４"))
                if elig_years
                else "１〜４年次"
            )

            for off in offerings:
                sid = str(off["rishu_code"])
                group_members[gid].append(
                    {
                        "syllabus_id": sid,
                        "course_key": build_course_key(university_code, academic_year, sid),
                        "raw_name": title,
                        "normalized_name": title,
                        "course_code": cur_code or sid,
                    }
                )
                if sid not in seen_specialized_sids and sid in detail_by_sid:
                    seen_specialized_sids.add(sid)
                    enriched = dict(detail_by_sid[sid])
                    enriched["university_code"] = university_code
                    enriched["academic_year"] = academic_year
                    enriched["course_key"] = build_course_key(university_code, academic_year, sid)
                    enriched["year_range"] = yr_label
                    enriched["course_code"] = cur_code or enriched.get("course_code") or sid
                    enriched["delivery_mode"] = off.get("delivery_mode")
                    enriched["registration_method"] = node.get("registration_method")
                    enriched["paired_slots"] = off.get("paired_slots") or []
                    specialized_detail_out.append(enriched)

            norm_subj = normalize_komazawa_title(title)
            subj_name = (norm_to_syllabus_names.get(norm_subj) or [title])[0]
            subjects_payload.append(
                {
                    "subject_key": build_subject_key(university_code, academic_year, norm_subj),
                    "name": subj_name,
                    "normalized_name": norm_subj,
                    "university_code": university_code,
                    "academic_year": academic_year,
                    "credits": node.get("credits") or 2.0,
                    "req_type": req_type,
                    "syllabus_ids": sids,
                }
            )

            req_courses_out.append(
                {
                    "bulletin_code": cur_code or field_code or "GMS",
                    "subject_name_bulletin": title,
                    "requirement_type": req_type if req_type in ("required", "elective_required", "elective") else "elective",
                    "credits": node.get("credits") or 2.0,
                    "assigned_year": int(primary_year),
                    "period": node.get("term_type"),
                    "weekly_hours": 2 if node.get("is_twice_weekly") else None,
                    "field_category": _GROUP_DEFINITIONS[gid][0],
                    "elective_required_group": node.get("elective_required_group") if req_type == "elective_required" else None,
                    "matched_syllabus_ids": sids,
                    "matched_course_code": cur_code,
                }
            )
    else:
        pdf_path = raw_dir / "curriculum" / "2026_21.pdf"
        if not pdf_path.exists():
            raise FileNotFoundError(f"GMS curriculum PDF not found: {pdf_path}")
        raw_items = parse_matrix_pdf(
            pdf_path=pdf_path,
            faculty="グローバル・メディア・スタディーズ学部",
            department="グローバル・メディア学科",
            manifest_id="gms_global_media",
        )
        raw_items_count = len(raw_items)
        req_type_map = {"必修": "required", "選択必修": "elective_required", "選択": "elective"}
        for item in raw_items:
            clean_name = _clean_pdf_course_name(item.name)
            norm = normalize_string(clean_name)
            matched_rows = sids_by_norm_name.get(norm, [])
            if matched_rows:
                matched_titles += 1
            else:
                unmatched_titles.append(clean_name)
            sids = [str(r["syllabus_id"]) for r in matched_rows]
            gid = _assign_group_id(clean_name, item.field_code, item.requirement_type, item.year)
            for r in matched_rows:
                sid = str(r["syllabus_id"])
                group_members[gid].append(
                    {
                        "syllabus_id": sid,
                        "course_key": build_course_key(university_code, academic_year, sid),
                        "raw_name": item.raw_name,
                        "normalized_name": clean_name,
                        "course_code": item.curriculum_code or r.get("course_code"),
                    }
                )
            req_courses_out.append(
                {
                    "bulletin_code": item.curriculum_code or item.field_code or "GMS",
                    "subject_name_bulletin": clean_name,
                    "requirement_type": req_type_map.get(item.requirement_type, "elective"),
                    "credits": item.credits,
                    "assigned_year": item.year,
                    "period": None,
                    "weekly_hours": None,
                    "field_category": _GROUP_DEFINITIONS[gid][0],
                    "matched_syllabus_ids": sids,
                    "matched_course_code": item.curriculum_code,
                }
            )

    groups_payload: list[dict[str, Any]] = []
    for gid, (label, ay) in _GROUP_DEFINITIONS.items():
        groups_payload.append(
            {
                "group_id": gid,
                "label": label,
                "academic_year": ay,
                "semester": None,
                "member_courses": group_members.get(gid, []),
            }
        )

    edges_payload: list[dict[str, Any]] = [
        {"source_group_id": s, "target_group_id": t, "edge_type": et, "is_major_connection": True}
        for s, t, et in _GROUP_EDGES
    ]

    course_edges_payload = _collect_course_edges(parsed_dir, manual_dir, norm_to_syllabus_names)
    seminars_payload = _build_seminars_payload(specialized_detail_out, university_code, academic_year)

    graph_json = {
        "university_code": university_code,
        "university": "駒澤大学",
        "faculty": "グローバル・メディア・スタディーズ学部",
        "department": "グローバル・メディア学科",
        "academic_year": academic_year,
        "subjects": subjects_payload,
        "seminars": seminars_payload,
        "groups": groups_payload,
        "edges": edges_payload,
        "course_edges": course_edges_payload,
    }
    CanonicalCurriculumGraph.model_validate(graph_json)
    graph_path = parsed_dir / "curriculum_group_graph.json"
    graph_path.write_text(json.dumps(graph_json, ensure_ascii=False, indent=2) + "\n", "utf-8")

    req_json = {
        "graduation_requirement": {
            "requirement_id": "2026_gms",
            "academic_year": 2026,
            "faculty_code": "GMS",
            "faculty_name": "グローバル・メディア・スタディーズ学部",
            "department_code": "GM",
            "department_name": "グローバル・メディア学科",
            "total_credits": 132.0,
            "general_education_credits": 14.0,
            "general_designated_credits": 20.0,
            "foreign_language_credits": 0.0,
            "foreign_lang_first_credits": 0.0,
            "foreign_lang_second_credits": 0.0,
            "major_credits": 98.0,
            "major_required_credits": 22.0,
            "major_elective_required_credits": 12.0,
            "annual_credit_cap": 49,
            "online_credit_cap": 68,
            "wide_elective_credits": 20.0,
            "elective_required_groups": {"1": 4.0, "2": 4.0, "3": 2.0, "4": 2.0},
            "thesis_requirements": {
                "max_unearned_required_courses": 2,
                "max_unearned_required_credits": 4,
                "min_major_elective_required_credits": 12.0,
                "mandatory_courses_completed": ["基礎セミナーa", "基礎セミナーb", "入門演習a", "入門演習b", "応用演習a", "応用演習b"],
                "prerequisite_course": "応用演習",
                "raw_condition_text": (
                    "卒業必要総単位数132単位（全学共通：宗教4・教養選必8・体育2、広域選択20、専門教育98［必修22・選択必修12・選択64］）。"
                    "選択必修は①法律・政治・国際関係4単位、②経済・経営4単位、③情報2単位、④文化2単位をそれぞれ満たすこと。"
                    "4年次「応用演習a」「応用演習b」「卒業研究」の3科目セット登録が必須。"
                ),
            },
            "rules_notes": [
                "卒業必要単位数は合計132単位（全学共通必修4・選必8・選択2＋広域選択20＋専門98）。",
                "専門教育科目は合計98単位以上（必修22単位［英語16＋情報学基礎/グローバルマネジメント/メディアリテラシー6］＋選択必修12単位＋選択64単位）。",
                "年間履修制限単位数は原則49単位（前年度単年GPA3.0以上で+4、3.5以上で+8）。オンライン授業上限は卒業まで68単位。",
                "専門演習は1年次 基礎セミナーa/b → 2年次 入門演習a/b → 3年次 応用演習a/b → 4年次 卒業研究の段階的履修が必要。",
            ],
        },
        "courses": req_courses_out,
    }
    req_path = parsed_dir / "bulletin_gms_requirements.json"
    req_path.write_text(json.dumps(req_json, ensure_ascii=False, indent=2) + "\n", "utf-8")

    specialized_detail_path = parsed_dir / "gms_specialized_courses_detail.json"
    if specialized_detail_out:
        specialized_detail_path.write_text(
            json.dumps(specialized_detail_out, ensure_ascii=False, indent=2) + "\n", "utf-8"
        )

    return {
        "curriculum_items": raw_items_count,
        "matched_curriculum_titles": matched_titles,
        "unmatched_titles": unmatched_titles,
        "groups": len(groups_payload),
        "seminars": len(seminars_payload),
        "edges": len(edges_payload),
        "course_edges": len(course_edges_payload),
        "specialized_detail_courses": len(specialized_detail_out),
        "courses_detail_updated": 0,
        "graph_path": str(graph_path),
        "requirements_path": str(req_path),
        "specialized_detail_path": str(specialized_detail_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Komazawa GMS curriculum graph & requirements JSON.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--parsed-dir", type=Path, default=DEFAULT_PARSED_DIR)
    args = parser.parse_args()
    res = build_gms_graph_and_requirements(raw_dir=args.raw_dir, parsed_dir=args.parsed_dir)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
