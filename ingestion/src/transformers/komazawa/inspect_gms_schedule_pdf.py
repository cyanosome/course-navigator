"""Code-based Structural Inspector & Cross-Analyzer for Komazawa GMS Schedule PDF (`2026_schedule_GMS.pdf`).

Extracts:
  - Pages 5-7: Student-ID-assigned compulsory courses (`学生番号指定科目一覧（１年次生対象）`)
  - Pages 8-67: Full GMS timetable (`授業時間表`) with `備考` parsing (lottery/reservation flags,
    term, GMS eligible years, requirement type, student-ID-assigned flag, twice-weekly paired slots)
    and `科目分野名` (`専門教育` vs general/language/PE/religion).

Cross-analyzes against existing `courses_detail.json` (`detail/*.html`) and `gms_pdf_inspection.json`
(`2026_21.pdf`) to clearly separate:
  1. What existing data already fulfills
  2. What `2026_schedule_GMS.pdf` newly fulfills/complements
  3. What still remains missing for full GMS academic advising
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import pdfplumber
from pydantic import BaseModel, Field

from src.transformers.komazawa.curriculum_block_parser import normalize_string

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
REPO_ROOT = PROJECT_ROOT.parent
DEFAULT_PDF_PATH = PROJECT_ROOT / "data" / "raw" / "university" / "komazawa" / "2026" / "schedule" / "2026_schedule_GMS.pdf"
DEFAULT_DETAIL_JSON = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "courses_detail.json"
DEFAULT_CURRICULUM_JSON = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "curriculum" / "gms_pdf_inspection.json"
DEFAULT_JSON_OUT = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "schedule" / "gms_schedule_inspection.json"
DEFAULT_REPORT_OUT = REPO_ROOT / "docs" / "reports" / "gms_schedule_vs_existing_report.md"

_FW_TO_HW = str.maketrans("０１２３４５６７８９ＧＭＡＢＣＤＥＦＨＩＪＫＬＮＯＰＱＲＳＴＵＶＷＸＹＺ～・－（）", "0123456789GMABCDEFHIJKLNOPQRSTUVWXYZ~・-()")
_REQ_RAW_MAP = {
    "必": "required",
    "選必": "elective_required",
    "選": "elective",
}
_GM_SPEC_RE = re.compile(r"GM([1-4]+)([^\s・]+)?")
_LOTTERY_RE = re.compile(r"^(◎[予抽])")
_TERM_RE = re.compile(r"\((前期|後期|通年|集中|前期集中|後期集中)\)")
_PAIRED_SLOT_RE = re.compile(r"(?:^|・)([月火水木金土][1-7])(?=$|・|\s)")
_STUDENT_RANGE_RE = re.compile(r"(\d{3})\s*[~〜～\-－]\s*(\d{3})")
_STUDENT_GROUP_RE = re.compile(r"([A-Z]{2,3}\s*\d+)")


class ParsedRemarks(BaseModel):
    raw: str
    lottery_flag: str | None = None
    remark_term: str | None = None
    gm_eligible_years: list[int] = Field(default_factory=list)
    gm_req_raw: str | None = None
    gm_req_type: str | None = None
    is_student_assigned: bool = False
    paired_slots: list[str] = Field(default_factory=list)


class StudentAssignedRecord(BaseModel):
    page: int
    day: str
    period: str
    subject_name: str
    instructor: str
    rishu_code: str
    term: str
    student_id_raw: str
    student_group: str | None = None
    student_number_ranges: list[str] = Field(default_factory=list)
    room: str


class ScheduleCourseRecord(BaseModel):
    page: int
    slot: str
    day: str
    period: str
    subject_name: str
    rishu_code: str
    instructor: str
    remarks: str
    room: str
    subject_field: str
    parsed_remarks: ParsedRemarks


def _clean_cell(val: str | None) -> str:
    if not val:
        return ""
    return re.sub(r"\s+", " ", val.replace("\u3000", " ")).strip()


def _to_halfwidth(text: str) -> str:
    return text.translate(_FW_TO_HW)


def parse_schedule_remarks(remarks: str) -> ParsedRemarks:
    """Deterministically parse Komazawa timetable `備考` column."""
    cleaned = _clean_cell(remarks)
    hw = _to_halfwidth(cleaned)

    lottery_match = _LOTTERY_RE.match(hw)
    lottery_flag = lottery_match.group(1) if lottery_match else None

    term_match = _TERM_RE.search(hw)
    remark_term = term_match.group(1) if term_match else None

    gm_eligible_years: list[int] = []
    gm_req_raw: str | None = None
    gm_req_type: str | None = None
    gm_match = _GM_SPEC_RE.search(hw)
    if gm_match:
        gm_eligible_years = sorted({int(ch) for ch in gm_match.group(1)})
        tail = (gm_match.group(2) or "").strip()
        if tail:
            # Strip non-requirement trailing markers if glued
            for key in ("選必", "必", "選"):
                if tail.startswith(key):
                    gm_req_raw = key
                    gm_req_type = _REQ_RAW_MAP[key]
                    break
            if gm_req_raw is None:
                gm_req_raw = tail

    is_student_assigned = "学生番号指定科目" in hw

    paired_slots: list[str] = []
    for m in _PAIRED_SLOT_RE.finditer(hw):
        token = m.group(1)
        formatted = f"{token[0]}・{token[1]}"
        if formatted not in paired_slots:
            paired_slots.append(formatted)

    return ParsedRemarks(
        raw=cleaned,
        lottery_flag=lottery_flag,
        remark_term=remark_term,
        gm_eligible_years=gm_eligible_years,
        gm_req_raw=gm_req_raw,
        gm_req_type=gm_req_type,
        is_student_assigned=is_student_assigned,
        paired_slots=paired_slots,
    )


def parse_student_id_cell(raw_cell: str) -> tuple[str | None, list[str]]:
    """Extract student group (e.g., `GK 6`) and normalized number ranges (e.g., `001-023`)."""
    cleaned = _clean_cell(raw_cell)
    hw = _to_halfwidth(cleaned)
    # Remove spaces inside "G M S" -> "GMS"
    compact = re.sub(r"\bG\s+M\s+S\b", "GMS", hw)
    group_match = _STUDENT_GROUP_RE.search(compact.replace("GMS", "").strip())
    group = re.sub(r"\s+", " ", group_match.group(1)).strip() if group_match else None
    ranges = [f"{m.group(1)}-{m.group(2)}" for m in _STUDENT_RANGE_RE.finditer(compact)]
    return group, ranges


def _extract_student_assigned_rows(page: Any, page_num: int) -> list[StudentAssignedRecord]:
    tables = page.extract_tables() or []
    records: list[StudentAssignedRecord] = []
    for table in tables:
        for row in table:
            cells = [_clean_cell(c) for c in (row or [])]
            if len(cells) < 8:
                continue
            if cells[0] in ("曜日", "") and cells[2] in ("科目名", ""):
                continue
            code = _to_halfwidth(cells[4]).strip()
            if not re.fullmatch(r"\d{5,6}", code):
                continue
            group, ranges = parse_student_id_cell(cells[6])
            records.append(
                StudentAssignedRecord(
                    page=page_num,
                    day=cells[0],
                    period=_to_halfwidth(cells[1]),
                    subject_name=cells[2],
                    instructor=cells[3],
                    rishu_code=code,
                    term=cells[5],
                    student_id_raw=cells[6],
                    student_group=group,
                    student_number_ranges=ranges,
                    room=cells[7],
                )
            )
    return records


def _extract_timetable_rows(page: Any, page_num: int) -> list[ScheduleCourseRecord]:
    tables = page.extract_tables() or []
    records: list[ScheduleCourseRecord] = []
    for table in tables:
        for row in table:
            cells = [_clean_cell(c) for c in (row or [])]
            if len(cells) < 7:
                continue
            if cells[0] in ("曜・時", "") and cells[1] in ("科目名", ""):
                continue
            code = _to_halfwidth(cells[2]).strip()
            if not re.fullmatch(r"\d{5,6}", code):
                continue
            slot = _to_halfwidth(cells[0])
            if "・" in slot:
                day, period = slot.split("・", 1)
            else:
                day, period = slot, ""
            remarks = cells[4]
            records.append(
                ScheduleCourseRecord(
                    page=page_num,
                    slot=slot,
                    day=day,
                    period=period,
                    subject_name=cells[1],
                    rishu_code=code,
                    instructor=cells[3],
                    remarks=remarks,
                    room=cells[5],
                    subject_field=cells[6],
                    parsed_remarks=parse_schedule_remarks(remarks),
                )
            )
    return records


def _normalize_title_key(title: str) -> str:
    return normalize_string(title).lower()


def inspect_gms_schedule_pdf(
    pdf_path: Path = DEFAULT_PDF_PATH,
    *,
    courses_detail_path: Path | None = DEFAULT_DETAIL_JSON,
    curriculum_json_path: Path | None = DEFAULT_CURRICULUM_JSON,
) -> dict[str, Any]:
    """Parse `2026_schedule_GMS.pdf` and cross-analyze with existing Komazawa datasets."""
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    assigned_records: list[StudentAssignedRecord] = []
    timetable_records: list[ScheduleCourseRecord] = []
    page_summary: dict[str, Any] = {
        "total_pages": 0,
        "guide_pages": [1, 2, 3, 4],
        "student_assigned_pages": [5, 6, 7],
        "timetable_pages": [],
        "page_dimensions": [],
    }

    with pdfplumber.open(pdf_path) as pdf:
        page_summary["total_pages"] = len(pdf.pages)
        dims = {(round(float(p.width), 2), round(float(p.height), 2)) for p in pdf.pages}
        page_summary["page_dimensions"] = [f"{w}x{h}" for w, h in sorted(dims)]

        for idx, page in enumerate(pdf.pages, start=1):
            if 5 <= idx <= 7:
                assigned_records.extend(_extract_student_assigned_rows(page, idx))
            elif idx >= 8:
                page_summary["timetable_pages"].append(idx)
                timetable_records.extend(_extract_timetable_rows(page, idx))

    # Deduplicated code sets & distributions
    all_schedule_by_code: dict[str, list[ScheduleCourseRecord]] = defaultdict(list)
    for rec in timetable_records:
        all_schedule_by_code[rec.rishu_code].append(rec)

    field_row_counts = Counter(rec.subject_field for rec in timetable_records)
    field_code_sets: dict[str, set[str]] = defaultdict(set)
    for rec in timetable_records:
        field_code_sets[rec.subject_field].add(rec.rishu_code)
    field_unique_code_counts = {k: len(v) for k, v in sorted(field_code_sets.items(), key=lambda x: (-len(x[1]), x[0]))}

    lottery_row_counts = Counter(rec.parsed_remarks.lottery_flag or "none" for rec in timetable_records)
    gm_req_row_counts = Counter(rec.parsed_remarks.gm_req_type or "unparsed_or_non_gm" for rec in timetable_records)
    paired_rows = [rec for rec in timetable_records if rec.parsed_remarks.paired_slots]
    student_assigned_flagged_rows = [rec for rec in timetable_records if rec.parsed_remarks.is_student_assigned]
    multi_slot_codes = {
        code: sorted({r.slot for r in recs})
        for code, recs in all_schedule_by_code.items()
        if len({r.slot for r in recs}) > 1
    }

    assigned_code_set = {r.rishu_code for r in assigned_records}
    assigned_groups = sorted({r.student_group for r in assigned_records if r.student_group})
    assigned_subjects = sorted({r.subject_name for r in assigned_records})

    # Cross-analysis vs courses_detail.json
    detail_cross: dict[str, Any] = {}
    if courses_detail_path and courses_detail_path.exists():
        detail_courses = json.loads(courses_detail_path.read_text(encoding="utf-8"))
        detail_by_code = {str(c.get("syllabus_id", "")).strip(): c for c in detail_courses if c.get("syllabus_id")}

        sched_codes = set(all_schedule_by_code.keys())
        major_codes = field_code_sets.get("専門教育", set())
        detail_codes = set(detail_by_code.keys())

        in_both = sched_codes & detail_codes
        sched_only = sched_codes - detail_codes
        detail_only = detail_codes - sched_codes

        sched_only_by_field = Counter(all_schedule_by_code[c][0].subject_field for c in sched_only)
        major_in_detail = major_codes & detail_codes
        major_sched_only = major_codes - detail_codes

        # Check how many detail courses had generic 1-4 or missing year_range vs get concrete GM years
        generic_year_in_detail = 0
        resolved_gm_year_for_detail = 0
        resolved_gm_req_for_detail = 0
        year_mismatch_examples: list[dict[str, Any]] = []
        for code in sorted(in_both):
            d = detail_by_code[code]
            d_year = _clean_cell(d.get("year_range"))
            if not d_year or d_year in ("１〜４年次", "1〜4年次", "１～４年次"):
                generic_year_in_detail += 1
            sched_rec = all_schedule_by_code[code][0]
            if sched_rec.parsed_remarks.gm_eligible_years:
                resolved_gm_year_for_detail += 1
            if sched_rec.parsed_remarks.gm_req_type:
                resolved_gm_req_for_detail += 1
            if d_year and sched_rec.parsed_remarks.gm_eligible_years and len(year_mismatch_examples) < 10:
                year_mismatch_examples.append(
                    {
                        "code": code,
                        "title": sched_rec.subject_name,
                        "detail_year_range": d_year,
                        "schedule_gm_years": sched_rec.parsed_remarks.gm_eligible_years,
                        "schedule_gm_req": sched_rec.parsed_remarks.gm_req_raw,
                    }
                )

        detail_cross = {
            "courses_detail_total": len(detail_codes),
            "schedule_unique_codes": len(sched_codes),
            "schedule_major_unique_codes": len(major_codes),
            "overlap_all": len(in_both),
            "schedule_only_count": len(sched_only),
            "schedule_only_by_field": dict(sched_only_by_field),
            "schedule_only_samples": [
                {
                    "code": c,
                    "title": all_schedule_by_code[c][0].subject_name,
                    "field": all_schedule_by_code[c][0].subject_field,
                    "remarks": all_schedule_by_code[c][0].remarks,
                }
                for c in sorted(sched_only)[:15]
            ],
            "detail_only_count": len(detail_only),
            "detail_only_samples": [
                {
                    "code": c,
                    "title": detail_by_code[c].get("subject_name"),
                    "semester": detail_by_code[c].get("semester"),
                    "term_schedule": detail_by_code[c].get("term_schedule"),
                }
                for c in sorted(detail_only)[:15]
            ],
            "major_overlap_with_detail": len(major_in_detail),
            "major_schedule_only_count": len(major_sched_only),
            "major_schedule_only_samples": [
                {
                    "code": c,
                    "title": all_schedule_by_code[c][0].subject_name,
                    "remarks": all_schedule_by_code[c][0].remarks,
                }
                for c in sorted(major_sched_only)[:15]
            ],
            "assigned_codes_in_timetable": len(assigned_code_set & sched_codes),
            "assigned_codes_in_detail": len(assigned_code_set & detail_codes),
            "detail_generic_or_empty_year_among_overlap": generic_year_in_detail,
            "schedule_resolved_gm_year_among_overlap": resolved_gm_year_for_detail,
            "schedule_resolved_gm_req_among_overlap": resolved_gm_req_for_detail,
            "year_comparison_samples": year_mismatch_examples,
        }

    # Cross-analysis vs gms_pdf_inspection.json (2026_21.pdf)
    curriculum_cross: dict[str, Any] = {}
    if curriculum_json_path and curriculum_json_path.exists():
        curr_data = json.loads(curriculum_json_path.read_text(encoding="utf-8"))
        unmatched_titles: list[str] = curr_data.get("syllabus_match", {}).get("unmatched_titles", [])
        all_curr_titles: list[str] = [r["title"] for r in curr_data.get("records", []) if r.get("title")]

        sched_title_map: dict[str, list[ScheduleCourseRecord]] = defaultdict(list)
        for rec in timetable_records:
            sched_title_map[_normalize_title_key(rec.subject_name)].append(rec)

        def _match_title(title: str) -> list[ScheduleCourseRecord]:
            norm = _normalize_title_key(title)
            if norm in sched_title_map:
                return sched_title_map[norm]
            # Try substring / prefix match for numbered or annotated variants
            hits: list[ScheduleCourseRecord] = []
            for k, recs in sched_title_map.items():
                if norm and (k == norm or k.startswith(norm)):
                    hits.extend(recs)
            return hits

        matched_curr_count = sum(1 for t in all_curr_titles if _match_title(t))
        unmatched_resolved_in_schedule: list[dict[str, Any]] = []
        still_unmatched_in_schedule: list[str] = []
        for t in unmatched_titles:
            hits = _match_title(t)
            if hits:
                unmatched_resolved_in_schedule.append(
                    {
                        "curriculum_title": t,
                        "matched_codes": sorted({h.rishu_code for h in hits}),
                        "sample_subject_name": hits[0].subject_name,
                        "sample_field": hits[0].subject_field,
                        "sample_remarks": hits[0].remarks,
                    }
                )
            else:
                still_unmatched_in_schedule.append(t)

        curriculum_cross = {
            "curriculum_records_total": len(all_curr_titles),
            "matched_in_schedule_count": matched_curr_count,
            "prev_unmatched_total": len(unmatched_titles),
            "prev_unmatched_found_in_schedule": unmatched_resolved_in_schedule,
            "prev_unmatched_still_absent": still_unmatched_in_schedule,
        }

    return {
        "pdf_path": str(pdf_path),
        "page_summary": {
            "total_pages": page_summary["total_pages"],
            "guide_pages": page_summary["guide_pages"],
            "student_assigned_pages": page_summary["student_assigned_pages"],
            "timetable_page_count": len(page_summary["timetable_pages"]),
            "timetable_page_range": [
                min(page_summary["timetable_pages"]) if page_summary["timetable_pages"] else None,
                max(page_summary["timetable_pages"]) if page_summary["timetable_pages"] else None,
            ],
            "page_dimensions": page_summary["page_dimensions"],
        },
        "student_assigned_summary": {
            "row_count": len(assigned_records),
            "unique_rishu_codes": len(assigned_code_set),
            "unique_subject_names": len(assigned_subjects),
            "subject_names": assigned_subjects,
            "student_groups": assigned_groups,
        },
        "timetable_summary": {
            "row_count": len(timetable_records),
            "unique_rishu_codes": len(all_schedule_by_code),
            "subject_field_row_counts": dict(field_row_counts),
            "subject_field_unique_code_counts": field_unique_code_counts,
            "lottery_flag_row_counts": dict(lottery_row_counts),
            "gm_req_type_row_counts": dict(gm_req_row_counts),
            "paired_slot_row_count": len(paired_rows),
            "student_assigned_flagged_row_count": len(student_assigned_flagged_rows),
            "multi_slot_code_count": len(multi_slot_codes),
        },
        "cross_analysis": {
            "vs_courses_detail": detail_cross,
            "vs_curriculum_pdf": curriculum_cross,
        },
        "student_assigned_records": [r.model_dump() for r in assigned_records],
        "timetable_records": [r.model_dump() for r in timetable_records],
    }


def render_markdown_report(result: dict[str, Any]) -> str:
    ps = result["page_summary"]
    sa = result["student_assigned_summary"]
    tt = result["timetable_summary"]
    dc = result["cross_analysis"].get("vs_courses_detail", {})
    cc = result["cross_analysis"].get("vs_curriculum_pdf", {})

    lines: list[str] = [
        "# 駒澤大学 GMS学部 授業時間表PDF (`2026_schedule_GMS.pdf`) 調査・充足状況切り分けレポート",
        "",
        "## 1. 概要と検証対象データ",
        f"- 対象PDF: `{result['pdf_path']}`",
        f"- 総ページ数: **{ps['total_pages']} ページ**（サイズ: {', '.join(ps['page_dimensions'])}）",
        "  - P1–4: 表紙・『授業時間表』の見方・時限表・KONECO事前登録ルール解説",
        f"  - P5–7: **学生番号指定科目一覧（１年次生対象）**（8列テーブル）",
        f"  - P8–{ps['timetable_page_range'][1]}: **授業時間表（グローバル・メディア・スタディーズ学部）**（7列テーブル、`{ps['timetable_page_count']}` ページ）",
        "",
        "## 2. `2026_schedule_GMS.pdf` の抽出実績",
        "",
        "### 2-1. 学生番号指定科目一覧（P5–7・1年次生初期割当）",
        f"- 抽出行数: **{sa['row_count']} 行**",
        f"- ユニーク履修コード数: **{sa['unique_rishu_codes']} 件**",
        f"- 対象科目名 ({sa['unique_subject_names']} 科目): {', '.join(sa['subject_names'])}",
        f"- 抽出された学生番号クラス群 ({len(sa['student_groups'])} 群): {', '.join(sa['student_groups'][:12])}{' ...' if len(sa['student_groups']) > 12 else ''}",
        "- 注記（P3明記）: 必修科目および学生番号指定科目は KONECO（Web履修登録）画面上で曜日・時限があらかじめ登録されている。",
        "",
        "### 2-2. 授業時間表（P8–67）",
        f"- 抽出行数: **{tt['row_count']} 行**（ユニーク履修コード数: **{tt['unique_rishu_codes']} 件**）",
        f"- 週2回ペア曜限（備考に `水１` 等を併記）の行数: **{tt['paired_slot_row_count']} 行**（複数スロット出現コード数: **{tt['multi_slot_code_count']} 件**）",
        f"- 備考に `学生番号指定科目` を含む行数: **{tt['student_assigned_flagged_row_count']} 行**",
        "",
        "#### 科目分野名（`科目分野名` 列）の内訳",
        "| 科目分野名 | 行数 | ユニーク履修コード数 |",
        "| --- | ---: | ---: |",
    ]
    for field_name, code_cnt in tt["subject_field_unique_code_counts"].items():
        row_cnt = tt["subject_field_row_counts"].get(field_name, 0)
        lines.append(f"| `{field_name}` | {row_cnt} | {code_cnt} |")

    lines.extend([
        "",
        "#### 登録区分（`◎予` / `◎抽`）および GMS 要件区分（`備考` 内 `ＧＭ...`）の内訳",
        "| 登録区分フラグ | 行数 | GMS要件区分 (`parsed`) | 行数 |",
        "| --- | ---: | --- | ---: |",
    ])
    lot_items = list(tt["lottery_flag_row_counts"].items())
    req_items = list(tt["gm_req_type_row_counts"].items())
    for i in range(max(len(lot_items), len(req_items))):
        lk, lv = lot_items[i] if i < len(lot_items) else ("", "")
        rk, rv = req_items[i] if i < len(req_items) else ("", "")
        lines.append(f"| `{lk}` | {lv} | `{rk}` | {rv} |")

    if dc:
        lines.extend([
            "",
            "## 3. 既存データとの突合結果",
            "",
            "### 3-1. `courses_detail.json`（`detail/*.html` 由来の 1,406 件）との履修コード突合",
            f"- `courses_detail.json` 総件数: **{dc['courses_detail_total']} 件**",
            f"- 時間割PDF ユニーク履修コード総数: **{dc['schedule_unique_codes']} 件**（うち `専門教育`: **{dc['schedule_major_unique_codes']} 件**）",
            f"- 両方に存在（一致）: **{dc['overlap_all']} 件**（うち `専門教育` 一致: **{dc['major_overlap_with_detail']} 件**）",
            f"- 時間割PDFのみに存在: **{dc['schedule_only_count']} 件**（うち `専門教育`: **{dc['major_schedule_only_count']} 件**）",
            f"  - 時間割のみの分野内訳: {dc['schedule_only_by_field']}",
            f"- `courses_detail.json` のみに存在: **{dc['detail_only_count']} 件**",
            f"- 学生番号指定科目 ({sa['unique_rishu_codes']} 件) の一致: 時間割P8-67と **{dc['assigned_codes_in_timetable']} 件** / `courses_detail.json` と **{dc['assigned_codes_in_detail']} 件**",
            "",
            "#### 配当年次・要件区分の補完効果（一致分の内訳）",
            f"- `courses_detail.json` 側で配当年次が汎用値（`１〜４年次` 等）または空だった件数: **{dc['detail_generic_or_empty_year_among_overlap']} / {dc['overlap_all']} 件**",
            f"- 時間割PDF `備考` から GMS 配当年次を抽出できた件数: **{dc['schedule_resolved_gm_year_among_overlap']} / {dc['overlap_all']} 件**",
            f"- 時間割PDF `備考` から GMS 要件区分（必/選必/選）を抽出できた件数: **{dc['schedule_resolved_gm_req_among_overlap']} / {dc['overlap_all']} 件**",
            "",
        ])
        if dc.get("major_schedule_only_samples"):
            lines.append("#### 時間割PDF（専門教育）にのみ存在する科目の代表例")
            for s in dc["major_schedule_only_samples"][:10]:
                lines.append(f"- `{s['code']}` {s['title']} （備考: `{s['remarks']}`）")
            lines.append("")
        if dc.get("detail_only_samples"):
            lines.append("#### `courses_detail.json` のみに存在する科目の代表例")
            for s in dc["detail_only_samples"][:10]:
                lines.append(f"- `{s['code']}` {s['title']} （{s.get('semester')} / {s.get('term_schedule')}）")
            lines.append("")

    if cc:
        lines.extend([
            "### 3-2. `2026_21.pdf`（履修系統図 149 科目）との突合",
            f"- 履修系統図全レコード数: **{cc['curriculum_records_total']} 件** / 時間割PDFとの科目名一致: **{cc['matched_in_schedule_count']} 件**",
            f"- `courses_detail.json` で未マッチだった {cc['prev_unmatched_total']} 科目のうち、時間割PDFで発見された件数: **{len(cc['prev_unmatched_found_in_schedule'])} 件**",
        ])
        for item in cc["prev_unmatched_found_in_schedule"]:
            lines.append(
                f"  - `{item['curriculum_title']}` -> 時間割 `{item['sample_subject_name']}` "
                f"(codes={item['matched_codes']}, field=`{item['sample_field']}`, remarks=`{item['sample_remarks']}`)"
            )
        if cc["prev_unmatched_still_absent"]:
            lines.append(f"- 時間割PDFにも存在しない（2026年度未開講等の可能性が高い）科目 ({len(cc['prev_unmatched_still_absent'])} 件):")
            for t in cc["prev_unmatched_still_absent"]:
                lines.append(f"  - `{t}`")
        lines.append("")

    lines.extend([
        "## 4. 充足状況の切り分け（既存データ vs 新データ vs なお不足している点）",
        "",
        "### 4-1. 既存データ（`detail/*.html` + `2026_21.pdf`）のみで充足できていた点",
        "- **シラバス本文・授業詳細・基本曜限・予約/抽選区分**: 授業の概要、到達目標、授業計画、成績評価方法、テキスト/参考文献、担当者、単位数、開講学期、`term_schedule`、`teaching_type`（`◎予`/`◎抽`）（`courses_detail.json` 1,406 件）。",
        "- **専門科目のカリキュラム階層とDP**: `2026_21.pdf` による149件の専門科目マスタ、科目区分記号（■必修/◆選択必修/●選択）、階層（基礎/応用/発展・分野見出し）、DP（1〜4）対応。",
        "",
        "### 4-2. `2026_schedule_GMS.pdf` により新たに充足・補完できる点",
        "1. **履修コード単位の正確な配当年次とGMS要件区分**: `courses_detail.json` では全学共通科目や一部専門科目が `１〜４年次` 扱いになっていたが、時間割 `備考` の `ＧＭ１２３４選必` / `ＧＭ２３４選` 等により、**GMS生にとっての実質的な履修可能年次と必/選必/選区分**が履修コード単位で確定できる。",
        "2. **`科目分野名` による専門/教養/語学/体育/宗教の明確な分離**: `専門教育` と `教養教育科目*`・`語学`・`保健体育科目`・`宗教教育科目` をシラバスID単位で厳密にフィルタリングできる（GMS専門科目実験の母集団切り出しに直接利用可能）。",
        "3. **学生番号指定科目の初期必修割当（1年次タイムテーブル固定ブロック）**: P5–7 により、1年次必修英語・基礎ゼミ等のクラス別（例: `GK 6 (001～023)`）の初期固定コマが確定し、**「空きコマに基づく履修提案（実験Cの制約推論）」の前提条件**がデータとして表現可能になる。",
        "4. **週2回授業のペア曜限制約と教場名**: `（前期）ＧＭ１必・学生番号指定科目・水１` のように同一履修コードが2コマを占めるケースおよび `教場名` を機械的に検出でき、時間割衝突判定の精度が上がる。",
        "5. **シラバスHTML欠損・未開講の切り分け**: `2026_21.pdf` 未マッチ11件のうち、時間割に存在するか未開講かを分離できる。",
        "",
        "### 4-3. 両データを合わせてもなお不足している点",
        "1. **履修系統図の「矢印（前提・推奨順序エッジ）」**: `2026_21.pdf` にはベクタ線の矢印がなく（`lines=0, curves=0`）、`2026_schedule_GMS.pdf` にも前提科目関係はないため、科目間の前後関係エッジは階層・科目番号（I/II/III）・シラバス内記述からの抽出または人手キュレーションが必要。",
        "2. **卒業要件の正確な総単位数・区分別上限/下限・ゼミ/卒論着手条件**: 要覧（履修要覧PDF等）にある「卒業に必要な128単位の内訳（一般教養・外国語・専門必修・選択必修・自由選択の枠と算入上限）」や進級・卒業要件ルール。",
        "3. **他学部他学科履修・教職/資格科目の詳細枠**: 時間割には一部共通科目が載るが、他学科公開科目の算入可否やキャップ制（年間/学期上限単位数）は要覧側ルールが必要。",
        "4. **定員・抽選倍率・前年度履修実績**: 抽選科目（`◎抽`）の実際の当選難易度までは時間割PDFには含まれない。",
        "",
        "## 5. 次のアクション（Ingestion / 実験設計への反映）",
        "- `2026_schedule_GMS.pdf` のパーサを Komazawa ingestion パイプラインに組み込み、`専門教育` フィルタ + `gm_eligible_years` + `gm_req_type` + `paired_slots` + `lottery_flag` を Neo4j/Postgres に投入可能にする。",
        "- 1年次学生番号指定ブロック（P5–7）をテスト用プロファイル（例: 学生番号 `001` 想定）の初期履修済み/固定コマとして実験Cの制約テストに活用する。",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect Komazawa GMS 2026_schedule_GMS.pdf and cross-check existing data.")
    parser.add_argument("--pdf", type=Path, default=DEFAULT_PDF_PATH)
    parser.add_argument("--courses-detail", type=Path, default=DEFAULT_DETAIL_JSON)
    parser.add_argument("--curriculum-json", type=Path, default=DEFAULT_CURRICULUM_JSON)
    parser.add_argument("--json-out", type=Path, default=DEFAULT_JSON_OUT)
    parser.add_argument("--report-out", type=Path, default=DEFAULT_REPORT_OUT)
    args = parser.parse_args()

    result = inspect_gms_schedule_pdf(
        args.pdf,
        courses_detail_path=args.courses_detail,
        curriculum_json_path=args.curriculum_json,
    )
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    report = render_markdown_report(result)
    args.report_out.parent.mkdir(parents=True, exist_ok=True)
    args.report_out.write_text(report, encoding="utf-8")
    print(f"Wrote JSON: {args.json_out}")
    print(f"Wrote Report: {args.report_out}")


if __name__ == "__main__":
    main()
