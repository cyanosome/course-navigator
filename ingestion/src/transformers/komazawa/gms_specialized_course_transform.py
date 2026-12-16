"""Transform & Source-of-Truth Integrator for Komazawa GMS Specialized Course Nodes ("点").

Integrates 4 parsed sources into canonical specialized course nodes:
  1. Handbook (`07.gms2026book1.pdf`, p.84+) -> institutional rules, req_type, A/B/C, prereqs, programs
  2. Curriculum Tree (`2026_21.pdf`) -> tier, section hierarchy, elective-required group (1-4), DP
  3. Schedule PDF (`2026_schedule_GMS.pdf`) -> 2026 actual offerings (`専門教育`), rishu_code, slots, rooms, student blocks
  4. Syllabus Detail (`courses_detail.json`) -> rich syllabus content, instructors, ◎予/◎抽

Outputs:
  - `ingestion/data/parsed/university/komazawa/2026/gms_specialized_courses_master.json`
  - `experiments/exp04_komazawa_gms_2026/docs/gms_specialized_nodes_integration_report.md`
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from src.transformers.komazawa.title_normalizer import (
    classify_delivery_mode,
    expand_curriculum_range_title,
    normalize_komazawa_title,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
REPO_ROOT = PROJECT_ROOT.parent

DEFAULT_HANDBOOK_JSON = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "handbook" / "gms_handbook_specialized.json"
DEFAULT_CURRICULUM_JSON = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "curriculum" / "gms_pdf_inspection.json"
DEFAULT_SCHEDULE_JSON = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "schedule" / "gms_schedule_inspection.json"
DEFAULT_DETAIL_JSON = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "courses_detail.json"

DEFAULT_MASTER_OUT = PROJECT_ROOT / "data" / "parsed" / "university" / "komazawa" / "2026" / "gms_specialized_courses_master.json"
DEFAULT_REPORT_OUT = REPO_ROOT / "docs" / "reports" / "gms_specialized_nodes_integration_report.md"


def _norm_key(title: str) -> str:
    return normalize_komazawa_title(title)


def _extract_elective_group(section_header: str | None) -> str | None:
    if not section_header:
        return None
    m = re.search(r"選択必修\s*([①②③④1-4])", section_header)
    if not m:
        return None
    return m.group(1).translate(str.maketrans("①②③④", "1234"))


def build_specialized_course_master(
    handbook_json_path: Path = DEFAULT_HANDBOOK_JSON,
    curriculum_json_path: Path = DEFAULT_CURRICULUM_JSON,
    schedule_json_path: Path = DEFAULT_SCHEDULE_JSON,
    detail_json_path: Path = DEFAULT_DETAIL_JSON,
) -> dict[str, Any]:
    """Integrate 4 Komazawa GMS sources into canonical specialized course nodes."""
    handbook_data = json.loads(handbook_json_path.read_text(encoding="utf-8"))
    curriculum_data = json.loads(curriculum_json_path.read_text(encoding="utf-8"))
    schedule_data = json.loads(schedule_json_path.read_text(encoding="utf-8"))
    detail_list = json.loads(detail_json_path.read_text(encoding="utf-8"))

    # 1. Index handbook specialized courses by normalized title
    hb_by_key: dict[str, dict[str, Any]] = {}
    for row in handbook_data.get("specialized_courses", []):
        k = _norm_key(row["subject_name"])
        hb_by_key[k] = row

    # Index course/program affiliations
    prog_by_key: dict[str, list[dict[str, str]]] = defaultdict(list)
    for item in handbook_data.get("course_program_requirements", []):
        k = _norm_key(item["subject_name"])
        prog_by_key[k].append(
            {
                "program_name": item["program_name"],
                "role": item["role"],
                "is_discontinued": bool(item.get("is_discontinued")),
            }
        )

    # Index ineligible old courses by current subject normalized key
    old_by_curr_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in handbook_data.get("ineligible_old_courses", []):
        curr = item.get("current_subject_name", "")
        if curr and curr != "現行科目無し":
            old_by_curr_key[_norm_key(curr)].append(item)

    # 2. Index curriculum tree (`2026_21.pdf`) by normalized title (expanding range titles)
    curr_by_key: dict[str, dict[str, Any]] = {}
    for row in curriculum_data.get("records", []):
        for expanded_k in expand_curriculum_range_title(row["title"]):
            curr_by_key[expanded_k] = row

    # 3. Index schedule (`2026_schedule_GMS.pdf`) `専門教育` rows by normalized title + rishu_code
    sched_major_by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    sched_all_by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in schedule_data.get("timetable_records", []):
        sched_all_by_code[row["rishu_code"]].append(row)
        if row.get("subject_field") == "専門教育":
            sched_major_by_key[_norm_key(row["subject_name"])].append(row)

    assigned_by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in schedule_data.get("student_assigned_records", []):
        assigned_by_code[row["rishu_code"]].append(row)

    # 4. Index `courses_detail.json` by syllabus_id (= rishu_code) and normalized title
    detail_by_code: dict[str, dict[str, Any]] = {}
    detail_by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for d in detail_list:
        sid = str(d.get("syllabus_id", "")).strip()
        if sid:
            detail_by_code[sid] = d
        if d.get("subject_name"):
            detail_by_key[_norm_key(d["subject_name"])].append(d)

    # Universe of specialized course title keys = union of handbook, curriculum, schedule(専門教育)
    all_keys = sorted(set(hb_by_key.keys()) | set(curr_by_key.keys()) | set(sched_major_by_key.keys()))

    nodes: list[dict[str, Any]] = []
    source_combo_counts: Counter[str] = Counter()
    year_conflicts: list[dict[str, Any]] = []
    req_conflicts: list[dict[str, Any]] = []
    handbook_only_unoffered: list[str] = []
    schedule_only_not_in_handbook: list[str] = []

    for k in all_keys:
        hb = hb_by_key.get(k)
        cu = curr_by_key.get(k)
        sc_rows = sched_major_by_key.get(k, [])
        dt_rows = detail_by_key.get(k, [])

        # Also link detail rows via schedule rishu_codes
        sc_codes = sorted({r["rishu_code"] for r in sc_rows})
        dt_by_sc = [detail_by_code[c] for c in sc_codes if c in detail_by_code]
        linked_details = dt_by_sc if dt_by_sc else dt_rows

        sources_present: list[str] = []
        if hb:
            sources_present.append("handbook")
        if cu:
            sources_present.append("curriculum_pdf")
        if sc_rows:
            sources_present.append("schedule_pdf")
        if linked_details:
            sources_present.append("syllabus_detail")
        source_combo_counts["+".join(sources_present)] += 1

        # Canonical title priority: handbook > curriculum > schedule > detail
        canonical_title = (
            hb["subject_name"]
            if hb
            else (cu["title"] if cu else (sc_rows[0]["subject_name"] if sc_rows else linked_details[0]["subject_name"]))
        )

        # Requirement type priority: handbook > curriculum > schedule
        hb_req = hb["req_type"] if hb else None
        cu_req = cu["requirement_type"] if cu else None
        sc_req = sc_rows[0]["parsed_remarks"].get("gm_req_type") if sc_rows else None
        canonical_req_type = hb_req or cu_req or sc_req or "unknown"

        if hb_req and sc_req and hb_req != sc_req:
            req_conflicts.append(
                {
                    "title": canonical_title,
                    "handbook_req": hb_req,
                    "curriculum_req": cu_req,
                    "schedule_req": sc_req,
                }
            )

        # Elective-required group (1-4) from curriculum section or handbook sub-group
        elective_group = _extract_elective_group(cu["section_header"] if cu else None)
        if not elective_group and hb and hb.get("sub_group_raw"):
            sg = hb["sub_group_raw"]
            if sg in ("1", "2", "3", "4", "①", "②", "③", "④"):
                elective_group = sg.translate(str.maketrans("①②③④", "1234"))

        # Eligible years priority: handbook (institutional) vs schedule (2026 offering)
        hb_years = hb["eligible_years"] if hb else []
        sc_years = sorted({y for r in sc_rows for y in r["parsed_remarks"].get("gm_eligible_years", [])})
        cu_year = cu["year"] if cu else None
        canonical_years = hb_years or sc_years or ([cu_year] if cu_year else [])
        if hb_years and sc_years and hb_years != sc_years:
            year_conflicts.append(
                {
                    "title": canonical_title,
                    "handbook_years": hb_years,
                    "schedule_years": sc_years,
                    "curriculum_year": cu_year,
                }
            )

        # Offering sections from schedule
        offerings: list[dict[str, Any]] = []
        by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in sc_rows:
            by_code[r["rishu_code"]].append(r)
        for code, recs in sorted(by_code.items()):
            d = detail_by_code.get(code)
            slots = sorted({rec["slot"] for rec in recs})
            paired = sorted({p for rec in recs for p in rec["parsed_remarks"].get("paired_slots", [])})
            teaching_type = d.get("teaching_type") if d else None
            delivery_mode, is_online_68_capped = classify_delivery_mode(teaching_type)
            offerings.append(
                {
                    "rishu_code": code,
                    "term": recs[0]["parsed_remarks"].get("remark_term") or (d.get("semester") if d else None),
                    "slots": slots,
                    "paired_slots": paired,
                    "instructor": recs[0]["instructor"],
                    "room": recs[0]["room"],
                    "lottery_flag": recs[0]["parsed_remarks"].get("lottery_flag") or teaching_type,
                    "teaching_type": teaching_type,
                    "delivery_mode": delivery_mode,
                    "is_online_68_capped": is_online_68_capped,
                    "is_student_assigned": recs[0]["parsed_remarks"].get("is_student_assigned", False),
                    "student_assigned_groups": [
                        {
                            "group": a.get("student_group"),
                            "ranges": a.get("student_number_ranges", []),
                        }
                        for a in assigned_by_code.get(code, [])
                    ],
                    "has_syllabus": d is not None,
                }
            )

        offered_2026 = len(offerings) > 0
        if hb and not offered_2026:
            handbook_only_unoffered.append(canonical_title)
        if sc_rows and not hb:
            schedule_only_not_in_handbook.append(canonical_title)

        nodes.append(
            {
                "node_id": f"komazawa:gms:specialized:{k}",
                "canonical_title": canonical_title,
                "normalized_key": k,
                "sources_present": sources_present,
                "offered_2026": offered_2026,
                "credits": hb["credits"] if hb and hb["credits"] is not None else (cu["credits"] if cu else None),
                "term_type": hb["term_type"] if hb else None,
                "req_type": canonical_req_type,
                "elective_required_group": elective_group,
                "eligible_years": canonical_years,
                "handbook_eligible_years": hb_years,
                "schedule_eligible_years": sc_years,
                "registration_method": hb["registration_method"] if hb else None,
                "is_star_no_reservation": hb["is_star_no_reservation"] if hb else False,
                "is_twice_weekly": hb["is_twice_weekly"] if hb else any(bool(o["paired_slots"]) for o in offerings),
                "curriculum_tier": cu["tier"] if cu else None,
                "curriculum_section": cu["section_header"] if cu else None,
                "curriculum_recommended_year": cu_year,
                "curriculum_code": cu["curriculum_code"] if cu else None,
                "dp_targets": cu["dp_targets"] if cu else [],
                "explicit_prerequisites": hb["extracted_prerequisites"] if hb else [],
                "ineligible_old_courses": old_by_curr_key.get(k, []),
                "course_programs": prog_by_key.get(k, []),
                "handbook_notes": hb["notes"] if hb else "",
                "has_online_68_capped_offering": any(o["is_online_68_capped"] for o in offerings),
                "offerings_2026": offerings,
            }
        )

    # Check non-specialized schedule rows that also appear in handbook specialized catalog (cross-field overlap)
    non_major_handbook_hits: list[dict[str, Any]] = []
    for k, hb in hb_by_key.items():
        if k in sched_major_by_key:
            continue
        # Search all schedule records
        hits = [
            r for r in schedule_data.get("timetable_records", [])
            if _norm_key(r["subject_name"]) == k
        ]
        if hits:
            non_major_handbook_hits.append(
                {
                    "title": hb["subject_name"],
                    "schedule_fields": sorted({h["subject_field"] for h in hits}),
                    "codes": sorted({h["rishu_code"] for h in hits}),
                }
            )

    summary = {
        "total_specialized_nodes": len(nodes),
        "offered_2026_count": sum(1 for n in nodes if n["offered_2026"]),
        "handbook_only_unoffered_count": len(handbook_only_unoffered),
        "schedule_only_not_in_handbook_count": len(schedule_only_not_in_handbook),
        "source_combo_counts": dict(source_combo_counts),
        "year_conflict_count": len(year_conflicts),
        "req_conflict_count": len(req_conflicts),
        "non_major_handbook_hits_count": len(non_major_handbook_hits),
        "nodes_with_dp_count": sum(1 for n in nodes if n["dp_targets"]),
        "nodes_with_program_count": sum(1 for n in nodes if n["course_programs"]),
        "nodes_with_prereq_count": sum(1 for n in nodes if n["explicit_prerequisites"]),
        "online_68_capped_offering_count": sum(
            1 for n in nodes for o in n["offerings_2026"] if o["is_online_68_capped"]
        ),
        "online_68_capped_node_count": sum(1 for n in nodes if n["has_online_68_capped_offering"]),
    }

    return {
        "summary": summary,
        "handbook_summary": handbook_data.get("summary", {}),
        "conflicts": {
            "year_conflicts": year_conflicts,
            "req_conflicts": req_conflicts,
            "handbook_only_unoffered": handbook_only_unoffered,
            "schedule_only_not_in_handbook": schedule_only_not_in_handbook,
            "non_major_handbook_hits": non_major_handbook_hits,
        },
        "nodes": nodes,
    }


def render_integration_report(master: dict[str, Any]) -> str:
    hs = master["handbook_summary"]
    s = master["summary"]
    c = master["conflicts"]

    lines: list[str] = [
        "# 駒澤大学 GMS 専門教育科目「点（授業ノード）」統合設計 ＆ 履修要項解析レポート",
        "",
        "## 1. `07.gms2026book1.pdf`（p.84以降）の抽出実績",
        f"- **p.86–89 専門教育科目 開設科目一覧**: **{hs.get('specialized_course_rows')} 行**（ユニーク科目名: **{hs.get('unique_specialized_titles')} 科目**）",
        f"  - 要件区分内訳: {hs.get('req_type_counts')}",
        f"  - 履修方法 (`A`/`B`/`C`/`none`) 内訳: {hs.get('registration_method_counts')}",
        f"  - `★`（予約不要科目）: **{hs.get('star_no_reservation_count')} 件** / `週2回開講`: **{hs.get('twice_weekly_count')} 件** / `履修不可科目=有`: **{hs.get('has_ineligible_old_flag_count')} 件**",
        f"  - 注意事項テキストからの明示的前提抽出 (`「...」の単位修得者のみ履修可能`): **{hs.get('explicit_prereq_count')} 件**",
        f"- **p.85 算入先変更表**: **{hs.get('credit_allocation_changes_count')} 件**",
        f"- **p.90 履修不可対象科目・廃講科目一覧**: **{hs.get('ineligible_old_course_rows')} 行**",
        f"- **p.92–95 コース・プログラム指定科目表**: **{hs.get('course_program_item_rows')} 行**",
        f"  - コース/プログラム別内訳: {hs.get('course_program_counts')}",
        "",
        "## 2. 4データソース統合（専門教育科目「点」マスタ）の突合結果",
        f"- **統合専門教育科目ノード総数**: **{s['total_specialized_nodes']} 科目**",
        f"  - 2026年度開講あり（時間割 `専門教育` と一致）: **{s['offered_2026_count']} 科目**",
        f"  - 要項に存在するが2026年度時間割（専門教育）に不在（休講・隔年開講・海外演習等）: **{s['handbook_only_unoffered_count']} 科目**",
        f"  - 時間割 `専門教育` に存在するが要項 p.86–89 に直接不在: **{s['schedule_only_not_in_handbook_count']} 科目**",
        f"  - うち他分野名（`語学`・`教養` 等）で時間割に掲載されている要項科目: **{s['non_major_handbook_hits_count']} 件**",
        f"- **4ソース網羅パターン別件数**:",
    ]
    for combo, cnt in sorted(s["source_combo_counts"].items(), key=lambda x: (-x[1], x[0])):
        lines.append(f"  - `{combo}`: **{cnt} 科目**")

    lines.append(
        f"- **68単位上限対象のオンライン授業 (`teaching_type` に `オンライン（ハイブリッド/オンデマンド）` 含有)**: **{s['online_68_capped_offering_count']} 履修コード / {s['online_68_capped_node_count']} 科目**"
    )

    lines.extend([
        "",
        "### 2-1. ソース間コンフリクト・差分チェック",
        f"- **配当年次の差異（要項 vs 時間割）**: **{s['year_conflict_count']} 件**",
        f"- **要件区分の差異（要項 vs 時間割）**: **{s['req_conflict_count']} 件**",
        "",
    ])
    if c["year_conflicts"]:
        lines.append("#### 配当年次の差異一覧（要項 vs 時間割）")
        for item in c["year_conflicts"][:15]:
            lines.append(
                f"- `{item['title']}`: 要項={item['handbook_years']} vs 時間割={item['schedule_years']} (系統図={item['curriculum_year']})"
            )
        lines.append("")

    if c["req_conflicts"]:
        lines.append("#### 要件区分の差異一覧（要項 vs 時間割）")
        for item in c["req_conflicts"][:15]:
            lines.append(
                f"- `{item['title']}`: 要項={item['handbook_req']} / 系統図={item['curriculum_req']} vs 時間割={item['schedule_req']}"
            )
        lines.append("")

    if c["handbook_only_unoffered"]:
        lines.append(f"#### 要項にあるが 2026 時間割（専門教育）に不在の科目 ({len(c['handbook_only_unoffered'])} 件)")
        for t in c["handbook_only_unoffered"][:20]:
            lines.append(f"- `{t}`")
        if len(c["handbook_only_unoffered"]) > 20:
            lines.append(f"- ... 他 {len(c['handbook_only_unoffered']) - 20} 件")
        lines.append("")

    if c["schedule_only_not_in_handbook"]:
        lines.append(f"#### 時間割（専門教育）にあるが要項 p.86–89 に不在の科目 ({len(c['schedule_only_not_in_handbook'])} 件)")
        for t in c["schedule_only_not_in_handbook"][:20]:
            lines.append(f"- `{t}`")
        lines.append("")

    if c["non_major_handbook_hits"]:
        lines.append("#### 時間割では `専門教育` 以外の分野名で掲載されている要項科目")
        for item in c["non_major_handbook_hits"][:15]:
            lines.append(f"- `{item['title']}` -> 時間割分野={item['schedule_fields']}, codes={item['codes']}")
        lines.append("")

    lines.extend([
        "## 3. 何を「正（Source of Truth）」として統合するか",
        "",
        "| 属性（点の情報） | 正とするデータソース | 統合ルール・理由 |",
        "| :--- | :--- | :--- |",
        "| **科目マスタ名・単位数・開講期区分** | **履修要項 (`07.gms2026book1.pdf`)** | 制度上の公式科目名称・単位数・半期/通年定義。休講科目もマスタ上に保持し `offered_2026=false` で区別。 |",
        "| **必修/選択必修/選択・選択必修①〜④** | **履修要項（主）＋ 履修系統図 (`2026_21.pdf`)（補）** | 要項 p.86–89 を制度上の正とし、選択必修①〜④の細分類（4/4/2/2単位枠）は `2026_21.pdf` のセクション見出しで補完。 |",
        "| **履修方法 (`A`/`B`/`C`/`★`)・明示的前提・廃講重複禁止・コース所属** | **履修要項 (`07.gms2026book1.pdf`)** | 要項のみが保持する公式制度情報（`Oral Communication Ⅰ→Ⅱ→Ⅲ`、4コース＋ACE所属など）。 |",
        "| **カリキュラム階層（基礎1/2・応用・発展）・DP（1〜4）** | **履修系統図 (`2026_21.pdf`)** | 系統図独自のカリキュラム位置づけ。線（推奨順序）解釈の土台となる属性。 |",
        "| **2026年度実開講有無・履修コード (`syllabus_id`)・曜限（ペア含む）・教場・学生番号固定枠** | **授業時間表 (`2026_schedule_GMS.pdf`)** | 2026年度の開講実態と時間割制約は時間割PDFが唯一の正。同一科目名の複数クラス（`rishu_code` 複数）もここにぶら下げる。 |",
        "| **授業概要・到達目標・評価方法・担当教員・`◎予`/`◎抽`** | **シラバス詳細 (`courses_detail.json`)** | `rishu_code`（`syllabus_id`）をキーに時間割オファリングへ結合する。 |",
        "| **配当年次（`eligible_years`）** | **履修要項（制度正）＋ 時間割（開講正）を両方保持** | 原則は要項の配当年次を正としつつ、時間割側の `ＧＭ...` と差異がある場合は `conflicts` に記録し2026実務制限を併記する。 |",
        "",
        "## 4. 「点」確定後に残る次フェーズ（「線」＝履修系統図の解釈に向けて）",
        "1. **履修系統図の「線（推奨順序エッジ）」の構築**: 今回の統合により「点（ノード）」側の制度属性（必修/選択必修①〜④・配当年次・階層・DP・明示的前提）は確定したため、次は `2026_21.pdf` の階層（基礎1→基礎2→応用→発展）＋分野グループ＋科目番号（Ⅰ/Ⅱ/Ⅲ）＋シラバス記述を用いたエッジ生成設計へ進める。",
        "2. **オンライン授業判定フラグ（68単位上限用）**: 要項 p.56 の `#` 記号・ハイブリッド/オンデマンド区分を `courses_detail.json` の授業実施形態テキストから抽出できるかの確認。",
        "3. **要項↔時間割の名寄せ差異の微調整**: もし全角/半角・数字表記（Ⅰ vs 1 など）で未一致が残る場合は正規化辞書を追加する。",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build canonical Komazawa GMS specialized course nodes and integration report.")
    parser.add_argument("--handbook-json", type=Path, default=DEFAULT_HANDBOOK_JSON)
    parser.add_argument("--curriculum-json", type=Path, default=DEFAULT_CURRICULUM_JSON)
    parser.add_argument("--schedule-json", type=Path, default=DEFAULT_SCHEDULE_JSON)
    parser.add_argument("--detail-json", type=Path, default=DEFAULT_DETAIL_JSON)
    parser.add_argument("--master-out", type=Path, default=DEFAULT_MASTER_OUT)
    parser.add_argument("--report-out", type=Path, default=DEFAULT_REPORT_OUT)
    args = parser.parse_args()

    master = build_specialized_course_master(
        handbook_json_path=args.handbook_json,
        curriculum_json_path=args.curriculum_json,
        schedule_json_path=args.schedule_json,
        detail_json_path=args.detail_json,
    )
    args.master_out.parent.mkdir(parents=True, exist_ok=True)
    args.master_out.write_text(json.dumps(master, ensure_ascii=False, indent=2), encoding="utf-8")

    report = render_integration_report(master)
    args.report_out.parent.mkdir(parents=True, exist_ok=True)
    args.report_out.write_text(report, encoding="utf-8")
    print(f"Wrote Master JSON: {args.master_out} ({master['summary']['total_specialized_nodes']} nodes)")
    print(f"Wrote Report: {args.report_out}")


if __name__ == "__main__":
    main()
