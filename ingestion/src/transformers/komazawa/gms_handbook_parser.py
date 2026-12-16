"""Parser for Komazawa University GMS Faculty Handbook (`07.gms2026book1.pdf`), p.84+ Specialized Courses.

Extracts structured tables for:
  - p.85: Credit allocation changes by cohort (`credit_allocation_changes`)
  - p.86-89: Specialized education course catalog (`specialized_courses`)
  - p.90: Ineligible old / discontinued courses (`ineligible_old_courses`)
  - p.92-95: Course & ACE English Program designated courses (`course_program_requirements`)
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import httpx
import pdfplumber
from pydantic import BaseModel, Field

from src.transformers.komazawa.curriculum_block_parser import normalize_string

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_HANDBOOK_URL = "https://www.komazawa-u.ac.jp/campuslife/07.gms2026book1.pdf"
DEFAULT_PDF_PATH = PROJECT_ROOT / "data" / "raw" / "university" / "komazawa" / "2026" / "handbook" / "07.gms2026book1.pdf"
DEFAULT_JSON_OUT = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "handbook" / "gms_handbook_specialized.json"

_FW_MAP = str.maketrans("０１２３４５６７８９ＡＢＣⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ（）「」・", "0123456789ABCⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ()「」・")
_REQ_MAP = {
    "必修": "required",
    "選択必修": "elective_required",
    "選択": "elective",
}
_PREREQ_RE = re.compile(r"「([^」]+)」の単位修得者のみ履修可能")

_COURSE_PROGRAM_TABLE_MAP: dict[tuple[int, int], str] = {
    (92, 2): "データサイエンス・AIコース",
    (93, 0): "グローバルビジネスコース",
    (93, 1): "デジタルコンテンツコース",
    (94, 0): "デジタルコンテンツコース",
    (94, 1): "グローバルポリシーコース",
    (95, 0): "ACE English Program",
}


class HandbookSpecializedCourse(BaseModel):
    page: int
    req_raw: str
    req_type: str
    sub_group_raw: str | None = None
    required_summary: str | None = None
    subject_name: str
    normalized_title: str
    is_star_no_reservation: bool = False
    is_discontinued: bool = False
    credits: float | None = None
    term_type: str | None = None
    eligible_years: list[int] = Field(default_factory=list)
    registration_method: str | None = None
    is_twice_weekly: bool = False
    has_ineligible_old_course: bool = False
    notes: str = ""
    extracted_prerequisites: list[str] = Field(default_factory=list)


class IneligibleOldCourseRecord(BaseModel):
    current_subject_name: str
    old_subject_name: str
    is_discontinued: bool
    acquired_year_rule: str


class CourseProgramItem(BaseModel):
    page: int
    program_name: str
    role: str
    subject_name: str
    normalized_title: str
    is_discontinued: bool = False
    credits: float | None = None
    term_type: str | None = None
    eligible_years: list[int] = Field(default_factory=list)


class CreditAllocationChange(BaseModel):
    subject_name: str
    before_allocation: str
    after_allocation: str
    note: str = ""


def _clean(val: str | None) -> str:
    if not val:
        return ""
    return re.sub(r"\s+", " ", val.replace("\u3000", " ")).strip()


def _clean_multiline(val: str | None) -> str:
    if not val:
        return ""
    return "\n".join(line.strip() for line in val.replace("\u3000", " ").splitlines() if line.strip())


def _norm_title_clean(raw_name: str) -> tuple[str, bool, bool]:
    """Strip trailing ★ / ※ markers from handbook course names."""
    text = _clean(raw_name)
    is_star = "★" in text
    is_disc = "※" in text
    cleaned = re.sub(r"[★※]+", "", text).strip()
    return cleaned, is_star, is_disc


def _parse_years(cells: list[str]) -> list[int]:
    years: list[int] = []
    for c in cells:
        hw = c.translate(_FW_MAP).strip()
        if hw in ("1", "2", "3", "4"):
            years.append(int(hw))
    return sorted(set(years))


def _parse_credits(raw: str) -> float | None:
    hw = raw.translate(_FW_MAP).strip()
    m = re.search(r"\d+(?:\.\d+)?", hw)
    return float(m.group(0)) if m else None


def fetch_handbook_pdf(url: str = DEFAULT_HANDBOOK_URL, dest: Path = DEFAULT_PDF_PATH) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=60.0, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
    return dest


def _parse_p85_changes(page: Any) -> list[CreditAllocationChange]:
    tables = page.extract_tables() or []
    changes: list[CreditAllocationChange] = []
    for table in tables:
        if not table or len(table[0]) < 3:
            continue
        header = "".join(_clean(c) for c in table[0])
        if "科目名" not in header:
            continue
        for row in table[1:]:
            cells = [_clean(c) for c in row]
            if not any(cells):
                continue
            subj = cells[0]
            if not subj or subj == "科目名":
                continue
            if len(cells) >= 4:
                changes.append(
                    CreditAllocationChange(
                        subject_name=subj,
                        before_allocation=cells[2] if len(cells) > 2 else "",
                        after_allocation=cells[3] if len(cells) > 3 else "",
                        note=cells[1] if len(cells) > 1 else "",
                    )
                )
            elif len(cells) == 3:
                changes.append(
                    CreditAllocationChange(
                        subject_name=subj,
                        before_allocation=cells[1],
                        after_allocation=cells[2],
                    )
                )
    return changes


def _parse_p86_89_catalog(pdf: Any) -> list[HandbookSpecializedCourse]:
    records: list[HandbookSpecializedCourse] = []
    current_req = ""
    current_summary = ""
    current_sub_group = ""

    for pno in range(86, 90):
        page = pdf.pages[pno - 1]
        tables = page.extract_tables() or []
        for table in tables:
            if not table:
                continue
            header_cells = [re.sub(r"\s+", "", c or "") for c in table[0]]
            # Find key column indices dynamically
            try:
                idx_name = next(i for i, h in enumerate(header_cells) if "科目名" in h)
                idx_unit = next(i for i, h in enumerate(header_cells) if "単位" in h)
                idx_term = next(i for i, h in enumerate(header_cells) if "開講期" in h)
                idx_year_start = next(i for i, h in enumerate(header_cells) if "配当年次" in h)
                idx_method = next(i for i, h in enumerate(header_cells) if "履修方法" in h)
                idx_twice = next(i for i, h in enumerate(header_cells) if "週2回" in h or "週２回" in h)
                idx_inelig = next(i for i, h in enumerate(header_cells) if "履修不可" in h)
                idx_notes = next(i for i, h in enumerate(header_cells) if "注意事項" in h)
            except StopIteration:
                continue

            for row in table[1:]:
                raw_cells = [c if c is not None else "" for c in row]
                if len(raw_cells) <= idx_notes:
                    continue
                first_col = re.sub(r"\s+", "", raw_cells[0] or "")
                if first_col in ("必・選", "科目数", ""):
                    pass
                elif "選択必修" in first_col:
                    current_req = "選択必修"
                    m_grp = re.search(r"([①②③④1-4])", first_col)
                    current_sub_group = m_grp.group(1) if m_grp else ""
                elif first_col in _REQ_MAP:
                    current_req = first_col
                    current_sub_group = ""

                # Summary / sub-group columns sit between col 1 and idx_name - 1
                summary_parts = [_clean(raw_cells[i]) for i in range(1, idx_name)]
                if idx_name >= 4 and summary_parts[-1]:
                    current_sub_group = summary_parts[-1]
                elif any(summary_parts):
                    current_summary = " / ".join(p for p in summary_parts if p)

                raw_name = _clean(raw_cells[idx_name])
                if not raw_name or raw_name in ("科目名",):
                    continue

                subj_name, is_star, is_disc = _norm_title_clean(raw_name)
                credits = _parse_credits(_clean(raw_cells[idx_unit]))
                term_type = _clean(raw_cells[idx_term]) or None
                years = _parse_years([_clean(raw_cells[i]) for i in range(idx_year_start, idx_year_start + 4)])
                method_raw = _clean(raw_cells[idx_method]).translate(_FW_MAP)
                reg_method = method_raw if method_raw in ("A", "B", "C") else None
                twice_raw = _clean(raw_cells[idx_twice])
                is_twice = "週2" in twice_raw or "週２" in twice_raw
                inelig_raw = _clean(raw_cells[idx_inelig])
                has_inelig = "有" in inelig_raw
                notes = _clean_multiline(raw_cells[idx_notes])
                prereqs = [m.group(1).strip() for m in _PREREQ_RE.finditer(notes)]

                records.append(
                    HandbookSpecializedCourse(
                        page=pno,
                        req_raw=current_req,
                        req_type=_REQ_MAP.get(current_req, "unknown"),
                        sub_group_raw=current_sub_group or None,
                        required_summary=current_summary or None,
                        subject_name=subj_name,
                        normalized_title=normalize_string(subj_name),
                        is_star_no_reservation=is_star,
                        is_discontinued=is_disc,
                        credits=credits,
                        term_type=term_type,
                        eligible_years=years,
                        registration_method=reg_method,
                        is_twice_weekly=is_twice,
                        has_ineligible_old_course=has_inelig,
                        notes=notes,
                        extracted_prerequisites=prereqs,
                    )
                )
    return records


def _parse_p90_ineligible(page: Any) -> list[IneligibleOldCourseRecord]:
    tables = page.extract_tables() or []
    records: list[IneligibleOldCourseRecord] = []
    if not tables:
        return records
    current_curr = ""
    current_year_rule = ""
    for row in tables[0][1:]:
        cells = [_clean(c) for c in row]
        if len(cells) < 4:
            continue
        if cells[0]:
            current_curr = cells[0]
        if cells[3]:
            current_year_rule = cells[3]
        if not cells[1]:
            continue
        records.append(
            IneligibleOldCourseRecord(
                current_subject_name=current_curr,
                old_subject_name=cells[1],
                is_discontinued=("※" in cells[2]),
                acquired_year_rule=current_year_rule,
            )
        )
    return records


def _parse_p92_95_programs(pdf: Any) -> list[CourseProgramItem]:
    items: list[CourseProgramItem] = []
    for (pno, tidx), prog_name in _COURSE_PROGRAM_TABLE_MAP.items():
        page = pdf.pages[pno - 1]
        tables = page.extract_tables() or []
        if tidx >= len(tables):
            continue
        table = tables[tidx]
        current_role = ""
        for row in table[1:]:
            cells = [_clean(c) for c in row]
            if len(cells) < 8:
                continue
            if cells[0]:
                if "必須" in cells[0]:
                    current_role = "required"
                elif "選択" in cells[0]:
                    current_role = "elective"
                else:
                    current_role = cells[0]
            raw_name = cells[1]
            if not raw_name:
                continue
            subj_name, _, is_disc = _norm_title_clean(raw_name)
            items.append(
                CourseProgramItem(
                    page=pno,
                    program_name=prog_name,
                    role=current_role or "unknown",
                    subject_name=subj_name,
                    normalized_title=normalize_string(subj_name),
                    is_discontinued=is_disc,
                    credits=_parse_credits(cells[2]),
                    term_type=cells[3] or None,
                    eligible_years=_parse_years(cells[4:8]),
                )
            )
    return items


def parse_gms_handbook(pdf_path: Path = DEFAULT_PDF_PATH) -> dict[str, Any]:
    """Parse p.84+ specialized courses, rules, and course-program tables from `07.gms2026book1.pdf`."""
    if not pdf_path.exists():
        raise FileNotFoundError(f"Handbook PDF not found: {pdf_path}")

    with pdfplumber.open(pdf_path) as pdf:
        total_pages = len(pdf.pages)
        p85_changes = _parse_p85_changes(pdf.pages[84])
        specialized_courses = _parse_p86_89_catalog(pdf)
        ineligible_old = _parse_p90_ineligible(pdf.pages[89])
        program_items = _parse_p92_95_programs(pdf)

    req_counts = Counter(c.req_type for c in specialized_courses)
    method_counts = Counter(c.registration_method or "none" for c in specialized_courses)
    prog_counts = Counter(p.program_name for p in program_items)

    return {
        "pdf_path": str(pdf_path),
        "total_pages": total_pages,
        "summary": {
            "specialized_course_rows": len(specialized_courses),
            "unique_specialized_titles": len({c.normalized_title for c in specialized_courses}),
            "req_type_counts": dict(req_counts),
            "registration_method_counts": dict(method_counts),
            "star_no_reservation_count": sum(1 for c in specialized_courses if c.is_star_no_reservation),
            "twice_weekly_count": sum(1 for c in specialized_courses if c.is_twice_weekly),
            "has_ineligible_old_flag_count": sum(1 for c in specialized_courses if c.has_ineligible_old_course),
            "explicit_prereq_count": sum(1 for c in specialized_courses if c.extracted_prerequisites),
            "credit_allocation_changes_count": len(p85_changes),
            "ineligible_old_course_rows": len(ineligible_old),
            "course_program_item_rows": len(program_items),
            "course_program_counts": dict(prog_counts),
        },
        "credit_allocation_changes": [c.model_dump() for c in p85_changes],
        "specialized_courses": [c.model_dump() for c in specialized_courses],
        "ineligible_old_courses": [c.model_dump() for c in ineligible_old],
        "course_program_requirements": [p.model_dump() for p in program_items],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse Komazawa GMS 2026 handbook p.84+ specialized courses.")
    parser.add_argument("--pdf", type=Path, default=DEFAULT_PDF_PATH)
    parser.add_argument("--fetch", action="store_true", help="Download PDF from official URL before parsing")
    parser.add_argument("--url", type=str, default=DEFAULT_HANDBOOK_URL)
    parser.add_argument("--json-out", type=Path, default=DEFAULT_JSON_OUT)
    args = parser.parse_args()

    if args.fetch or not args.pdf.exists():
        fetch_handbook_pdf(args.url, args.pdf)

    payload = parse_gms_handbook(args.pdf)
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote handbook JSON: {args.json_out} ({payload['summary']['specialized_course_rows']} specialized rows)")


if __name__ == "__main__":
    main()
