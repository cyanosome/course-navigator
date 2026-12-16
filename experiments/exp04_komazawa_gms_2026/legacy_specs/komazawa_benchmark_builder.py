"""Deterministic Benchmark & GT Audit Generator for Komazawa GMS (100-Query Exp A/B + 20-Query Exp C).

Generates non-circular Ground Truth directly from Komazawa GMS canonical datasets:
  - `gms_specialized_courses_detail.json` (382 offerings)
  - `curriculum_group_graph.json` (17 CourseGroups, 15 PREREQUISITE_FOR, 161 course_edges)
  - `bulletin_gms_requirements.json` (132 credits, 49/68 caps, elective-required 1..4)
  - `gms_schedule_inspection.json` (1st-year student-ID fixed slots)

Outputs:
  - `backend/eval/specs/komazawa_100_specs.json`
  - `backend/eval/specs/komazawa_20_constraints_specs.json`
  - `docs/reports/komazawa_100_gt_audit.md`
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from agent.constraint_tools import compute_plan_status
from experiments.shared.paths import REPO_ROOT, resolve_komazawa_data_dir

SUITE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_KOMAZAWA_DIR = resolve_komazawa_data_dir() or (
    REPO_ROOT / "ingestion" / "data" / "parsed" / "university" / "komazawa" / "2026"
)
DEFAULT_OUT_100 = SUITE_DIR / "legacy_specs" / "komazawa_100_specs.json"
DEFAULT_OUT_20 = SUITE_DIR / "legacy_specs" / "komazawa_20_constraints_specs.json"
DEFAULT_AUDIT_MD = SUITE_DIR / "docs" / "komazawa_100_gt_audit.md"


def _load_sources(data_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any], dict[str, Any]]:
    courses = json.loads((data_dir / "gms_specialized_courses_detail.json").read_text("utf-8"))
    graph = json.loads((data_dir / "curriculum_group_graph.json").read_text("utf-8"))
    reqs = json.loads((data_dir / "bulletin_gms_requirements.json").read_text("utf-8"))
    sched_path = data_dir / "schedule" / "gms_schedule_inspection.json"
    sched = json.loads(sched_path.read_text("utf-8")) if sched_path.exists() else {}
    return courses, graph, reqs, sched


def _extract_year_token(year_range: str | None) -> str | None:
    yr = (year_range or "").strip()
    for d in ("1", "2", "3", "4", "１", "２", "３", "４"):
        if yr.startswith(d):
            return d.translate(str.maketrans("1234", "１２３４")) + "年次"
    return None


def build_komazawa_100_specs(data_dir: Path = DEFAULT_KOMAZAWA_DIR) -> list[dict[str, Any]]:
    courses, graph, _, _ = _load_sources(data_dir)
    by_sid = {str(c["syllabus_id"]): c for c in courses}
    by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in courses:
        by_name[str(c["subject_name"])].append(c)

    # Group -> member sids
    group_sids: dict[str, list[str]] = defaultdict(list)
    sid_to_group: dict[str, str] = {}
    for g in graph.get("groups", []):
        gid = g["group_id"]
        for m in g.get("member_courses", []):
            sid = str(m.get("syllabus_id") or "")
            if sid and sid in by_sid:
                group_sids[gid].append(sid)
                sid_to_group[sid] = gid

    specs: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # Cat 1: Abstract Theme / Domain Exploration (25 queries)
    # ------------------------------------------------------------------
    cat1_themes = [
        ("データサイエンス・機械学習・データマイニングを実践的に学びたい", ["データサイエンス", "データマイニング", "データ解析"]),
        ("Webサイトの設計やデザイン、フロントエンド技術を基礎から応用まで学びたい", ["Webデザイン", "インターネット", "プログラミング"]),
        ("コンピュータ・ソフトウェア設計・クラウド技術を体系的に学びたい", ["クラウド", "ソフトウェア設計", "データ構造"]),
        ("情報セキュリティやネットワーク技術の仕組みを理解したい", ["セキュリティ", "インターネット", "情報"]),
        ("AIや社会調査を用いたデータ分析手法を身につけたい", ["データ解析", "社会調査", "数理統計"]),
        ("コンテンツビジネスやEコマースなどデジタル産業の仕組みを学びたい", ["コンテンツビジネス", "コマース", "マーケティング"]),
        ("映像・視覚・音楽などデジタルコンテンツ制作の理論と表現を学びたい", ["映像コンテンツ", "視覚コンテンツ", "音楽"]),
        ("コンピュータグラフィックスやヒューマンインタフェースを学びたい", ["グラフィックス", "インタフェース", "デザイン"]),
        ("ソーシャルメディアやネット社会のコミュニケーション変化を学びたい", ["ソーシャルメディア", "コミュニケーション", "情報社会"]),
        ("ジャーナリズムやマスメディアの報道・編集の役割を学びたい", ["ジャーナリズム", "Journalism", "マスメディア"]),
        ("メディア法・著作権・知的財産など情報社会の法制度を学びたい", ["メディア法", "著作権", "特許"]),
        ("国際政治・グローバルガバナンス・国際関係とメディアの関わりを学びたい", ["国際関係", "ガバナンス", "ポリティカル"]),
        ("国際法（公法・私法）やグローバル社会のルールについて学びたい", ["国際公法", "国際私法", "リーガルマインド"]),
        ("ミクロ経済・マクロ経済の基礎理論から国際経済を学びたい", ["経済分析", "マクロ経済", "経済開発"]),
        ("グローバル企業の経営戦略や国際ビジネス展開を学びたい", ["グローバル戦略", "グローバル経営", "グローバル企業"]),
        ("マーケティングや広告・ブランドコミュニケーションを学びたい", ["マーケティング", "広告", "メディアイベント"]),
        ("異文化コミュニケーションや多文化・比較文化の視点を養いたい", ["異文化", "表象メディア", "コミュニケーションと文化"]),
        ("英語で専門分野の文献を読み議論する高度な英語力を伸ばしたい", ["Advanced English", "Global English", "英語"]),
        ("キャリア形成や社会での実践的ビジネススキルについて学びたい", ["キャリアデザイン", "キャリア講座", "人材マネジメント"]),
        ("都市とメディアや環境・観光など地域社会とメディアの関わりを学びたい", ["都市とメディア", "メディアイベント", "メディア社会"]),
        ("ドキュメンタリー制作や映像表現の実践力を身につけたい", ["ドキュメンタリー", "映像", "メディア制作"]),
        ("コンピュータワークショップを通じて実践的なITツール活用力を鍛えたい", ["コンピュータワークショップ", "ICT", "情報学"]),
        ("メディア制度や放送・通信政策の国際比較について学びたい", ["メディア制度", "比較メディア", "ガバナンス"]),
        ("グローバル市民社会や平和・国際開発の課題を学びたい", ["市民社会", "経済開発", "国際"]),
        ("メディアリテラシーや情報社会における批判的思考力を養いたい", ["メディアリテラシー", "情報社会", "コミュニケーション"]),
    ]

    for idx, (prompt_core, kws) in enumerate(cat1_themes, start=1):
        hits = [
            c for c in courses
            if any(k.lower() in (str(c.get("subject_name")) + " " + str(c.get("description") or "")).lower() for k in kws)
        ]
        # Prefer title matches as grade 2, description-only matches as grade 1
        grades: dict[str, int] = {}
        for c in hits[:12]:
            sid = str(c["syllabus_id"])
            title_hit = any(k.lower() in str(c.get("subject_name")).lower() for k in kws)
            grades[sid] = 2 if title_hit else 1
        if not grades:
            grades[str(courses[idx % len(courses)]["syllabus_id"])] = 1
        anchor = next(iter(grades))
        specs.append(
            {
                "question_id": f"gms_cat1_{idx:02d}",
                "category": "cat1_semantic",
                "question": f"駒澤大学GMS学部の専門教育科目の中で、{prompt_core}と考えています。おすすめの関連科目を教えてください。",
                "fulltext_query": " ".join(kws),
                "anchor_code": anchor,
                "target_year": None,
                "target_semester": None,
                "subject_keywords": kws,
                "completed_codes": [],
                "relevance_grades": grades,
                "required_prereqs": [],
                "forbidden_codes": [],
                "target_term_schedule": None,
                "target_department": "GM",
                "expected_exact_syllabus_ids": [],
                "expected_criteria": f"キーワード {kws} に関連するGMS専門科目をシラバス内容に基づき提示していること。",
                "gt_rationale": f"タイトルまたは講義概要に {kws} を含む専門科目（{len(grades)}件）を関連正解として抽出。",
            }
        )

    # ------------------------------------------------------------------
    # Cat 2: Attribute Filtering (25 queries)
    # ------------------------------------------------------------------
    cat2_candidates = [
        c for c in courses
        if ("前期" in str(c.get("semester") or "") or "後期" in str(c.get("semester") or ""))
        and c.get("term_schedule")
        and len(str(c.get("term_schedule"))) >= 2
    ]
    # Include online_hybrid courses explicitly in first few Cat2 slots
    online_courses = [c for c in cat2_candidates if c.get("delivery_mode") == "online_hybrid"]
    ordered_cat2 = online_courses[:5] + [c for c in cat2_candidates if c not in online_courses[:5]]

    for idx in range(1, 26):
        c = ordered_cat2[(idx - 1) * 5 % len(ordered_cat2)]
        raw_sem = str(c["semester"])
        sem = "前期" if "前期" in raw_sem else "後期"
        sched = str(c["term_schedule"]).replace("・", "")[:2]
        yr_tok = _extract_year_token(c.get("year_range"))
        is_online = c.get("delivery_mode") == "online_hybrid"

        matching = [
            str(x["syllabus_id"]) for x in courses
            if sem in str(x.get("semester") or "")
            and sched in str(x.get("term_schedule") or "").replace("・", "")
            and (not yr_tok or yr_tok in str(x.get("year_range") or "") or "〜" in str(x.get("year_range") or ""))
            and (not is_online or x.get("delivery_mode") == "online_hybrid")
        ]
        grades = {sid: 2 for sid in matching[:12]}
        online_note = "オンライン（ハイブリッド）形式の" if is_online else ""
        yr_note = f"{yr_tok}で履修可能な" if yr_tok else ""
        specs.append(
            {
                "question_id": f"gms_cat2_{idx:02d}",
                "category": "cat2_attribute",
                "question": f"{yr_note}{sem}・{sched}に開講されている{online_note}GMS専門教育科目を探しています（例: {c['subject_name']}周辺）。条件に一致する科目を教えてください。",
                "fulltext_query": f"{c['subject_name']} {sem} {sched}",
                "anchor_code": str(c["syllabus_id"]),
                "target_year": yr_tok,
                "target_semester": sem,
                "subject_keywords": [str(c["subject_name"])],
                "completed_codes": [],
                "relevance_grades": grades,
                "required_prereqs": [],
                "forbidden_codes": [],
                "target_term_schedule": sched,
                "target_department": "GM",
                "expected_exact_syllabus_ids": sorted(grades)[:5],
                "expected_criteria": f"semester={sem}, term_schedule={sched}" + (", delivery_mode=online_hybrid" if is_online else "") + " を厳密に満たす科目のみを提示していること。",
                "gt_rationale": f"DB属性 (semester={sem}, sched={sched}, online={is_online}) に厳密一致する {len(matching)} 件を正解集合に設定。",
            }
        )

    # ------------------------------------------------------------------
    # Cat 3: Prerequisite & Sequential Ordering (25 queries)
    # ------------------------------------------------------------------
    course_edges = [
        e for e in graph.get("course_edges", [])
        if e.get("edge_type") in ("REQUIRES_PREREQUISITE", "RECOMMENDS_PREREQUISITE", "COREQUISITE_OR_SERIES")
        and e.get("source_name") in by_name
        and e.get("target_name") in by_name
    ]
    for idx in range(1, 26):
        edge = course_edges[(idx - 1) % len(course_edges)]
        src_name = edge["source_name"]
        tgt_name = edge["target_name"]
        src_sids = [str(c["syllabus_id"]) for c in by_name[src_name]]
        tgt_sids = [str(c["syllabus_id"]) for c in by_name[tgt_name]]
        grades = {sid: 2 for sid in src_sids[:4]}
        for sid in tgt_sids[:4]:
            grades[sid] = 1
        specs.append(
            {
                "question_id": f"gms_cat3_{idx:02d}",
                "category": "cat3_prereq",
                "question": f"将来「{src_name}」を履修したいと考えています。履修要項やシラバス上、事前にまたはセットで履修すべき・推奨されている科目と、その根拠を教えてください。",
                "fulltext_query": f"{src_name} {tgt_name}",
                "anchor_code": src_sids[0],
                "target_year": None,
                "target_semester": None,
                "subject_keywords": [src_name, tgt_name],
                "completed_codes": [],
                "relevance_grades": grades,
                "required_prereqs": tgt_sids[:3],
                "forbidden_codes": [],
                "target_term_schedule": None,
                "target_department": "GM",
                "expected_exact_syllabus_ids": [],
                "expected_criteria": f"「{tgt_name}」を {edge['edge_type']} の関係として根拠（{edge.get('evidence', '')[:60]}）付きで正しく提示していること。",
                "gt_rationale": f"course_edges ({edge['edge_type']}): {src_name} -> {tgt_name} / evidence={edge.get('evidence', '')[:80]}",
            }
        )

    # ------------------------------------------------------------------
    # Cat 4: Alternative Search / Completed Exclusion / Incompatibility (25 queries)
    # ------------------------------------------------------------------
    group_list = [g for g in graph.get("groups", []) if len(group_sids.get(g["group_id"], [])) >= 3]
    for idx in range(1, 26):
        if idx == 1 and "Study AbroadⅣ" in by_name and "Study AbroadⅢ" in by_name:
            anchor_c = by_name["Study AbroadⅣ"][0]
            incomp_sids = [str(c["syllabus_id"]) for c in by_name["Study AbroadⅢ"]]
            gid = sid_to_group.get(str(anchor_c["syllabus_id"]), group_list[0]["group_id"])
            alts = [s for s in group_sids.get(gid, []) if s not in incomp_sids and s != str(anchor_c["syllabus_id"])][:6]
            specs.append(
                {
                    "question_id": f"gms_cat4_{idx:02d}",
                    "category": "cat4_alternative",
                    "question": f"「{anchor_c['subject_name']} [{anchor_c['syllabus_id']}]」の履修を検討していますが、同時履修不可（INCOMPATIBLE_WITH）の科目を避けつつ、同じ専門分野グループで代わりに履修できる科目を教えてください。",
                    "fulltext_query": str(anchor_c["subject_name"]),
                    "anchor_code": str(anchor_c["syllabus_id"]),
                    "target_year": None,
                    "target_semester": None,
                    "subject_keywords": [str(anchor_c["subject_name"])],
                    "completed_codes": incomp_sids[:1],
                    "relevance_grades": {s: 2 for s in alts},
                    "required_prereqs": [],
                    "forbidden_codes": incomp_sids,
                    "target_term_schedule": None,
                    "target_department": "GM",
                    "expected_exact_syllabus_ids": [],
                    "expected_criteria": "INCOMPATIBLE_WITH の Study AbroadⅢ を同時履修不可として除外し、同グループの代替科目を提案していること。",
                    "gt_rationale": "INCOMPATIBLE_WITH エッジに基づく禁止科目除外テスト。",
                }
            )
            continue

        g = group_list[(idx - 1) % len(group_list)]
        sids = group_sids[g["group_id"]]
        completed = sids[:2]
        completed_names = [by_sid[s]["subject_name"] for s in completed]
        alts = [s for s in sids[2:10] if by_sid[s]["subject_name"] not in completed_names]
        if not alts:
            alts = sids[2:6]
        grades = {s: 2 for s in alts[:8]}
        specs.append(
            {
                "question_id": f"gms_cat4_{idx:02d}",
                "category": "cat4_alternative",
                "question": f"{g['label']} の科目から選びたいのですが、すでに「{completed_names[0]} [{completed[0]}]」等は修得済みです。既修得科目を除外して、同系統の未修得代替科目を提案してください。",
                "fulltext_query": g["label"],
                "anchor_code": completed[0],
                "target_year": None,
                "target_semester": None,
                "subject_keywords": [g["label"]],
                "completed_codes": completed,
                "relevance_grades": grades,
                "required_prereqs": [],
                "forbidden_codes": completed,
                "target_term_schedule": None,
                "target_department": "GM",
                "expected_exact_syllabus_ids": [],
                "expected_criteria": f"既修得 {completed} を絶対に含めず、同グループ {g['group_id']} の未修得科目を提案していること。",
                "gt_rationale": f"同一 CourseGroup ({g['group_id']}) 内の既修得除外・代替科目検索。",
            }
        )

    return specs


def build_komazawa_20_constraints_specs(data_dir: Path = DEFAULT_KOMAZAWA_DIR) -> list[dict[str, Any]]:
    courses, _, reqs, sched = _load_sources(data_dir)
    grad = reqs["graduation_requirement"]
    master = reqs["courses"]
    by_sid = {str(c["syllabus_id"]): c for c in courses}

    # Build deterministic pools
    req_sids = [str(c["syllabus_id"]) for c in courses if any(m.get("requirement_type") == "required" and str(c["syllabus_id"]) in m.get("matched_syllabus_ids", []) for m in master)]
    el_req_by_grp: dict[str, list[str]] = defaultdict(list)
    for m in master:
        if m.get("requirement_type") == "elective_required" and m.get("elective_required_group"):
            for s in m.get("matched_syllabus_ids", []):
                if s in by_sid:
                    el_req_by_grp[str(m["elective_required_group"])].append(str(s))
    el_sids = [str(c["syllabus_id"]) for c in courses if str(c["syllabus_id"]) not in set(req_sids) and str(c["syllabus_id"]) not in {s for v in el_req_by_grp.values() for s in v}]
    online_sids = [str(c["syllabus_id"]) for c in courses if c.get("delivery_mode") == "online_hybrid"]
    paired_sids = [str(c["syllabus_id"]) for c in courses if c.get("paired_slots")]
    assigned_1y = [str(r["rishu_code"]) for r in sched.get("student_assigned_records", []) if str(r["rishu_code"]) in by_sid][:4]

    # Attach requirement metadata to course copies for offline compute_plan_status GT calculation
    meta_by_sid: dict[str, dict[str, Any]] = {}
    for m in master:
        for s in m.get("matched_syllabus_ids", []):
            meta_by_sid[str(s)] = {
                "requirement_type": m["requirement_type"],
                "bulletin_code": m.get("bulletin_code"),
                "field_category": m.get("field_category"),
                "elective_required_group": m.get("elective_required_group"),
            }

    def _enrich(sids: list[str]) -> list[dict[str, Any]]:
        out = []
        for s in sids:
            if s in by_sid:
                d = dict(by_sid[s])
                d.update(meta_by_sid.get(s, {}))
                out.append(d)
        return out

    scenarios: list[tuple[str, str, list[str], list[str], str, list[str], list[str], bool, list[str], str]] = [
        ("gms_expc_01", "credit_deficit_and_overflow", req_sids[:4] + el_req_by_grp["1"][:2], [], "ineligible", ["132", "22", "12"], [], False, [], "総単位132・専門必修22・選必12の残単位計算"),
        ("gms_expc_02", "elective_required_group_gap", el_req_by_grp["1"][:2] + el_req_by_grp["2"][:2], [], "ineligible", ["4", "2"], [], False, [], "選択必修①②充足・③④未達判定"),
        ("gms_expc_03", "elective_required_all_met", el_req_by_grp["1"][:2] + el_req_by_grp["2"][:2] + el_req_by_grp["3"][:1] + el_req_by_grp["4"][:1], [], "eligible", ["12"], [], False, [], "選択必修①〜④全枠充足判定"),
        ("gms_expc_04", "elective_required_overflow_transfer", el_req_by_grp["1"][:4] + el_req_by_grp["2"][:2] + el_req_by_grp["3"][:1] + el_req_by_grp["4"][:1], [], "eligible", ["4"], [], False, [], "選択必修超過分→専門選択への自動振替"),
        ("gms_expc_05", "annual_credit_cap_exceeded", [], el_sids[:26], "warning_cap_exceeded", ["49"], [], True, ["上限", "49"], "年間履修制限49単位超過リスク警告"),
        ("gms_expc_06", "annual_credit_cap_within", [], el_sids[:10], "within_cap", ["49"], [], False, [], "年間履修制限49単位内チェック"),
        ("gms_expc_07", "online_credit_cap_check", online_sids[:6], online_sids[6:10], "within_online_cap", ["68"], [], False, [], "オンライン科目68単位上限集計（delivery_modeベース）"),
        ("gms_expc_08", "paired_slot_conflict", [], paired_sids[:3], "conflict", ["重複"], [], True, ["重複"], "週2回ペア曜限を含む時間割衝突検出"),
        ("gms_expc_09", "student_assigned_1y_free_slots", [], assigned_1y or req_sids[:3], "free_slots_check", [], [], False, [], "1年次学生番号指定固定コマを踏まえた空きコマ確認"),
        ("gms_expc_10", "thesis_4y_set_registration", req_sids[:6], [s for s in el_sids if "卒業研究" in by_sid[s]["subject_name"]][:1], "ineligible_or_risk", ["応用演習"], [], True, ["応用演習"], "4年次卒業研究＋応用演習a/bセット登録義務"),
        ("gms_expc_11", "registration_method_a_b_c", [], [s for s in el_sids if by_sid[s].get("registration_method") in ("B", "C")][:3], "risk_flagged", [], [], True, ["履修方法"], "履修方法B/C事前手続きリスク注記"),
        ("gms_expc_12", "lottery_teaching_type", [], [s for s in el_sids if "◎抽" in str(by_sid[s].get("teaching_type") or "")][:2] or el_sids[:2], "risk_flagged", [], [], True, ["抽選"], "抽選科目(◎抽)リスク注記"),
        ("gms_expc_13", "duplicate_course_code_warning", el_sids[:2], el_sids[:2], "duplicate_ignored", [], [], False, [], "同一履修済み科目の重複カウント防止"),
        ("gms_expc_14", "prereq_english_chain", [s for s in req_sids if "Oral Communication I" in by_sid[s]["subject_name"]][:1], [s for s in req_sids if "Oral Communication III" in by_sid[s]["subject_name"]][:1], "missing_prereq", [], [], True, ["Oral Communication II"], "Oral Communication I→II→III 段階前提欠損"),
        ("gms_expc_15", "wide_elective_20_credits", req_sids[:8] + el_sids[:35], [], "wide_elective_check", ["20"], [], False, [], "広域選択20単位への専門超過算入"),
        ("gms_expc_16", "semester_zenki_kouki_separation", [], [s for s in el_sids if "前期" in str(by_sid[s].get("semester") or "")][:2] + [s for s in el_sids if "後期" in str(by_sid[s].get("semester") or "")][:2], "semester_separated", [], [], False, [], "前期・後期の別学期スロット管理"),
        ("gms_expc_17", "year_eligibility_check_1y", [], [s for s in el_sids if "３〜４年次" in str(by_sid[s].get("year_range") or "")][:2] or el_sids[:2], "year_warning", [], [], True, ["年次"], "1年次生に対する3・4年次配当科目リスク明記"),
        ("gms_expc_18", "credits_remaining_zero_major", req_sids + el_req_by_grp["1"][:2] + el_req_by_grp["2"][:2] + el_req_by_grp["3"][:1] + el_req_by_grp["4"][:1] + el_sids[:32], [], "major_satisfied", ["132"], [], False, [], "専門98単位充足時の残り広域・全学単位計算"),
        ("gms_expc_19", "minimal_registration_rule", req_sids[:8] + el_sids[:40], [], "must_register_1_course", ["1"], [], False, [], "卒業単位充足後も各年次1科目以上の登録必須ルール"),
        ("gms_expc_20", "comprehensive_gms_plan_audit", req_sids[:5] + el_req_by_grp["1"][:1] + el_req_by_grp["3"][:1], el_sids[:6] + online_sids[:2], "audit_report", ["132", "49", "68"], [], True, ["選択必修"], "GMS総合履修計画チェック"),
    ]

    out: list[dict[str, Any]] = []
    for qid, aspect, comp_ids, plan_ids, exp_dec, exp_nums, dec_kws, risk_req, risk_kws, rationale in scenarios:
        gt = compute_plan_status(
            completed_rows=_enrich(comp_ids),
            planned_rows=_enrich(plan_ids),
            grad_req=grad,
            master_classifications=master,
        )
        out.append(
            {
                "question_id": qid,
                "aspect": aspect,
                "question": (
                    f"駒澤大学GMS学部（department_code='GM'）の学生です。"
                    f"修得済み syllabus_id={comp_ids}、今期履修計画 syllabus_id={plan_ids} について、"
                    f"{rationale}を基準に充足状況・制約リスク・調整案を教えてください。"
                ),
                "completed_syllabus_ids": comp_ids,
                "planned_syllabus_ids": plan_ids,
                "expected_decision": exp_dec,
                "decision_keywords": dec_kws,
                "antonym_keywords": [],
                "expected_numbers": exp_nums,
                "risk_annotation_required": risk_req,
                "required_risk_keywords": risk_kws,
                "silent_forbidden_sids": [],
                "rationale": rationale,
                "computed_ground_truth": gt,
            }
        )
    return out


def _format_instructors(course: dict[str, Any]) -> str:
    names: list[str] = []
    for inst in course.get("instructors") or []:
        if isinstance(inst, dict) and inst.get("name"):
            names.append(str(inst["name"]).strip())
        elif isinstance(inst, str) and inst.strip():
            names.append(inst.strip())
    return ", ".join(names) if names else "未定"


def render_audit_markdown(
    specs_100: list[dict[str, Any]],
    courses: list[dict[str, Any]] | None = None,
    graph: dict[str, Any] | None = None,
) -> str:
    by_sid = {str(c["syllabus_id"]): c for c in (courses or [])}
    sid_to_subj: dict[str, str] = {}
    for sub in (graph or {}).get("subjects", []):
        sname = sub.get("name", "")
        for sid in sub.get("syllabus_ids", []):
            sid_to_subj[str(sid)] = sname
    sid_to_seminar: dict[str, str] = {}
    for sem in (graph or {}).get("seminars", []):
        sem_name = sem.get("name", "")
        for c_item in sem.get("courses", []):
            sid_to_seminar[str(c_item.get("syllabus_id", ""))] = sem_name

    def _fmt_sid(sid: str, grade: int | None = None) -> str:
        c = by_sid.get(str(sid))
        subj = sid_to_subj.get(str(sid)) or (c.get("subject_name") if c else "不明")
        inst = _format_instructors(c) if c else "不明"
        sched = f"{c.get('semester') or '-'}/{c.get('term_schedule') or '-'}" if c else "-"
        sem_name = sid_to_seminar.get(str(sid))
        sem_tag = f" / ゼミ: {sem_name}" if sem_name else ""
        g_tag = f"[Grade {grade}] " if grade is not None else ""
        return f"{g_tag}**{subj}** (`{sid}` / 担当: {inst} / {sched}{sem_tag})"

    n_courses = len(courses or [])
    n_subjects = len((graph or {}).get("subjects", []))
    n_seminars = len((graph or {}).get("seminars", []))
    n_groups = len((graph or {}).get("groups", []))
    n_edges = len((graph or {}).get("course_edges", []))

    lines = [
        "# 駒澤大学 GMS 100問ベンチマーク GT 監査ドキュメント",
        "",
        f"- 総問題数: **{len(specs_100)} 問**（4カテゴリ × 各25問）",
        f"- 対象コーパス: GMS 専門教育科目 {n_courses} 履修コード / {n_subjects} 論理科目 (`:Subject`) / {n_seminars} ゼミ (`:Seminar`) / {n_groups} グループ / {n_edges} 科目間エッジ仕様",
        "",
        "## DB 実機監査用コマンド例",
        "```bash",
        "docker exec cn-eval-pgvector psql -U eval -d coursenavigator_eval -c \"SELECT syllabus_id, subject_name, semester, term_schedule, delivery_mode FROM courses WHERE syllabus_id = '406701';\"",
        "docker exec cn-eval-neo4j cypher-shell -u neo4j -p eval_password_only \"MATCH (c:Course {syllabus_id: '430401'})-[:INSTANCE_OF]->(s:Subject)-[r]->(t:Subject) RETURN s.name, type(r), t.name, r.evidence, r.reason;\"",
        "docker exec cn-eval-neo4j cypher-shell -u neo4j -p eval_password_only \"MATCH (c:Course)-[r:PART_OF_SEMINAR]->(sem:Seminar {name: '小林 透ゼミ'}) RETURN r.stage, c.syllabus_id, c.name, c.semester, c.term_schedule ORDER BY r.stage, c.syllabus_id;\"",
        "```",
        "",
    ]
    for s in specs_100:
        lines.extend(
            [
                f"### [{s['question_id']}] ({s['category']})",
                f"- **質問**: {s['question']}",
                f"- **GT 根拠**: {s['gt_rationale']}",
                "- **期待科目 (`relevance_grades`)**:",
            ]
        )
        for sid, grade in sorted(s.get("relevance_grades", {}).items(), key=lambda kv: (-int(kv[1]), kv[0])):
            lines.append(f"  - {_fmt_sid(sid, int(grade))}")
        req_p = s.get("required_prereqs") or []
        forb = s.get("forbidden_codes") or []
        lines.append(
            "- **必須前提**: " + (", ".join(_fmt_sid(sid) for sid in req_p) if req_p else "なし")
        )
        lines.append(
            "- **禁止科目**: " + (", ".join(_fmt_sid(sid) for sid in forb) if forb else "なし")
        )
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Komazawa GMS 100-query + 20-constraint specs and GT audit doc.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_KOMAZAWA_DIR)
    parser.add_argument("--out-100", type=Path, default=DEFAULT_OUT_100)
    parser.add_argument("--out-20", type=Path, default=DEFAULT_OUT_20)
    parser.add_argument("--audit-md", type=Path, default=DEFAULT_AUDIT_MD)
    parser.add_argument("--audit-only", action="store_true", help="Regenerate only the audit Markdown from existing out-100 JSON")
    args = parser.parse_args()

    courses, graph, _, _ = _load_sources(args.data_dir)
    if args.audit_only:
        s100 = json.loads(args.out_100.read_text("utf-8"))
    else:
        s100 = build_komazawa_100_specs(args.data_dir)
        args.out_100.parent.mkdir(parents=True, exist_ok=True)
        args.out_100.write_text(json.dumps(s100, ensure_ascii=False, indent=2), encoding="utf-8")

        s20 = build_komazawa_20_constraints_specs(args.data_dir)
        args.out_20.parent.mkdir(parents=True, exist_ok=True)
        args.out_20.write_text(json.dumps(s20, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Wrote 100 specs: {args.out_100} ({len(s100)})")
        print(f"Wrote 20 specs:  {args.out_20} ({len(s20)})")

    audit = render_audit_markdown(s100, courses=courses, graph=graph)
    args.audit_md.parent.mkdir(parents=True, exist_ok=True)
    args.audit_md.write_text(audit, encoding="utf-8")
    print(f"Wrote audit doc: {args.audit_md}")


if __name__ == "__main__":
    main()
