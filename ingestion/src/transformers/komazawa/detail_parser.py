"""Komazawa University Detail Syllabus HTML Parser -> Canonical `courses_detail.json`.

Parses individual HTML pages (`detail/{rishu_code}.html`) using nested-table-aware
stdlib HTML parsing and outputs records conforming to the canonical `KansaiCourseDetail`
schema so existing PostgreSQL / Neo4j / Backend / Eval pipelines ingest them directly.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from src.transformers.kansai.schema import InstructorItem, KansaiCourseDetail, ParseReport, ScheduleSession
from src.transformers.komazawa.curriculum_block_parser import normalize_string
from src.transformers.komazawa.parser import extract_js_data

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_RAW_DIR = BASE_DIR / "data" / "raw" / "university" / "komazawa" / "2026"
DEFAULT_PARSED_DIR = BASE_DIR / "data" / "parsed" / "university" / "komazawa" / "2026"
DETAIL_URL_TEMPLATE = "https://www.komazawa-u.ac.jp/~kyoumu/syllabus_html2026/detail/{rishu_code}.html"

_YEAR_LABELS = {1: "１年次", 2: "２年次", 3: "３年次", 4: "４年次"}


def _clean_text(text: str) -> str:
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln).strip()


def _normalize_semester(raw_term: str | None) -> str | None:
    if not raw_term:
        return None
    t = raw_term.strip()
    if "通年" in t:
        return "通年"
    if "前期" in t:
        return "前期(春)"
    if "後期" in t:
        return "後期(秋)"
    return t


def _normalize_term_schedule(raw_sched: str | None) -> str | None:
    if not raw_sched:
        return None
    s = raw_sched.strip()
    m = re.search(r"([月火水木金土日])(?:曜日)?\s*([1-7１-７])(?:時限)?", s)
    if m:
        day = m.group(1)
        period = m.group(2).translate(str.maketrans("１２３４５６７", "1234567"))
        return f"{day}{period}"
    cleaned = _clean_text(s)
    return cleaned or None


def _parse_instructors(raw_text: str | None, *, is_primary: bool) -> tuple[list[InstructorItem], list[str]]:
    if not raw_text:
        return [], []
    items: list[InstructorItem] = []
    raw_names: list[str] = []
    for line in _clean_text(raw_text).splitlines():
        # 例: 勝野 正博（カツノ マサヒロ）
        name = re.sub(r"[（(][^）)]*[）)]\s*$", "", line).strip()
        if not name:
            continue
        raw_names.append(name)
        items.append(InstructorItem(name=name, code=None, is_primary=is_primary))
    return items, raw_names


class _TableNode:
    def __init__(self, attrs: dict[str, str]) -> None:
        self.attrs = attrs
        self.rows: list[list[tuple[str, str, list["_TableNode"]]]] = []  # [(tag, text, nested_tables)]


class _NestedTableParser(HTMLParser):
    """Stack-based HTML table parser that preserves inner tables (seiseki / schedule)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root_tables: list[_TableNode] = []
        self._table_stack: list[_TableNode] = []
        self._in_tr: list[list[tuple[str, str, list[_TableNode]]]] = []
        self._cell_stack: list[tuple[str, list[str], list[_TableNode]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k: (v or "") for k, v in attrs}
        if tag == "table":
            tbl = _TableNode(attr_map)
            if self._cell_stack:
                self._cell_stack[-1][2].append(tbl)
            else:
                self.root_tables.append(tbl)
            self._table_stack.append(tbl)
        elif tag == "tr" and self._table_stack:
            self._in_tr.append([])
        elif tag in ("th", "td") and self._in_tr:
            self._cell_stack.append((tag, [], []))
        elif tag == "br" and self._cell_stack:
            self._cell_stack[-1][1].append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("th", "td") and self._cell_stack:
            ctag, buf, nested = self._cell_stack.pop()
            if self._in_tr:
                self._in_tr[-1].append((ctag, _clean_text("".join(buf)), nested))
        elif tag == "tr" and self._in_tr:
            row = self._in_tr.pop()
            if self._table_stack and row:
                self._table_stack[-1].rows.append(row)
        elif tag == "table" and self._table_stack:
            self._table_stack.pop()

    def handle_data(self, data: str) -> None:
        if self._cell_stack:
            self._cell_stack[-1][1].append(data)


def _walk_tables(tables: list[_TableNode]) -> list[_TableNode]:
    out: list[_TableNode] = []
    for t in tables:
        out.append(t)
        for row in t.rows:
            for _, _, nested in row:
                if nested:
                    out.extend(_walk_tables(nested))
    return out


def parse_detail_html(
    html: str,
    *,
    rishu_code: str,
    raw_meta: dict[str, Any] | None = None,
    curriculum_entry: dict[str, Any] | None = None,
) -> KansaiCourseDetail:
    """Parse a single Komazawa detail HTML page into canonical KansaiCourseDetail."""
    parser = _NestedTableParser()
    parser.feed(html)
    all_tables = _walk_tables(parser.root_tables)

    fields: dict[str, str] = {}
    nested_by_label: dict[str, list[_TableNode]] = {}
    grading_pairs: list[str] = []
    schedule_sessions: list[ScheduleSession] = []
    prep_notes: list[str] = []

    for tbl in all_tables:
        cls = tbl.attrs.get("class", "")
        if "syllabus_inner_seiseki" in cls:
            for row in tbl.rows:
                vals = [txt for _, txt, _ in row]
                if len(vals) >= 2 and vals[0] and vals[1]:
                    grading_pairs.append(f"{vals[1]}: {vals[0]}")
                elif len(vals) == 1 and vals[0] and "free" in cls or (row and vals[0]):
                    if "%" not in vals[0] and vals[0] not in ("試験", "レポート", "小テスト", "平常点"):
                        grading_pairs.append(vals[0])
            continue

        for row in tbl.rows:
            # Handle multi-pair rows (e.g. 開講年度・期 | val | 開講曜日・時限 | val)
            i = 0
            while i < len(row):
                tag, txt, nested = row[i]
                if tag == "th" and txt:
                    if i + 1 < len(row) and row[i + 1][0] == "td":
                        _, val_txt, val_nested = row[i + 1]
                        fields.setdefault(txt, val_txt)
                        if val_nested:
                            nested_by_label[txt] = val_nested
                        i += 2
                        continue
                i += 1

    # Extract 授業スケジュール (第 N 回)
    sched_tables = _walk_tables(nested_by_label.get("授業スケジュール", []))
    current_session_num: int | None = None
    current_topic: str | None = None
    for st in sched_tables:
        for row in st.rows:
            texts = [txt for _, txt, _ in row if txt]
            if not texts:
                continue
            head = texts[0]
            m_ses = re.match(r"第\s*(\d+)\s*回", head)
            if m_ses:
                current_session_num = int(m_ses.group(1))
                # row に 授業の計画・内容 がある場合
                content_parts = [t for t in texts[1:] if t != "授業の計画・内容"]
                current_topic = " / ".join(content_parts)
                schedule_sessions.append(
                    ScheduleSession(
                        session_number=current_session_num,
                        raw_line=" ".join(texts),
                        topic=current_topic,
                    )
                )
            elif "準備学習" in head:
                rest = [t for t in texts[1:] if "予習・復習" not in t]
                if rest:
                    prefix = f"第{current_session_num}回: " if current_session_num else ""
                    prep_notes.append(prefix + " ".join(rest))

    # Core identifiers
    code_title = fields.get("履修コード/科目名称", "")
    subject_name = str((raw_meta or {}).get("kamoku_name") or "").strip()
    if not subject_name and "/" in code_title:
        subject_name = code_title.split("/", 1)[1].strip()

    year_term = fields.get("開講年度・期", "")
    m_year = re.search(r"(\d{4})年", year_term)
    academic_year = int(m_year.group(1)) if m_year else int((raw_meta or {}).get("syllabus_nendo") or 2026)
    raw_term = re.sub(r"^\d{4}年\s*", "", year_term).strip() if year_term else None
    semester = _normalize_semester(raw_term)

    term_schedule = _normalize_term_schedule(fields.get("開講曜日・時限"))

    credits_raw = fields.get("単位数") or None
    credits: float | None = None
    if credits_raw:
        m_cr = re.search(r"[\d.]+", credits_raw)
        if m_cr:
            credits = float(m_cr.group(0))

    prim_items, prim_raw = _parse_instructors(fields.get("主担当教員氏名(カナ)"), is_primary=True)
    sub_items, sub_raw = _parse_instructors(fields.get("副担当教員氏名(カナ)"), is_primary=False)

    # Textbooks & References (split bullet/newline lines cleanly)
    tb_raw = fields.get("教科書/テキスト", "")
    textbooks = [ln.lstrip("・").strip() for ln in tb_raw.splitlines() if ln.strip()]
    ref_raw = fields.get("参考書", "")
    references = [ln.lstrip("・").strip() for ln in ref_raw.splitlines() if ln.strip()]

    # Notes & active learning methods
    notes_parts = []
    for k in ("履修上の留意点等", "遠隔授業（オンライン授業）の実施回数"):
        if fields.get(k):
            notes_parts.append(f"[{k}] {fields[k]}")
    al_raw = fields.get("アクティブラーニング型の授業科目", "")
    teaching_methods = [ln.lstrip("・").strip() for ln in al_raw.splitlines() if ln.strip()]

    # Curriculum linkage (year_range & canonical grouped course_code)
    year_range = "１〜４年次"
    course_code = rishu_code
    if curriculum_entry:
        yr_int = curriculum_entry.get("year")
        if isinstance(yr_int, int) and yr_int in _YEAR_LABELS:
            year_range = _YEAR_LABELS[yr_int]
        if curriculum_entry.get("curriculum_code"):
            course_code = str(curriculum_entry["curriculum_code"])

    dept_str = str((raw_meta or {}).get("gakka_srnm") or "ＧＭ").strip()
    dept_codes = [d.strip() for d in dept_str.split("/") if d.strip()] or ["ＧＭ"]

    return KansaiCourseDetail(
        syllabus_id=rishu_code,
        academic_year=academic_year,
        course_code=course_code,
        timetable_code=rishu_code,
        subject_name=subject_name,
        subtitle=None,
        credits=credits,
        credits_raw=credits_raw,
        year_range=year_range,
        class_name=None,
        semester=semester,
        term_schedule=term_schedule,
        faculties=["グローバル・メディア・スタディーズ学部"],
        department_codes=dept_codes,
        subject_type_code=None,
        category_code=curriculum_entry.get("field_code") if curriculum_entry else None,
        language=None,
        teaching_type=fields.get("付記") or None,
        teaching_methods=teaching_methods,
        instructors=[*prim_items, *sub_items],
        instructors_tantou_raw=[*prim_raw, *sub_raw],
        instructors_tannin_raw=prim_raw,
        instructor_codes=[],
        contact_method=None,
        description=fields.get("授業概要", ""),
        objectives=fields.get("到達目標(ねらい)") or None,
        schedule_raw="\n".join(f"第{s.session_number}回: {s.topic}" for s in schedule_sessions) or None,
        schedule_sessions=schedule_sessions,
        work_outside_class="\n".join(prep_notes[:5]) or None,
        grading_policy=" / ".join(grading_pairs) or None,
        evaluation_criteria=None,
        feedback_method=None,
        textbooks=textbooks,
        textbook_notes=None,
        references=references,
        reference_notes=None,
        notes="\n".join(notes_parts) or None,
        detail_url=DETAIL_URL_TEMPLATE.format(rishu_code=rishu_code),
        relative_ref_path=f"detail/{rishu_code}.html",
    )


def parse_all_detail_html(
    *,
    raw_dir: Path = DEFAULT_RAW_DIR,
    parsed_dir: Path = DEFAULT_PARSED_DIR,
    curriculum_json: Path | None = None,
) -> tuple[list[KansaiCourseDetail], ParseReport]:
    detail_dir = raw_dir / "detail"
    if not detail_dir.exists():
        raise FileNotFoundError(f"Detail HTML directory not found: {detail_dir}")

    js_path = raw_dir / "syllabus_information.js"
    raw_by_code: dict[str, dict[str, Any]] = {}
    if js_path.exists():
        for rec in extract_js_data(js_path.read_text("utf-8")):
            raw_by_code[str(rec.get("rishu_code") or "").strip()] = rec

    curr_by_code: dict[str, dict[str, Any]] = {}
    curr_by_norm_name: dict[str, dict[str, Any]] = {}
    cpath = curriculum_json or (parsed_dir / "curriculum" / "curriculum_subjects.json")
    if cpath.exists():
        for item in json.loads(cpath.read_text("utf-8")):
            curr_by_norm_name[normalize_string(item["name"])] = item
            for mc in item.get("matched_syllabus_codes") or []:
                curr_by_code[str(mc)] = item

    html_files = sorted(detail_dir.glob("*.html"))
    report = ParseReport(total_processed=len(html_files))
    courses: list[KansaiCourseDetail] = []

    for hf in html_files:
        rishu_code = hf.stem
        try:
            raw_meta = raw_by_code.get(rishu_code)
            norm_name = normalize_string(str((raw_meta or {}).get("kamoku_name") or ""))
            curr_entry = curr_by_code.get(rishu_code) or curr_by_norm_name.get(norm_name)
            course = parse_detail_html(
                hf.read_text("utf-8", errors="replace"),
                rishu_code=rishu_code,
                raw_meta=raw_meta,
                curriculum_entry=curr_entry,
            )
            courses.append(course)
            report.success_count += 1
        except Exception as exc:
            report.failure_count += 1
            report.errors.append({"file": str(hf), "error": f"{type(exc).__name__}: {exc}"})

    parsed_dir.mkdir(parents=True, exist_ok=True)
    out_path = parsed_dir / "courses_detail.json"
    out_path.write_text(
        json.dumps([c.model_dump() for c in courses], ensure_ascii=False, indent=2) + "\n",
        "utf-8",
    )
    (parsed_dir / "detail_parse_report.json").write_text(
        report.model_dump_json(indent=2) + "\n",
        "utf-8",
    )
    logger.info("Parsed %d/%d detail HTML files -> %s", report.success_count, report.total_processed, out_path)
    return courses, report


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse Komazawa detail HTML files into courses_detail.json.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--parsed-dir", type=Path, default=DEFAULT_PARSED_DIR)
    parser.add_argument("--curriculum-json", type=Path, default=None)
    args = parser.parse_args()

    _, report = parse_all_detail_html(
        raw_dir=args.raw_dir,
        parsed_dir=args.parsed_dir,
        curriculum_json=args.curriculum_json,
    )
    print(report.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
