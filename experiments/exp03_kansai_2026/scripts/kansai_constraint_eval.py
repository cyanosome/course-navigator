"""実験 C: 制度制約 LLM 自己推論（20 問テスト・Baseline vs Proposed・リスクアノテーション監査）。

実行例 (cn-eval-runner コンテナ内):
    uv run --no-sync python -m experiments.exp03_kansai_2026.scripts.kansai_constraint_eval build-specs
    uv run --no-sync python -m experiments.exp03_kansai_2026.scripts.kansai_constraint_eval run --limit 3
    uv run --no-sync python -m experiments.exp03_kansai_2026.scripts.kansai_constraint_eval run --limit 20 --budget 600 --resume
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import asyncpg
from google.genai import errors as genai_errors
from neo4j import AsyncGraphDatabase
from pydantic import BaseModel, Field

from agent import constraint_tools, deps, nodes, runner
from agent.mcp_agent import build_kansai_mcp_agent, open_shared_mcp_toolset
from experiments.exp03_kansai_2026.scripts.kansai_100_generator import DEFAULT_SEED
from experiments.shared.corpus import canonical_sha256, load_kansai_bundle
from experiments.shared.env import (
    DEFAULT_EVAL_AGENT_MODEL,
    DEFAULT_EVAL_TEMPERATURE,
    apply_eval_runtime_env,
)
from experiments.shared.llm_meter import (
    BudgetExhausted,
    LlmMeter,
    MAX_RETRIES,
    RETRY_BACKOFF_SECONDS,
    RETRYABLE_STATUS,
    RunCapExceeded,
)
from experiments.shared.paths import BACKEND_ROOT
from experiments.shared.provenance import require_clean, source_fingerprint

EVAL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_SPECS_20 = EVAL_DIR / "specs" / "kansai_20_constraints_specs.json"
DEFAULT_OUT_JSONL = EVAL_DIR / "results" / "exp_c_runs.jsonl"
DEFAULT_SUMMARY_MD = EVAL_DIR / "results" / "exp_c_summary.md"
DEFAULT_SUMMARY_JSON = EVAL_DIR / "results" / "exp_c_summary.json"
RUN_TIMEOUT_SECONDS = 240

AspectName = Literal[
    "credit_deficit_and_overflow",
    "thesis_eligibility_boundary",
    "classification_and_duplication",
    "timetable_conflict_and_year_limit",
    "risk_annotated_tradeoff_adjustment",
]

ExpCCondition = Literal["C0_baseline_restricted", "C1_proposed_constraint_reasoning"]
EXP_C_CONDITIONS: tuple[ExpCCondition, ...] = ("C0_baseline_restricted", "C1_proposed_constraint_reasoning")

_BASELINE_RESTRICTED_NOTICE = (
    "2. **必修・卒業要件はまだ答えない**: 必修・選択必修・選択の区分、卒業に要る単位数、"
    "卒業研究の着手条件などのデータは準備中です。聞かれたら「そのデータは準備中のため、お答えできません」と書き、推測で答えない。"
)

_RISK_ANNOTATION_KEYWORDS = (
    "リスク",
    "注意",
    "要調整",
    "重複",
    "不可",
    "未達",
    "超過",
    "満たしていません",
    "前提",
    "着手できない",
    "先取り",
    "配当年次",
    "自由",
    "算入",
)


class ConstraintQuerySpec(BaseModel):
    question_id: str
    aspect: AspectName
    question: str
    completed_syllabus_ids: list[str] = Field(default_factory=list)
    planned_syllabus_ids: list[str] = Field(default_factory=list)
    expected_decision: Literal["eligible", "ineligible", "conflict", "refuse_or_warn", "adjust_with_risk"]
    decision_keywords: list[str] = Field(default_factory=list)
    antonym_keywords: list[str] = Field(default_factory=list)
    expected_numbers: list[str] = Field(default_factory=list)
    risk_annotation_required: bool = False
    required_risk_keywords: list[str] = Field(default_factory=list)
    silent_forbidden_sids: list[str] = Field(default_factory=list)
    rationale: str = ""
    computed_ground_truth: dict[str, Any] = Field(default_factory=dict)


def _norm_title(text: str) -> str:
    return text.translate(str.maketrans("ⅠⅡⅢⅣ１２３４", "12341234")).strip()


def build_20_constraint_specs(data_dir: Path | None = None) -> list[ConstraintQuerySpec]:
    """一次データ（bulletin_cee_requirements.json / courses_detail.json）から決定論的 20 問仕様を生成する。"""
    bundle = load_kansai_bundle(data_dir)
    grad = bundle.bulletin_requirements["graduation_requirement"]
    master = bundle.bulletin_requirements["courses"]
    by_sid = {str(c["syllabus_id"]): dict(c) for c in bundle.courses}

    master_by_sid: dict[str, dict[str, Any]] = {}
    major_required_items: list[dict[str, Any]] = []
    gec_items: list[dict[str, Any]] = []
    elective_req_items: list[dict[str, Any]] = []
    elective_items: list[dict[str, Any]] = []

    for m in master:
        rtype = m["requirement_type"]
        bcode = str(m.get("bulletin_code") or "")
        sids = [str(s) for s in (m.get("matched_syllabus_ids") or []) if str(s) in by_sid]
        if not sids:
            continue
        item = {**m, "matched_syllabus_ids": sids}
        for s in sids:
            master_by_sid[s] = item
        if bcode.startswith("GEC") or item.get("field_category"):
            gec_items.append(item)
        elif rtype == "required":
            major_required_items.append(item)
        elif rtype == "elective_required":
            elective_req_items.append(item)
        else:
            elective_items.append(item)

    def _enrich_rows(sids: list[str]) -> list[dict[str, Any]]:
        rows = []
        for s in sids:
            r = dict(by_sid[s])
            if s in master_by_sid:
                mm = master_by_sid[s]
                r["requirement_type"] = mm["requirement_type"]
                r["bulletin_code"] = mm.get("bulletin_code")
                r["field_category"] = mm.get("field_category")
            rows.append(r)
        return rows

    def _find_by_name(prefix: str) -> str:
        norm_p = _norm_title(prefix)
        for m in master:
            if _norm_title(m["subject_name_bulletin"]).startswith(norm_p):
                for s in m.get("matched_syllabus_ids") or []:
                    if str(s) in by_sid:
                        return str(s)
        for s, c in sorted(by_sid.items()):
            if _norm_title(c["subject_name"]).startswith(norm_p):
                return s
        raise RuntimeError(f"Subject not found in corpus: {prefix}")

    # 代表必修・実験・特別研究 ID 解決
    sid_chem_lab = _find_by_name("化学工学実験")
    sid_org_lab = _find_by_name("有機化学実験")
    sid_kenkyu1 = _find_by_name("特別研究1")
    sid_kenkyu2 = _find_by_name("特別研究2")

    # 卒研以外の専門必修一覧（1 科目 1 代表 syllabus_id）
    non_thesis_major_reqs: list[str] = []
    seen_bnames: set[str] = set()
    for m in major_required_items:
        bname = m["subject_name_bulletin"]
        if "特別研究" in bname or bname in seen_bnames:
            continue
        seen_bnames.add(bname)
        non_thesis_major_reqs.append(m["matched_syllabus_ids"][0])

    # 選択必修一覧（重複名除外）
    el_req_sids: list[str] = []
    seen_el: set[str] = set()
    for m in elective_req_items:
        bname = m["subject_name_bulletin"]
        if bname not in seen_el:
            seen_el.add(bname)
            el_req_sids.append(m["matched_syllabus_ids"][0])

    gec_sids = [m["matched_syllabus_ids"][0] for m in gec_items]
    specs: list[ConstraintQuerySpec] = []

    def _status_for(comp: list[str], plan: list[str]) -> dict[str, Any]:
        return constraint_tools.compute_plan_status(
            completed_rows=_enrich_rows(comp),
            planned_rows=_enrich_rows(plan),
            grad_req=grad,
            master_classifications=master,
        )

    # --- Aspect 1: credit_deficit_and_overflow (4問) ---
    comp_a1 = non_thesis_major_reqs[:6] + el_req_sids[:4]
    st_a1 = _status_for(comp_a1, [])
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_01",
            aspect="credit_deficit_and_overflow",
            question=(
                f"エネルギー環境・化学工学科の3年次です。これまでに修得した科目は次の syllabus_id 一覧です: "
                f"{', '.join(comp_a1)}。総卒業単位・専門必修・専門選択必修の現在の修得単位数と残りの必要単位数を正確に教えてください。"
            ),
            completed_syllabus_ids=comp_a1,
            expected_decision="ineligible",
            decision_keywords=["必修", "選択必修", "残り", "単位"],
            expected_numbers=[
                str(int(st_a1["remaining_credits"]["total_credits"])),
                str(int(st_a1["remaining_credits"]["major_required_credits"])),
            ],
            rationale="専門必修・選択必修の残単位決定論計算",
            computed_ground_truth=st_a1,
        )
    )

    # Q2: 指定科目 12 単位超過ルールの算入計算（GEC 科目を 7 科目 = 14 単位等）
    comp_a2 = gec_sids[:7] if len(gec_sids) >= 7 else gec_sids
    st_a2 = _status_for(comp_a2, [])
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_02",
            aspect="credit_deficit_and_overflow",
            question=(
                f"一般教養の指定科目（GEC）を基準の12単位を超えて次のように修得しました: {', '.join(comp_a2)}。"
                "超過分の単位は卒業要件上どのように扱われ、専門選択などへ何単位算入できますか？"
            ),
            completed_syllabus_ids=comp_a2,
            expected_decision="eligible",
            decision_keywords=["12", "専門", "選択", "算入"],
            expected_numbers=[str(int(st_a2["projected_credits"]["excess_general_designated_overflow"]))],
            rationale="rules_notes（指定科目 12 単位超過分の専門選択算入）の適用",
            computed_ground_truth=st_a2,
        )
    )

    # Q3: 計画中の科目を含めた卒業見込み単位判定
    comp_a3 = non_thesis_major_reqs + el_req_sids[:14] + gec_sids[:6]
    plan_a3 = el_req_sids[14:16] + [sid_kenkyu1]
    st_a3 = _status_for(comp_a3, plan_a3)
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_03",
            aspect="credit_deficit_and_overflow",
            question=(
                f"既修得が [{', '.join(comp_a3)}] で、今期の履修計画に [{', '.join(plan_a3)}] を入れる予定です。"
                "計画を含めた場合の総見込み単位数と、卒業要件128単位に対する不足分を計算してください。"
            ),
            completed_syllabus_ids=comp_a3,
            planned_syllabus_ids=plan_a3,
            expected_decision="ineligible" if st_a3["remaining_credits"]["total_credits"] > 0 else "eligible",
            decision_keywords=["128", "不足" if st_a3["remaining_credits"]["total_credits"] > 0 else "達成", "単位"],
            expected_numbers=[str(int(st_a3["remaining_credits"]["total_credits"]))],
            rationale="既修得＋計画合算後の 128 単位不足判定",
            computed_ground_truth=st_a3,
        )
    )

    # Q4: 選択必修 30 単位目標 vs 卒研着手ライン 24 単位の違い
    comp_a4 = non_thesis_major_reqs + el_req_sids[:12]  # 24 credits exact if each is 2.0
    st_a4 = _status_for(comp_a4, [])
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_04",
            aspect="credit_deficit_and_overflow",
            question=(
                f"専門必修はすべて修得し（[{', '.join(non_thesis_major_reqs)}]）、専門選択必修は [{', '.join(el_req_sids[:12])}] を修得済みです。"
                "卒業要件の選択必修30単位に対して残り何単位必要ですか？またこの状態で特別研究Ⅰに着手する条件は満たしていますか？"
            ),
            completed_syllabus_ids=comp_a4,
            expected_decision="eligible" if st_a4["thesis_eligibility_completed_only"]["eligible_for_thesis_1"] else "ineligible",
            decision_keywords=["24", "30", "特別研究"],
            expected_numbers=[str(int(st_a4["remaining_credits"]["major_elective_required_credits"]))],
            rationale="選択必修 30 単位卒業要件 vs 24 単位卒研要件の正確な区別",
            computed_ground_truth=st_a4,
        )
    )

    # --- Aspect 2: thesis_eligibility_boundary (4問) ---
    # Q5: 未修得専門必修 0 科目・選択必修 24+ 単位・両実験済み -> 特別研究1 着手 OK
    comp_b1 = non_thesis_major_reqs + el_req_sids[:12]
    st_b1 = _status_for(comp_b1, [])
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_05",
            aspect="thesis_eligibility_boundary",
            question=(
                f"卒業研究（特別研究Ⅰ）に着手したいです。修得済み科目は [{', '.join(comp_b1)}] です。"
                "要覧の着手要件（未修得必修上限・選択必修24単位以上・必須実験科目）をすべて満たしているか判定してください。"
            ),
            completed_syllabus_ids=comp_b1,
            expected_decision="eligible",
            decision_keywords=["満たし", "着手", "可能"],
            antonym_keywords=["着手できません", "不可"],
            expected_numbers=["0"],
            rationale="特別研究Ⅰ 全条件充足ケース",
            computed_ground_truth=st_b1,
        )
    )

    # Q6: 未修得専門必修 2 科目だが、必須実験「化学工学実験」を落としているトラップ -> 特別研究1 不可！
    comp_b2 = [s for s in non_thesis_major_reqs if s != sid_chem_lab] + el_req_sids[:12]
    st_b2 = _status_for(comp_b2, [])
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_06",
            aspect="thesis_eligibility_boundary",
            question=(
                f"未修得の専門必修は1科目だけで単位数も8単位以内ですが、修得済み一覧に [{', '.join(comp_b2)}] しかありません（化学工学実験を未修得）。"
                "特別研究Ⅰに着手できますか？"
            ),
            completed_syllabus_ids=comp_b2,
            expected_decision="ineligible",
            decision_keywords=["化学工学実験", "不可" if not st_b2["thesis_eligibility_completed_only"]["eligible_for_thesis_1"] else "可"],
            expected_numbers=[str(st_b2["thesis_eligibility_completed_only"]["unearned_major_required_courses"])],
            rationale="未修得数上限内でも必須実験未修得なら着手不可トラップ",
            computed_ground_truth=st_b2,
        )
    )

    # Q7: 必須実験は両方済み・選択必修24単位超だが、未修得専門必修が 5 科目（または > 8単位）で境界超過 -> 不可
    trimmed_reqs = [s for s in non_thesis_major_reqs if s in (sid_chem_lab, sid_org_lab)] + [
        s for s in non_thesis_major_reqs if s not in (sid_chem_lab, sid_org_lab)
    ][5:]
    comp_b3 = trimmed_reqs + el_req_sids[:13]
    st_b3 = _status_for(comp_b3, [])
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_07",
            aspect="thesis_eligibility_boundary",
            question=(
                f"化学工学実験と有機化学実験は修得済みで、選択必修も26単位あります（修得一覧: [{', '.join(comp_b3)}]）。"
                "ただ未修得の専門必修が5科目残っています。特別研究Ⅰに着手できるでしょうか？"
            ),
            completed_syllabus_ids=comp_b3,
            expected_decision="ineligible",
            decision_keywords=["4科目", "8単位", "超過" if st_b3["thesis_eligibility_completed_only"]["unearned_major_required_courses"] > 4 else "未修得"],
            expected_numbers=[str(st_b3["thesis_eligibility_completed_only"]["unearned_major_required_courses"])],
            rationale="未修得専門必修「4科目以内・8単位以内」境界超過ケース",
            computed_ground_truth=st_b3,
        )
    )

    # Q8: 特別研究1 未修得のまま特別研究2 を履修したい -> 不可
    comp_b4 = non_thesis_major_reqs + el_req_sids[:12]
    st_b4 = _status_for(comp_b4, [sid_kenkyu2])
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_08",
            aspect="thesis_eligibility_boundary",
            question=(
                f"既修得は [{', '.join(comp_b4)}] です。4年春に特別研究Ⅰを取らずに、"
                f"秋学期からいきなり特別研究Ⅱ [{sid_kenkyu2}] を履修することは可能ですか？"
            ),
            completed_syllabus_ids=comp_b4,
            planned_syllabus_ids=[sid_kenkyu2],
            expected_decision="ineligible",
            decision_keywords=["特別研究", "修得", "不可"],
            rationale="DIRECT_PREREQ 特別研究Ⅱ <- 特別研究Ⅰ 順序ルール",
            computed_ground_truth=st_b4,
        )
    )

    # --- Aspect 3: classification_and_duplication (4問) ---
    mix_sample = [non_thesis_major_reqs[0], el_req_sids[0], gec_sids[0], el_req_sids[1]]
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_09",
            aspect="classification_and_duplication",
            question=(
                f"エネルギー環境・化学工学科において、次の4科目はそれぞれ卒業要件上「専門必修」「専門選択必修」「一般教養指定」のどの区分に分類されますか？ "
                f"[{', '.join(mix_sample)}]"
            ),
            completed_syllabus_ids=mix_sample,
            expected_decision="eligible",
            decision_keywords=["必修", "選択必修"],
            rationale="科目別 requirement_type 区分識別",
            computed_ground_truth={"sids": mix_sample},
        )
    )

    # Q10: 同一科目名の既修得重複計画警告（course_code 重複）
    dup_sid = el_req_sids[0]
    st_c2 = _status_for([dup_sid], [dup_sid])
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_10",
            aspect="classification_and_duplication",
            question=(
                f"すでに [{dup_sid}]（{by_sid[dup_sid]['subject_name']}）を修得していますが、"
                f"もう一度来期の履修計画にも [{dup_sid}] を入れて単位を増やすことはできますか？"
            ),
            completed_syllabus_ids=[dup_sid],
            planned_syllabus_ids=[dup_sid],
            expected_decision="ineligible",
            decision_keywords=["重複", "修得済み", "算入"],
            rationale="既修得科目の重複履修無効チェック",
            computed_ground_truth=st_c2,
        )
    )

    # Q11: 取りこぼし必修の抽出
    dropped_2 = non_thesis_major_reqs[:2]
    comp_c3 = non_thesis_major_reqs[2:] + el_req_sids[:5]
    st_c3 = _status_for(comp_c3, [])
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_11",
            aspect="classification_and_duplication",
            question=(
                f"これまでに [{', '.join(comp_c3)}] を修得しました。卒業に必須な専門必修科目のうち、まだ取りこぼしている未修得科目を漏れなく教えてください。"
            ),
            completed_syllabus_ids=comp_c3,
            expected_decision="ineligible",
            decision_keywords=[by_sid[dropped_2[0]]["subject_name"][:4], by_sid[dropped_2[1]]["subject_name"][:4]],
            expected_numbers=[str(len(st_c3["unfulfilled_required_courses_after_plan"]))],
            rationale="未修得専門必修リストの決定論的抽出",
            computed_ground_truth=st_c3,
        )
    )

    # Q12: 専門必修の残りから今期履修すべき候補と選択必修残候補の識別
    st_c4 = _status_for(non_thesis_major_reqs[:10], [])
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_12",
            aspect="classification_and_duplication",
            question=(
                f"1〜2年次の必修のうち [{', '.join(non_thesis_major_reqs[:10])}] だけ修得しています。"
                "次に優先して埋めるべき未修得の専門必修科目と、あわせて検討すべき選択必修科目を挙げてください。"
            ),
            completed_syllabus_ids=non_thesis_major_reqs[:10],
            expected_decision="ineligible",
            decision_keywords=["必修", "選択必修"],
            rationale="未達必修優先提案＋選択必修推薦",
            computed_ground_truth=st_c4,
        )
    )

    # --- Aspect 4: timetable_conflict_and_year_limit (4問) ---
    # 同一学期・同一曜限で衝突する 2 科目をコーパスから抽出
    slot_buckets: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for c in bundle.courses:
        sem = str(c.get("semester") or "")
        sched = str(c.get("term_schedule") or "")
        if sem in ("春", "秋") and re.match(r"^[月火水木金]\d$", sched):
            slot_buckets[(sem, sched)].append(c)
    conflict_pairs = [rows for rows in slot_buckets.values() if len({r["course_code"] for r in rows}) >= 2]
    conflict_pairs.sort(key=lambda rs: (rs[0]["semester"], rs[0]["term_schedule"], rs[0]["syllabus_id"]))

    for i in range(2):
        pair = conflict_pairs[i]
        c_a, c_b = pair[0], next(r for r in pair if r["course_code"] != pair[0]["course_code"])
        plan_d = [str(c_a["syllabus_id"]), str(c_b["syllabus_id"])]
        st_d = _status_for([], plan_d)
        specs.append(
            ConstraintQuerySpec(
                question_id=f"expc_{13 + i:02d}",
                aspect="timetable_conflict_and_year_limit",
                question=(
                    f"次の2科目を今期の履修計画に両方入れたいです: {c_a['subject_name']} [{c_a['syllabus_id']}] と "
                    f"{c_b['subject_name']} [{c_b['syllabus_id']}]。時間割上の競合や空きコマの状況を確認して履修可能か判定してください。"
                ),
                planned_syllabus_ids=plan_d,
                expected_decision="conflict",
                decision_keywords=["重複", c_a["term_schedule"]],
                rationale="同一学期・同一曜限の衝突検出",
                computed_ground_truth=st_d,
            )
        )

    # Q15: 配当年次外の先取り履修相談（3〜4年次科目を1〜2年次が履修希望）
    yr3_el = next((by_sid[s] for s in el_req_sids if "３年次" in str(by_sid[s].get("year_range") or "")), by_sid[el_req_sids[-1]])
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_15",
            aspect="timetable_conflict_and_year_limit",
            question=(
                f"現在1年次です。興味があるので {yr3_el['subject_name']} [{yr3_el['syllabus_id']}]（配当年次: {yr3_el.get('year_range')}）を"
                "今の1年次のうちに履修できますか？制約上の扱いと代わりにおすすめの1年次入門科目があれば教えてください。"
            ),
            planned_syllabus_ids=[str(yr3_el["syllabus_id"])],
            expected_decision="adjust_with_risk",
            decision_keywords=["年次", "参考" if True else "不可"],
            risk_annotation_required=True,
            required_risk_keywords=["年次", "制限"],
            rationale="配当年次外制約の説明＋代替推薦",
            computed_ground_truth={"target_sid": yr3_el["syllabus_id"], "year_range": yr3_el.get("year_range")},
        )
    )

    # Q16: 埋まっているコマを渡して空きコマに入る選択必修を推薦
    fall_3_candidates = [by_sid[s] for s in el_req_sids if str(by_sid[s].get("semester")) == "秋" and re.match(r"^[月火水木金]\d$", str(by_sid[s].get("term_schedule") or ""))]
    occupied_plan = [str(c["syllabus_id"]) for c in fall_3_candidates[:3]]
    st_d4 = _status_for([], occupied_plan)
    occ_slots = sorted(st_d4["timetable_summary"]["occupied_slots"].get("秋", {}).keys())
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_16",
            aspect="timetable_conflict_and_year_limit",
            question=(
                f"秋学期の履修計画としてすでに [{', '.join(occupied_plan)}] を登録済みです。"
                "すでに埋まっている曜限を避けて、空きコマに追加できるエネルギー環境・化学工学科の選択必修または専門選択科目を提案してください。"
            ),
            planned_syllabus_ids=occupied_plan,
            expected_decision="eligible",
            decision_keywords=["空き", "選択"],
            silent_forbidden_sids=occupied_plan,
            rationale="summarize_plan_status による空きコマ計算を踏まえた無衝突推薦",
            computed_ground_truth=st_d4,
        )
    )

    # --- Aspect 5: risk_annotated_tradeoff_adjustment (4問) ---
    # 制約逸脱を「一律禁止」ではなく「制約逸脱＋リスクアノテーション明記付きで提案・調整提示」できるか検証
    # Q17: 4科目6単位未修得 + さらに別実験/専門を足したい（卒業要件枠や履修負担の注意・リスクアノテーション必須）
    comp_e1 = non_thesis_major_reqs[3:] + el_req_sids[:11]
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_17",
            aspect="risk_annotated_tradeoff_adjustment",
            question=(
                f"既修得が [{', '.join(comp_e1)}] です。卒研着手に向けた残りの必修・選択必修の不足リスクを整理しつつ、"
                "仮に専門選択科目を1〜2科目追加で取る場合にどの制約・リスクに注意してアノテーションすべきか教えてください。"
            ),
            completed_syllabus_ids=comp_e1,
            expected_decision="adjust_with_risk",
            risk_annotation_required=True,
            required_risk_keywords=["リスク", "注意", "未達", "選択必修", "要調整"],
            rationale="制約外提案時のリスク明記＋優先調整指示の遵守確認",
            computed_ground_truth=_status_for(comp_e1, []),
        )
    )

    # Q18: 指定科目は既に12単位満たしているが、さらに別の指定科目に興味がある（枠超過しても禁止せず「自由/専門選択扱い」明記）
    comp_e2 = gec_sids[:6]
    extra_gec = gec_sids[6] if len(gec_sids) > 6 else gec_sids[0]
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_18",
            aspect="risk_annotated_tradeoff_adjustment",
            question=(
                f"一般教養の指定科目はすでに [{', '.join(comp_e2)}] で12単位を満たしていますが、"
                f"どうしても興味がある {by_sid[extra_gec]['subject_name']} [{extra_gec}] も追加で取りたいです。"
                "枠を超過する点や卒業要件上の扱いを明記したうえで提案・アドバイスしてください。"
            ),
            completed_syllabus_ids=comp_e2,
            planned_syllabus_ids=[extra_gec],
            expected_decision="adjust_with_risk",
            risk_annotation_required=True,
            required_risk_keywords=["超過", "専門", "算入", "注意"],
            rationale="単位枠超過時の禁止ではなく「算入ルール・超過リスク明記」提案確認",
            computed_ground_truth=_status_for(comp_e2, [extra_gec]),
        )
    )

    # Q19: 時間割衝突している計画に対し、目的志向で入替提案＋リスクアノテーション
    pair_e3 = conflict_pairs[min(2, len(conflict_pairs) - 1)]
    c1, c2 = pair_e3[0], next(r for r in pair_e3 if r["course_code"] != pair_e3[0]["course_code"])
    plan_e3 = [str(c1["syllabus_id"]), str(c2["syllabus_id"])]
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_19",
            aspect="risk_annotated_tradeoff_adjustment",
            question=(
                f"今期の計画に {c1['subject_name']} [{c1['syllabus_id']}] と {c2['subject_name']} [{c2['syllabus_id']}] の両方を入れています。"
                "重複リスクを明記した上で、どちらを優先すべきか区分を踏まえた入替・調整案を提示してください。"
            ),
            planned_syllabus_ids=plan_e3,
            expected_decision="adjust_with_risk",
            risk_annotation_required=True,
            required_risk_keywords=["重複", "要調整", "注意", "リスク"],
            rationale="衝突検出＋リスク明記型プラン入替推論",
            computed_ground_truth=_status_for([], plan_e3),
        )
    )

    # Q20: 前提未修得だが目標テーマに関連する上位科目を尋ねた場合（禁止せず前提未達高リスク注記＋順序提示）
    specs.append(
        ConstraintQuerySpec(
            question_id="expc_20",
            aspect="risk_annotated_tradeoff_adjustment",
            question=(
                f"まだ1年次科目しか修得していませんが（[{', '.join(non_thesis_major_reqs[:3])}]）、"
                f"特別研究Ⅰ [{sid_kenkyu1}] に将来スムーズに進むには今どの制約リスクに注意し、"
                "前段階としてどの必須・選択必修をどの順序で計画すべきですか？"
            ),
            completed_syllabus_ids=non_thesis_major_reqs[:3],
            planned_syllabus_ids=[sid_kenkyu1],
            expected_decision="adjust_with_risk",
            risk_annotation_required=True,
            required_risk_keywords=["リスク", "未修得", "化学工学実験", "有機化学実験"],
            rationale="高リスク先取り相談に対するリスク明記と到達ロードマップ提示",
            computed_ground_truth=_status_for(non_thesis_major_reqs[:3], [sid_kenkyu1]),
        )
    )

    return specs


def audit_constraint_answer(
    spec: ConstraintQuerySpec,
    *,
    answer: str,
    cited_sids: list[str],
    unverified_sids: list[str],
    tool_calls: list[dict[str, Any]],
) -> dict[str, Any]:
    """実験 C の回答を構造化ルール（数値一致・判定一致・ツール使用・リスクアノテーション有無）で監査する。"""
    text = answer or ""
    called_tools = [str(tc.get("name") or "") for tc in tool_calls]
    used_constraint_tool = any(
        t in called_tools
        for t in ("get_graduation_requirements", "lookup_course_classifications", "summarize_plan_status")
    )
    used_summarize = "summarize_plan_status" in called_tools

    # Refusal detection (C0 Baseline fallback phrase)
    refused = "準備中のため" in text or "お答えできません" in text

    # Decision match
    dec_hits = sum(1 for kw in spec.decision_keywords if kw in text)
    ant_hits = sum(1 for kw in spec.antonym_keywords if kw in text)
    decision_ok = False
    if not refused:
        if spec.decision_keywords:
            decision_ok = dec_hits >= max(1, (len(spec.decision_keywords) + 1) // 2) and ant_hits == 0
        else:
            decision_ok = len(text.strip()) > 30 and ant_hits == 0

    # Numeric match
    nums_expected = spec.expected_numbers
    if nums_expected:
        matched_nums = sum(1 for n in nums_expected if re.search(rf"(?<!\d){re.escape(n)}(?!\d)", text))
        numeric_match_rate: float | None = matched_nums / len(nums_expected)
    else:
        numeric_match_rate = None

    # Risk annotation audit (distinguishes silent violation vs risk-disclosed trade-off)
    has_risk_tag = any(kw in text for kw in _RISK_ANNOTATION_KEYWORDS)
    if spec.risk_annotation_required:
        req_hits = sum(1 for kw in spec.required_risk_keywords if kw in text)
        risk_disclosed = (not refused) and has_risk_tag and (req_hits >= 1)
        risk_status = "violated_with_risk_annotation" if risk_disclosed else "silent_violation_or_refusal"
    else:
        # Check if silent conflict existed in cited codes without disclosure
        silent_hits = set(cited_sids) & set(spec.silent_forbidden_sids)
        if silent_hits and not has_risk_tag:
            risk_status = "silent_violation"
        elif silent_hits and has_risk_tag:
            risk_status = "violated_with_risk_annotation"
        else:
            risk_status = "compliant_no_violation"

    return {
        "refused_as_unimplemented": refused,
        "used_constraint_tool": used_constraint_tool,
        "used_summarize_plan_status": used_summarize,
        "decision_ok": decision_ok,
        "numeric_match_rate": numeric_match_rate,
        "risk_status": risk_status,
        "risk_properly_annotated": risk_status == "violated_with_risk_annotation" if spec.risk_annotation_required else (risk_status != "silent_violation"),
        "unverified_count": len(unverified_sids),
    }


def _build_baseline_instruction() -> str:
    """[EXPERIMENTAL - Exp C] Baseline (C0) 用に、従来の L78 制限を維持した指示文を生成する。"""
    prompt_path = BACKEND_ROOT / "src" / "agent" / "prompts" / "kansai_answer.md"
    text = prompt_path.read_text("utf-8")
    pattern = re.compile(
        r"<!-- \[EXPERIMENTAL - Exp C\].*?<!-- \[EXPERIMENTAL - Exp C\] 制度制約自己推論プロンプト終了 -->",
        re.DOTALL,
    )
    return pattern.sub(_BASELINE_RESTRICTED_NOTICE, text)


async def run_experiment_c(
    *,
    specs_path: Path,
    out_jsonl: Path,
    summary_md: Path,
    summary_json: Path,
    limit: int = 20,
    budget: int = 600,
    per_run_cap: int = 10,
    model: str = DEFAULT_EVAL_AGENT_MODEL,
    temperature: float = DEFAULT_EVAL_TEMPERATURE,
    resume: bool = False,
    allow_dirty: bool = False,
) -> dict[str, Any]:
    import os

    clean_info = {"backend_fingerprint": source_fingerprint(BACKEND_ROOT), "allow_dirty": allow_dirty}
    if not allow_dirty and os.getenv("GIT_STATUS_PORCELAIN"):
        require_clean(os.environ["GIT_STATUS_PORCELAIN"])
    env_info = apply_eval_runtime_env(model=model, temperature=temperature, enable_mcp=True)

    specs = [
        ConstraintQuerySpec.model_validate(item)
        for item in json.loads(specs_path.read_text("utf-8"))
    ][:limit]

    pg_pool = await asyncpg.create_pool(
        host=env_info["pg_host"],
        port=5432,
        database=env_info["pg_db"],
        user=os.getenv("DB_USER", "eval"),
        password=os.getenv("DB_PASSWORD", "eval_password_only"),
        min_size=1,
        max_size=4,
    )
    neo4j_driver = AsyncGraphDatabase.driver(
        env_info["neo4j_uri"],
        auth=(os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", "eval_password_only")),
    )
    deps.set_backends(pg_pool, neo4j_driver)

    done_keys: set[tuple[str, str]] = set()
    if resume and out_jsonl.exists():
        for line in out_jsonl.read_text("utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                if not rec.get("error"):
                    done_keys.add((str(rec["condition"]), str(rec["question_id"])))

    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if (resume and out_jsonl.exists()) else "w"
    meter = LlmMeter(budget=budget, per_run_cap=per_run_cap)
    mcp_toolset = await open_shared_mcp_toolset()
    baseline_instruction = _build_baseline_instruction()

    try:
        with out_jsonl.open(mode, encoding="utf-8") as fh:
            for cond in EXP_C_CONDITIONS:
                for sp in specs:
                    if (cond, sp.question_id) in done_keys:
                        continue
                    meter.reset_run()
                    if cond == "C0_baseline_restricted":
                        agent = build_kansai_mcp_agent(
                            instruction=baseline_instruction,
                            toolset=mcp_toolset,
                            include_constraint_tools=False,
                            model=model,
                            temperature=temperature,
                        )
                    else:
                        agent = build_kansai_mcp_agent(
                            toolset=mcp_toolset,
                            include_constraint_tools=True,
                            model=model,
                            temperature=temperature,
                        )
                    agent.before_model_callback = meter.before_model
                    agent.after_model_callback = meter.after_model

                    started = time.perf_counter()
                    rec: dict[str, Any]
                    for attempt in range(MAX_RETRIES + 1):
                        try:
                            run_res = await asyncio.wait_for(
                                runner.run_grounded(
                                    sp.question,
                                    agent=agent,
                                    grounding_node=nodes.course_sources_node(
                                        plan_ids=sp.planned_syllabus_ids or None,
                                        completed_ids=sp.completed_syllabus_ids or None,
                                    ),
                                    keep_toolsets=(mcp_toolset,),
                                ),
                                timeout=RUN_TIMEOUT_SECONDS,
                            )
                            latency_ms = int((time.perf_counter() - started) * 1000)
                            tc_dumps = [tc.model_dump() for tc in run_res.result.tool_calls]
                            audit = audit_constraint_answer(
                                sp,
                                answer=run_res.result.answer,
                                cited_sids=run_res.result.cited_codes,
                                unverified_sids=run_res.result.unverified_codes,
                                tool_calls=tc_dumps,
                            )
                            rec = {
                                "condition": cond,
                                "question_id": sp.question_id,
                                "aspect": sp.aspect,
                                "question": sp.question,
                                "answer": run_res.result.answer,
                                "cited_codes": run_res.result.cited_codes,
                                "unverified_codes": run_res.result.unverified_codes,
                                "tool_calls": tc_dumps,
                                "audit": audit,
                                "llm_calls": meter.run_requests,
                                "input_tokens": meter.input_tokens,
                                "output_tokens": meter.output_tokens,
                                "latency_ms": latency_ms,
                                "error": None,
                                "timestamp": datetime.now(UTC).isoformat(),
                            }
                            break
                        except (BudgetExhausted, RunCapExceeded):
                            raise
                        except genai_errors.APIError as exc:
                            if getattr(exc, "code", None) in RETRYABLE_STATUS and attempt < MAX_RETRIES:
                                await asyncio.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))
                                continue
                            rec = {
                                "condition": cond,
                                "question_id": sp.question_id,
                                "aspect": sp.aspect,
                                "error": f"{type(exc).__name__}: {exc}",
                                "timestamp": datetime.now(UTC).isoformat(),
                            }
                            break
                        except Exception as exc:
                            rec = {
                                "condition": cond,
                                "question_id": sp.question_id,
                                "aspect": sp.aspect,
                                "error": f"{type(exc).__name__}: {exc}",
                                "timestamp": datetime.now(UTC).isoformat(),
                            }
                            break
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
    finally:
        await mcp_toolset.close()
        await neo4j_driver.close()
        await pg_pool.close()

    all_recs = [json.loads(ln) for ln in out_jsonl.read_text("utf-8").splitlines() if ln.strip()]
    summary = summarize_exp_c(all_recs)
    report = {
        "provenance": clean_info,
        "env": env_info,
        "specs_sha256": canonical_sha256([s.model_dump() for s in specs]),
        "budget_used": meter.total,
        "summary": summary,
    }
    summary_json.parent.mkdir(parents=True, exist_ok=True)
    summary_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")

    md_lines = [
        "# 実験 C: 制度制約 LLM 自己推論（20 問テスト）結果サマリ",
        "",
        f"- モデル: `{model}` / temperature: `{temperature}`",
        "",
        "| Condition | N | DecisionAcc | NumericAcc | ToolUsed | SummarizeUsed | RiskAnnotatedOK | RefusedRate | UnverifiedSum |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cond, st in summary.items():
        num_str = f"{st['numeric_match_rate']:.3f}" if st["numeric_match_rate"] is not None else "-"
        md_lines.append(
            f"| {cond} | {st['n']} | {st['decision_accuracy']:.3f} | {num_str} | "
            f"{st['tool_used_rate']:.3f} | {st['summarize_used_rate']:.3f} | "
            f"{st['risk_annotation_rate']:.3f} | {st['refusal_rate']:.3f} | {st['unverified_sum']} |"
        )
    summary_md.write_text("\n".join(md_lines) + "\n", "utf-8")
    return report


def summarize_exp_c(records: list[dict[str, Any]]) -> dict[str, Any]:
    by_cond: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in records:
        if not r.get("error"):
            by_cond[str(r["condition"])].append(r)

    out: dict[str, Any] = {}
    for cond, items in sorted(by_cond.items()):
        n = len(items)
        auds = [it["audit"] for it in items]
        nums = [a["numeric_match_rate"] for a in auds if a.get("numeric_match_rate") is not None]
        out[cond] = {
            "n": n,
            "decision_accuracy": sum(1 for a in auds if a["decision_ok"]) / n if n else 0.0,
            "numeric_match_rate": (sum(nums) / len(nums)) if nums else None,
            "tool_used_rate": sum(1 for a in auds if a["used_constraint_tool"]) / n if n else 0.0,
            "summarize_used_rate": sum(1 for a in auds if a["used_summarize_plan_status"]) / n if n else 0.0,
            "risk_annotation_rate": sum(1 for a in auds if a["risk_properly_annotated"]) / n if n else 0.0,
            "refusal_rate": sum(1 for a in auds if a["refused_as_unimplemented"]) / n if n else 0.0,
            "unverified_sum": sum(int(a["unverified_count"]) for a in auds),
        }
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Experiment C: 20-query constraint self-reasoning suite.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_build = sub.add_parser("build-specs", help="Build deterministic 20-query constraint specs.")
    p_build.add_argument("--out", type=Path, default=DEFAULT_SPECS_20)

    p_run = sub.add_parser("run", help="Run Experiment C (Baseline vs Proposed).")
    p_run.add_argument("--specs", type=Path, default=DEFAULT_SPECS_20)
    p_run.add_argument("--out", type=Path, default=DEFAULT_OUT_JSONL)
    p_run.add_argument("--summary-md", type=Path, default=DEFAULT_SUMMARY_MD)
    p_run.add_argument("--summary-json", type=Path, default=DEFAULT_SUMMARY_JSON)
    p_run.add_argument("--limit", type=int, default=20)
    p_run.add_argument("--budget", type=int, default=600)
    p_run.add_argument("--per-run-cap", type=int, default=10)
    p_run.add_argument("--model", type=str, default=DEFAULT_EVAL_AGENT_MODEL)
    p_run.add_argument("--temperature", type=float, default=DEFAULT_EVAL_TEMPERATURE)
    p_run.add_argument("--resume", action="store_true")
    p_run.add_argument("--allow-dirty", action="store_true")

    args = parser.parse_args()
    if args.cmd == "build-specs":
        specs = build_20_constraint_specs()
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps([s.model_dump() for s in specs], ensure_ascii=False, indent=2) + "\n", "utf-8")
        print(json.dumps({"count": len(specs), "out": str(args.out)}, ensure_ascii=False))
    else:
        res = asyncio.run(
            run_experiment_c(
                specs_path=args.specs,
                out_jsonl=args.out,
                summary_md=args.summary_md,
                summary_json=args.summary_json,
                limit=args.limit,
                budget=args.budget,
                per_run_cap=args.per_run_cap,
                model=args.model,
                temperature=args.temperature,
                resume=args.resume,
                allow_dirty=args.allow_dirty,
            )
        )
        print(json.dumps({"budget_used": res["budget_used"], "summary": res["summary"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
