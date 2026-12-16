"""NotebookLM 予備実験用データバンドル・代表クエリ抜粋エクスポータ。"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from experiments.shared.corpus import default_data_dir, load_kansai_bundle
from experiments.shared.paths import EXPERIMENTS_ROOT

KANSAI_SUITE_DIR = EXPERIMENTS_ROOT / "exp03_kansai_2026"
DEFAULT_OUT_DIR = KANSAI_SUITE_DIR / "sources" / "notebooklm_bundle"
DEFAULT_SPECS_100 = KANSAI_SUITE_DIR / "specs" / "kansai_100_specs.json"
DEFAULT_SPECS_20 = KANSAI_SUITE_DIR / "specs" / "kansai_20_constraints_specs.json"


def _course_partition(course: dict[str, Any], university_code: str = "kansai") -> str:
    """科目を NotebookLM 向けに読みやすい 3 パートへ分割する。"""
    if university_code == "komazawa":
        name = str(course.get("subject_name") or "")
        if any(k in name for k in ("データ", "プログラミング", "情報", "Web", "コンピュータ", "クラウド", "ソフトウェア", "ICT", "統計")):
            return "part1_info_data_digital"
        if any(k in name for k in ("経済", "経営", "マーケティング", "ビジネス", "法", "政治", "国際", "グローバル", "ガバナンス", "キャリア")):
            return "part2_biz_policy_intl"
        return "part3_media_culture_english"

    depts = set(course.get("department_codes") or [])
    facs = set(course.get("faculties") or [])
    name = str(course.get("subject_name") or "")
    # 環境都市工学部 建築 / 都市システム / エネルギー環境・化学 の主要専門 vs 共通教育
    if "031" in depts or any(k in name for k in ("化学", "反応", "プロセス", "エネルギー", "触媒", "粉体", "熱力学")):
        return "part1_chem_energy_eng"
    if "環" in facs or "化" in facs or any(k in name for k in ("建築", "都市", "構造", "水理", "地盤", "コンクリート", "測量")):
        if "00901" in depts or any(k in name for k in ("スポーツ", "英語", "語", "教養", "スタディ")):
            return "part3_common_lang_other"
        return "part2_arch_urban_env"
    return "part3_common_lang_other"


def _format_instructors(course: dict[str, Any]) -> str:
    insts = course.get("instructors") or []
    names = [str(i.get("name") or "").strip() for i in insts if isinstance(i, dict) and i.get("name")]
    return ", ".join(names) if names else "未定/記載なし"


def _format_course_markdown(course: dict[str, Any]) -> str:
    desc = " ".join(str(course.get("description") or "").split())
    obj = " ".join(str(course.get("objectives") or "").split())
    lines = [
        f"### {course.get('subject_name')} [syllabus_id: {course.get('syllabus_id')} / course_code: {course.get('course_code')}]",
        f"- クラス: {course.get('class_name') or '-'} | 単位: {course.get('credits')} | 年次: {course.get('year_range')} | 学期: {course.get('semester')} | 曜限: {course.get('term_schedule') or '未定/なし'}",
        f"- 学部: {', '.join(course.get('faculties') or [])} | 学科コード: {', '.join(course.get('department_codes') or [])} | 言語: {course.get('language') or '-'} | 担当: {_format_instructors(course)}",
    ]
    if desc:
        lines.append(f"- 授業概要: {desc[:320]}")
    if obj:
        lines.append(f"- 到達目標: {obj[:220]}")
    return "\n".join(lines) + "\n"


def _build_curriculum_and_requirements_md(
    curriculum_graph: dict[str, Any],
    bulletin_req: dict[str, Any],
    data_dir: Path,
) -> str:
    grad = bulletin_req.get("graduation_requirement", {})
    thesis = grad.get("thesis_requirements", {})
    lines = [
        "# 関西大学 環境都市工学部 エネルギー環境・化学工学科 カリキュラム系統図・卒業要件 (2026)",
        "",
        "## 1. 卒業要件・単位基準",
        f"- 要件 ID: `{grad.get('requirement_id')}`",
        f"- 総卒業必要単位数: **{grad.get('total_credits')}** 単位",
        f"  - 共通教養科目等: {grad.get('general_education_credits')} 単位（うち指定科目 {grad.get('general_designated_credits')} 単位）",
        f"  - 外国語科目: {grad.get('foreign_language_credits')} 単位（第1外国語 {grad.get('foreign_lang_first_credits')} + 第2外国語 {grad.get('foreign_lang_second_credits')}）",
        f"  - 専門教育科目合計: {grad.get('major_credits')} 単位（うち専門必修 **{grad.get('major_required_credits')}** 単位、専門選択必修 **{grad.get('major_elective_required_credits')}** 単位）",
        "",
        "### 特別研究（卒業研究）着手要件",
        f"- 未修得必修科目上限: {thesis.get('max_unearned_required_courses')} 科目以内かつ {thesis.get('max_unearned_required_credits')} 単位以内",
        f"- 選択必修修得下限: {thesis.get('min_major_elective_required_credits')} 単位以上",
        f"- 着手前必修科目: {', '.join(thesis.get('mandatory_courses_completed') or [])}",
        f"- 「特別研究Ⅱ」の前提: {thesis.get('prerequisite_course')}",
        f"- 原文注記: {thesis.get('raw_condition_text')}",
        "",
        "### 履修規則メモ",
    ]
    for note in grad.get("rules_notes") or []:
        lines.append(f"- {note}")

    lines.extend(["", "## 2. 要覧登録科目区分（必修 / 選択必修 / 選択）"])
    by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in bulletin_req.get("courses", []):
        by_type[str(item.get("requirement_type", "unknown"))].append(item)
    for rtype in ("required", "elective_required", "elective"):
        items = by_type.get(rtype, [])
        lines.append(f"### {rtype} ({len(items)} 科目)")
        for it in items:
            sids = ", ".join(str(s) for s in (it.get("matched_syllabus_ids") or [])) or "なし"
            lines.append(
                f"- {it.get('subject_name_bulletin')} ({it.get('assigned_year')}年次, {it.get('credits')}単位, field={it.get('field_category')}) -> syllabus_id: [{sids}]"
            )

    lines.extend(["", "## 3. 履修系統図グループと前提関係"])
    groups = {g["group_id"]: g for g in curriculum_graph.get("groups", [])}
    for g in curriculum_graph.get("groups", []):
        members = ", ".join(
            f"{m.get('normalized_name') or m.get('raw_name')}[{m.get('syllabus_id')}]"
            for m in g.get("member_courses", [])
        )
        lines.append(
            f"- **{g['group_id']}** ({g.get('label')}, {g.get('academic_year')}年次): {members or '(グループのみ)'}"
        )
    lines.extend(["", "### グループ間前提エッジ (PREREQUISITE_FOR / CONTRIBUTES_TO)"])
    for e in curriculum_graph.get("edges", []):
        src = groups.get(e["source_group_id"], {}).get("label", e["source_group_id"])
        tgt = groups.get(e["target_group_id"], {}).get("label", e["target_group_id"])
        lines.append(
            f"- `{e['source_group_id']}` ({src}) --[{e.get('edge_type')}]--> `{e['target_group_id']}` ({tgt})"
        )

    mermaid_path = data_dir / "curriculum_extracted.md"
    if mermaid_path.exists():
        lines.extend(["", "## 4. 系統図 Mermaid 原文", "```mermaid", mermaid_path.read_text("utf-8").strip(), "```"])
    return "\n".join(lines) + "\n"


def _build_sample_queries_md(specs_100_path: Path, specs_20_path: Path) -> str:
    lines = [
        "# NotebookLM 予備実験用 代表クエリ抜粋集",
        "",
        "> 目的: GMS フォーラム等で出た「NotebookLM に要覧 PDF・シラバスを入れれば十分では？」という疑問に対し、NotebookLM 単体で誤り・取りこぼしが生じやすい構造的弱点を検証するための代表クエリです。",
        "",
    ]
    if specs_100_path.exists():
        items = json.loads(specs_100_path.read_text("utf-8"))
        by_cat: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in items:
            by_cat[item["category"]].append(item)
        picks: list[dict[str, Any]] = []
        for cat in ("cat1_semantic", "cat2_metadata", "cat3_prereq", "cat4_substitution"):
            picks.extend(by_cat.get(cat, [])[:2])
        lines.append("## 100 問ベンチマークからの代表 8 問")
        for p in picks:
            lines.extend(
                [
                    f"### [{p['question_id']}] ({p['category']})",
                    f"- 質問文: {p['question']}",
                    f"- 注目観点: `year={p.get('target_year')}` / `sem={p.get('target_semester')}` / `sched={p.get('target_term_schedule')}` / `prereqs={p.get('required_prereqs')}` / `forbidden={p.get('forbidden_codes')}`",
                    f"- NotebookLM での比較チェックポイント: {p.get('gt_rationale') or p.get('expected_criteria') or '正確なコース同定・開講属性一致・前提順序・禁止科目除外'}",
                    "",
                ]
            )
    else:
        lines.extend(
            [
                "## 代表チェックテンプレート（100 問生成後に `--refresh-queries` で自動置換可能）",
                "1. **マルチホップ前提探索**: 特別研究Ⅰ・Ⅱへ至る複数年次の系統図前提チェーンの正確な追跡。",
                "2. **シラバス未割当 / 複数クラス分岐の誤認**: 同一科目名の複数 `syllabus_id`・曜限の混同検証。",
                "3. **大量シラバス中での多属性 AND 絞り込み**: 1,029 科目全体からの曜日時限・配当年次・学科の厳密一致。",
                "",
            ]
        )

    if specs_20_path.exists():
        citems = json.loads(specs_20_path.read_text("utf-8"))
        lines.append("## 実験 C（制度制約）からの代表 2 問")
        for c in citems[:2]:
            lines.extend(
                [
                    f"### [{c['question_id']}] ({c.get('aspect', c.get('category'))})",
                    f"- 質問文: {c['question']}",
                    f"- チェックポイント: {c.get('rationale', '')}",
                    "",
                ]
            )
    return "\n".join(lines) + "\n"


def export_notebooklm_bundle(
    data_dir: Path | None = None,
    out_dir: Path = DEFAULT_OUT_DIR,
    specs_100_path: Path = DEFAULT_SPECS_100,
    specs_20_path: Path = DEFAULT_SPECS_20,
) -> dict[str, Any]:
    bundle = load_kansai_bundle(data_dir)
    resolved_dir = data_dir or default_data_dir()
    out_dir.mkdir(parents=True, exist_ok=True)

    univ_code = bundle.curriculum_graph.get("university_code") or ("komazawa" if "駒澤" in str(bundle.curriculum_graph.get("university", "")) else "kansai")
    if univ_code == "komazawa":
        partitions: dict[str, list[dict[str, Any]]] = {
            "part1_info_data_digital": [],
            "part2_biz_policy_intl": [],
            "part3_media_culture_english": [],
        }
        titles = {
            "part1_info_data_digital": "駒澤大学 GMS 2026 専門教育シラバス Part 1（情報・データ・デジタル系）",
            "part2_biz_policy_intl": "駒澤大学 GMS 2026 専門教育シラバス Part 2（ビジネス・経済・法・国際系）",
            "part3_media_culture_english": "駒澤大学 GMS 2026 専門教育シラバス Part 3（メディア・文化・演習・英語系）",
        }
    else:
        partitions = {
            "part1_chem_energy_eng": [],
            "part2_arch_urban_env": [],
            "part3_common_lang_other": [],
        }
        titles = {
            "part1_chem_energy_eng": "関西大学 2026 シラバス集 Part 1（エネルギー環境・化学工学系中心）",
            "part2_arch_urban_env": "関西大学 2026 シラバス集 Part 2（建築・都市システム・環境都市工学系）",
            "part3_common_lang_other": "関西大学 2026 シラバス集 Part 3（共通教養・外国語・スポーツ・その他）",
        }
    for c in bundle.courses:
        partitions[_course_partition(c, univ_code)].append(c)

    counts: dict[str, int] = {}
    written_files: list[str] = []
    for key, rows in partitions.items():
        rows_sorted = sorted(rows, key=lambda r: (str(r.get("course_code", "")), str(r.get("syllabus_id", ""))))
        header = [f"# {titles[key]}", f"収録件数: {len(rows_sorted)} 件", ""]
        body = [_format_course_markdown(r) for r in rows_sorted]
        target = out_dir / f"{univ_code}_syllabi_{key}.md"
        target.write_text("\n".join(header + body), "utf-8")
        counts[key] = len(rows_sorted)
        written_files.append(str(target))

    cur_md = _build_curriculum_and_requirements_md(bundle.curriculum_graph, bundle.bulletin_requirements, resolved_dir)
    cur_path = out_dir / f"{univ_code}_curriculum_and_requirements.md"
    cur_path.write_text(cur_md, "utf-8")
    written_files.append(str(cur_path))

    queries_md = _build_sample_queries_md(specs_100_path, specs_20_path)
    q_path = out_dir / "notebooklm_sample_queries.md"
    q_path.write_text(queries_md, "utf-8")
    written_files.append(str(q_path))

    raw_base = (
        resolved_dir.parents[3] / "raw" / "university" / "kansai" / "2026"
        if len(resolved_dir.parents) > 3
        else Path("ingestion/data/raw/university/kansai/2026")
    )
    manifest_lines = [
        "# NotebookLM 投入ソース一覧",
        "",
        "## 自動生成 Markdown（シラバス 1,029 件＋系統図・要件）",
        *[f"- `{Path(f).name}`" for f in written_files],
        "",
        "## 併せて投入可能な既存一次 PDF（ingestion/data/raw 配下）",
        f"- `{raw_base / 'bulletin' / 'splitted' / 'bulletin_chem_bio_eng.pdf'}`",
        f"- `{raw_base / 'bulletin' / 'splitted' / 'bulletin_env_urban_eng.pdf'}`",
        f"- `{raw_base / 'curriculum' / 'tree_env.pdf'}`",
        "",
        f"合計シラバス収録数: {sum(counts.values())} / {len(bundle.courses)}",
    ]
    manifest_path = out_dir / "notebooklm_sources_manifest.md"
    manifest_path.write_text("\n".join(manifest_lines) + "\n", "utf-8")

    return {"total_courses": len(bundle.courses), "partition_counts": counts, "out_dir": str(out_dir)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Kansai corpus to NotebookLM markdown sources.")
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--specs-100", type=Path, default=DEFAULT_SPECS_100)
    parser.add_argument("--specs-20", type=Path, default=DEFAULT_SPECS_20)
    args = parser.parse_args()
    summary = export_notebooklm_bundle(
        data_dir=args.data_dir,
        out_dir=args.out_dir,
        specs_100_path=args.specs_100,
        specs_20_path=args.specs_20,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
