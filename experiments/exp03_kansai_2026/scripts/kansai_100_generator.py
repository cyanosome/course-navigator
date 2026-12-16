"""完全独立未参照・Gemini API による実運用想定 100 問ベンチマーク生成器。

注意:
- 本モジュールは Vector / Fulltext / Cypher Retriever の検索結果を一切参照しない。
- 一次データ（courses_detail.json, curriculum_group_graph.json, bulletin_cee_requirements.json）の
  メタデータ・系統図 DAG・層化スライスのみを入力として Gemini API で質問文を生成し、
  非循環 Ground Truth と併せて eval/specs/kansai_100_specs.json に固定保存する。
"""

from __future__ import annotations

import argparse
import json
import random
import re
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field

from experiments.shared.corpus import DIRECT_PREREQ_RULES, default_data_dir, load_kansai_bundle
from experiments.shared.env import DEFAULT_EVAL_AGENT_MODEL, DEFAULT_EVAL_TEMPERATURE, make_genai_client
from experiments.shared.metrics_base import CategoryName, KansaiQuerySpec, match_semester, match_year

EVAL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_OUT_PATH = EVAL_DIR / "specs" / "kansai_100_specs.json"
DEFAULT_SEED = 20261208
RETRYABLE_STATUS = (429, 503)


class Kansai100QuerySpec(KansaiQuerySpec):
    """100 問ベンチマーク用の拡張仕様（KansaiQuerySpec と上位互換）。"""

    target_term_schedule: str | None = None
    target_department: str | None = None
    expected_exact_syllabus_ids: list[str] = Field(default_factory=list)
    expected_criteria: str = ""
    gt_rationale: str = ""
    seed_context_summary: dict[str, Any] = Field(default_factory=dict)
    generator_model: str = ""
    generated_at: str = ""


class _GeneratedPromptItem(BaseModel):
    seed_id: str
    question: str
    subject_keywords: list[str] = Field(default_factory=list)
    grade2_codes: list[str] = Field(default_factory=list)
    grade1_codes: list[str] = Field(default_factory=list)
    expected_criteria: str = ""
    gt_rationale: str = ""


class _GeneratedBatchResponse(BaseModel):
    items: list[_GeneratedPromptItem]


def _normalize_whitespace(text: str | None) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _call_gemini_structured(
    client: Any,
    *,
    model: str,
    temperature: float,
    system_instruction: str,
    prompt: str,
    schema: type[BaseModel],
    max_retries: int = 3,
    backoff_seconds: int = 15,
) -> tuple[BaseModel, dict[str, int]]:
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            resp = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=temperature,
                    response_mime_type="application/json",
                    response_schema=schema,
                    http_options=types.HttpOptions(timeout=60000),
                ),
            )
            text = resp.text or ""
            parsed = schema.model_validate_json(text)
            usage = getattr(resp, "usage_metadata", None)
            tokens = {
                "input_tokens": int(getattr(usage, "prompt_token_count", 0) or 0),
                "output_tokens": int(getattr(usage, "candidates_token_count", 0) or 0),
            }
            return parsed, tokens
        except genai_errors.APIError as exc:
            last_exc = exc
            if getattr(exc, "code", None) in RETRYABLE_STATUS and attempt < max_retries:
                time.sleep(backoff_seconds * (attempt + 1))
                continue
            raise
    assert last_exc is not None
    raise last_exc


def _build_cat1_seeds(courses: list[dict[str, Any]], rng: random.Random, count: int = 25) -> list[dict[str, Any]]:
    """Cat1: 一次シラバス群から専門分野テーマ別に 25 個の未参照スライスを構築する。"""
    clusters: list[tuple[str, tuple[str, ...]]] = [
        ("化学反応・触媒設計", ("触媒", "反応工学", "有機反応")),
        ("再生可能エネルギー・電池材料", ("エネルギー", "電池", "電気化学")),
        ("分離プロセス・化学プラント設計", ("分離", "プラント", "蒸留", "プロセス")),
        ("環境保全・水質大気浄化", ("水環境", "大気", "グリーン", "環境")),
        ("熱・流体・輸送現象の基礎", ("流体", "熱力学", "熱工学", "輸送")),
        ("材料科学・粉体・界面工学", ("粉体", "機能性材料", "界面", "高分子")),
        ("機器分析・化学実験計測", ("分析", "機器分析", "スペクトル")),
        ("データサイエンス・数理シミュレーション", ("シミュレーション", "プログラミング", "情報処理", "数理")),
        ("建築構造・耐震設計", ("耐震", "構造", "鉄骨", "鉄筋コンクリート")),
        ("建築意匠・空間設計製図", ("建築設計", "意匠", "空間", "建築計画")),
        ("都市計画・まちづくり・景観", ("都市", "景観", "地域計画", "交通")),
        ("地盤工学・水理・インフラ保全", ("地盤", "水理", "コンクリート", "測量")),
        ("知的財産・技術者倫理・安全管理", ("知的財産", "倫理", "安全", "品質管理")),
        ("科学英語・技術文献読解", ("化学英語", "外国書", "英語")),
        ("微生物・生物化学工学", ("生物", "バイオ", "微生物")),
    ]

    by_code: dict[str, dict[str, Any]] = {}
    for c in courses:
        code = str(c["course_code"])
        if code not in by_code or len(str(c.get("description") or "")) > len(str(by_code[code].get("description") or "")):
            by_code[code] = c
    unique_courses = sorted(by_code.values(), key=lambda x: str(x["course_code"]))

    seeds: list[dict[str, Any]] = []
    used_anchors: set[str] = set()
    for idx in range(count):
        theme_label, kws = clusters[idx % len(clusters)]
        matched = [
            c
            for c in unique_courses
            if any(k in f"{c.get('subject_name','')} {c.get('description','')} {c.get('objectives','')}" for k in kws)
        ]
        if len(matched) < 3:
            matched = rng.sample(unique_courses, min(6, len(unique_courses)))
        rng.shuffle(matched)
        fresh = [c for c in matched if str(c["course_code"]) not in used_anchors]
        pool = (fresh or matched)[:8]
        used_anchors.add(str(pool[0]["course_code"]))
        seeds.append(
            {
                "seed_id": f"cat1_{idx + 1:02d}",
                "category": "cat1_semantic",
                "theme_hint": theme_label,
                "keywords": list(kws),
                "year_focus": "学年指定なし（テーマ・分野中心で相談文を作成すること）",
                "candidate_slice": [
                    {
                        "course_code": str(c["course_code"]),
                        "syllabus_id": str(c["syllabus_id"]),
                        "subject_name": c["subject_name"],
                        "year_range": c.get("year_range"),
                        "semester": c.get("semester"),
                        "description": _normalize_whitespace(c.get("description"))[:180],
                    }
                    for c in pool
                ],
            }
        )
    return seeds


def _build_cat2_seeds(courses: list[dict[str, Any]], rng: random.Random, count: int = 25) -> list[dict[str, Any]]:
    """Cat2: メタデータ厳密ファセット組合せから 25 シードと決定論 GT を構築する。"""
    combos: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for c in courses:
        yr = str(c.get("year_range") or "").strip()
        sem = str(c.get("semester") or "").strip()
        sched = str(c.get("term_schedule") or "").strip()
        if yr in {"１年次", "２年次", "３年次", "４年次"} and sem in {"春", "秋"} and re.match(r"^[月火水木金]\d$", sched):
            combos[(yr, sem, sched)].append(c)

    eligible_keys = [k for k, v in sorted(combos.items()) if 1 <= len(v) <= 12]
    rng.shuffle(eligible_keys)
    picked_keys = eligible_keys[:count]

    seeds: list[dict[str, Any]] = []
    for idx, (yr, sem, sched) in enumerate(picked_keys):
        # 厳密一致する科目（年次包含ルール match_year / match_semester + 同一曜限）
        exact_rows = [
            c
            for c in courses
            if match_year(str(c.get("year_range") or ""), yr)
            and match_semester(str(c.get("semester") or ""), sem)
            and sched in str(c.get("term_schedule") or "")
        ]
        # 同科目コード代表
        grade2_codes = sorted({str(c["course_code"]) for c in exact_rows if str(c.get("year_range") or "") == yr})
        if not grade2_codes:
            grade2_codes = sorted({str(c["course_code"]) for c in exact_rows})
        grade1_codes = sorted({str(c["course_code"]) for c in exact_rows} - set(grade2_codes))
        exact_sids = sorted({str(c["syllabus_id"]) for c in exact_rows})
        sample_names = [f"{c['subject_name']}({','.join(c.get('faculties') or [])})" for c in exact_rows[:4]]
        seeds.append(
            {
                "seed_id": f"cat2_{idx + 1:02d}",
                "category": "cat2_metadata",
                "target_year": yr,
                "target_semester": sem,
                "target_term_schedule": sched,
                "exact_syllabus_ids": exact_sids,
                "deterministic_grade2_codes": grade2_codes,
                "deterministic_grade1_codes": grade1_codes,
                "matching_preview": sample_names,
            }
        )
    return seeds


def _build_cat3_seeds(
    courses: list[dict[str, Any]],
    curriculum_graph: dict[str, Any],
    rng: random.Random,
    count: int = 25,
) -> list[dict[str, Any]]:
    """Cat3: curriculum_group_graph + DIRECT_PREREQ_RULES から前提順序 25 シードを構築する。"""
    groups = {g["group_id"]: g for g in curriculum_graph.get("groups", []) if not g["group_id"].startswith("DP")}
    rev_edges: dict[str, list[str]] = defaultdict(list)
    fwd_edges: dict[str, list[str]] = defaultdict(list)
    for e in curriculum_graph.get("edges", []):
        src, tgt = e["source_group_id"], e["target_group_id"]
        if src in groups and tgt in groups:
            fwd_edges[src].append(tgt)
            rev_edges[tgt].append(src)

    by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in courses:
        by_name[str(c["subject_name"])].append(c)

    def _group_codes(gid: str) -> list[str]:
        g = groups.get(gid, {})
        codes: list[str] = []
        for m in g.get("member_courses", []):
            sid = str(m.get("syllabus_id") or "")
            for c in courses:
                if str(c["syllabus_id"]) == sid:
                    codes.append(str(c["course_code"]))
        return sorted(set(codes))

    def _ancestors(gid: str) -> list[str]:
        seen: list[str] = []
        stack = list(rev_edges.get(gid, []))
        while stack:
            cur = stack.pop(0)
            if cur not in seen:
                seen.append(cur)
                stack.extend(rev_edges.get(cur, []))
        return seen

    # 全有向ターゲット（前提を持つグループ + 直結ルール）を列挙
    group_targets = [gid for gid in sorted(groups) if rev_edges.get(gid)]
    seeds: list[dict[str, Any]] = []
    for idx in range(count):
        if idx < 3:
            rule = DIRECT_PREREQ_RULES[idx]
            tgt_rows = [c for c in courses if str(c["subject_name"]).startswith(rule["target_name"])]
            pre_rows = [c for c in courses if str(c["subject_name"]).startswith(rule["prereq_name"])]
            tgt_codes = sorted({str(c["course_code"]) for c in tgt_rows})
            pre_codes = sorted({str(c["course_code"]) for c in pre_rows})
            seeds.append(
                {
                    "seed_id": f"cat3_{idx + 1:02d}",
                    "category": "cat3_prereq",
                    "direction": "prerequisites_of_target",
                    "target_label": rule["target_name"],
                    "anchor_code": tgt_codes[0] if tgt_codes else None,
                    "completed_codes": [],
                    "required_prereqs": pre_codes,
                    "deterministic_grade2_codes": pre_codes,
                    "deterministic_grade1_codes": tgt_codes,
                    "rule_note": rule["rule"],
                }
            )
            continue

        gid = group_targets[(idx - 3) % len(group_targets)]
        grp = groups[gid]
        anc_groups = _ancestors(gid)
        direct_pre = rev_edges.get(gid, [])
        grp_codes = _group_codes(gid)
        direct_pre_codes = sorted({c for pg in direct_pre for c in _group_codes(pg)})
        trans_pre_codes = sorted({c for ag in anc_groups for c in _group_codes(ag)} - set(direct_pre_codes))
        reachable_next = [ng for ng in fwd_edges.get(gid, []) if rev_edges.get(ng) == [gid]]
        next_codes = sorted({c for ng in reachable_next for c in _group_codes(ng)})

        # 前提探索 or 後続進級ルートを交互に出題
        if idx % 3 == 0 and next_codes:
            # 「gid を修了した後に進める先（他前提不要の後続グループ）」
            comp_codes = grp_codes[:2]
            comp_names = [
                next((c["subject_name"] for c in courses if str(c["course_code"]) == cc), cc)
                for cc in comp_codes
            ]
            seeds.append(
                {
                    "seed_id": f"cat3_{idx + 1:02d}",
                    "category": "cat3_prereq",
                    "direction": "next_after_group",
                    "target_label": grp["label"],
                    "completed_names": comp_names,
                    "anchor_code": grp_codes[0] if grp_codes else None,
                    "completed_codes": comp_codes,
                    "required_prereqs": next_codes,
                    "deterministic_grade2_codes": next_codes,
                    "deterministic_grade1_codes": [],
                    "forbidden_codes": comp_codes,
                    "rule_note": f"{grp['label']} 修了後に直接進める後続グループ: {reachable_next}",
                }
            )
        else:
            # 「gid を履修する前に必要な前提」
            sample_member = (grp.get("member_courses") or [{}])[0]
            seeds.append(
                {
                    "seed_id": f"cat3_{idx + 1:02d}",
                    "category": "cat3_prereq",
                    "direction": "prerequisites_of_target",
                    "target_label": f"{grp['label']}（例: {sample_member.get('normalized_name') or sample_member.get('raw_name', '')}）",
                    "member_names": [m.get("normalized_name") or m.get("raw_name") for m in grp.get("member_courses", [])][:4],
                    "anchor_code": grp_codes[0] if grp_codes else None,
                    "completed_codes": [],
                    "required_prereqs": direct_pre_codes or trans_pre_codes,
                    "deterministic_grade2_codes": direct_pre_codes,
                    "deterministic_grade1_codes": trans_pre_codes,
                    "forbidden_codes": [],
                    "rule_note": f"{gid} の前提グループ: {anc_groups}",
                }
            )
    return seeds


def _build_cat4_seeds(
    courses: list[dict[str, Any]],
    curriculum_graph: dict[str, Any],
    rng: random.Random,
    count: int = 25,
) -> list[dict[str, Any]]:
    """Cat4: 複数クラス衝突・既修得除外・同系統代替シナリオの 25 シードを構築する。"""
    by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in courses:
        by_code[str(c["course_code"])].append(c)

    # シナリオ A: 同一 course_code で別曜限・別クラスが開講されているケース（時間割衝突回避）
    multi_class = [
        rows
        for rows in by_code.values()
        if len({str(r.get("term_schedule") or "") for r in rows if r.get("term_schedule")}) >= 2
    ]
    rng.shuffle(multi_class)

    # シナリオ B: 同一 CourseGroup 内の既修得除外＋同系統代替科目探し
    groups = [
        g
        for g in curriculum_graph.get("groups", [])
        if not g["group_id"].startswith("DP") and len(g.get("member_courses") or []) >= 3
    ]
    by_sid = {str(c["syllabus_id"]): c for c in courses}

    seeds: list[dict[str, Any]] = []
    for idx in range(count):
        if idx < 13 and idx < len(multi_class):
            rows = sorted(multi_class[idx], key=lambda x: str(x["syllabus_id"]))
            blocked_row = rows[0]
            alt_rows = [r for r in rows if r.get("term_schedule") != blocked_row.get("term_schedule")]
            seeds.append(
                {
                    "seed_id": f"cat4_{idx + 1:02d}",
                    "category": "cat4_substitution",
                    "scenario_type": "schedule_conflict_alternative_class",
                    "subject_name": blocked_row["subject_name"],
                    "anchor_code": str(blocked_row["course_code"]),
                    "blocked_slot": blocked_row.get("term_schedule"),
                    "blocked_semester": blocked_row.get("semester"),
                    "completed_codes": [],
                    "forbidden_syllabus_ids": [str(blocked_row["syllabus_id"])],
                    "forbidden_codes": [],
                    "exact_syllabus_ids": [str(r["syllabus_id"]) for r in alt_rows],
                    "deterministic_grade2_codes": [str(blocked_row["course_code"])],
                    "alternative_preview": [
                        f"{r['subject_name']} [{r['syllabus_id']}] {r.get('semester')}{r.get('term_schedule')}"
                        for r in alt_rows[:4]
                    ],
                }
            )
        else:
            grp = groups[(idx - 13) % len(groups)]
            members = [by_sid[str(m["syllabus_id"])] for m in grp["member_courses"] if str(m.get("syllabus_id")) in by_sid]
            rng.shuffle(members)
            completed = members[: max(1, len(members) // 2)]
            remaining = [m for m in members if m not in completed]
            completed_codes = sorted({str(m["course_code"]) for m in completed})
            rem_codes = sorted({str(m["course_code"]) for m in remaining} - set(completed_codes))
            if not rem_codes:
                rem_codes = sorted({str(m["course_code"]) for m in members})
                completed_codes = []
            seeds.append(
                {
                    "seed_id": f"cat4_{idx + 1:02d}",
                    "category": "cat4_substitution",
                    "scenario_type": "completed_exclusion_sibling_courses",
                    "group_label": grp["label"],
                    "anchor_code": completed_codes[0] if completed_codes else rem_codes[0],
                    "completed_codes": completed_codes,
                    "completed_names": [m["subject_name"] for m in completed],
                    "forbidden_codes": completed_codes,
                    "exact_syllabus_ids": [str(m["syllabus_id"]) for m in remaining],
                    "deterministic_grade2_codes": rem_codes,
                    "alternative_preview": [f"{m['subject_name']} ({m['course_code']})" for m in remaining[:4]],
                }
            )
    return seeds


_GEN_SYSTEM_PROMPT = """\
あなたは大学の履修指導ドメインにおけるベンチマーク作成専門家です。
与えられた一次データ（シラバス抜粋・開講メタデータ・履修系統図の制約情報）をもとに、
大学生が履修アドバイザーAIに実際に投げかける「自然な日本語の相談文」を作成してください。

厳守ルール:
1. 質問文の中に `syllabus_id` や `course_code` やシステム用語（JSON・DAG・group_id など）を含めないこと。
2. 対象科目の完全一致タイトルをそのままコピーして検索チートになる質問は極力避け（ただし前提関係や特定科目の代替を聞く質問では自然な科目名の言及は可）、実際の学生が悩む文脈で書くこと。
3. 各アイテムの `seed_id` は入力の `seed_id` と完全一致させること。
4. Cat1 の `grade2_codes` / `grade1_codes` には、入力の `candidate_slice` の中からその質問に対する妥当な `course_code` を選ぶこと。
5. `expected_criteria` に回答が満たすべき客観的な採点ルーブリックを 1 文で簡潔に記述すること。
"""


def _batch_generate_questions(
    client: Any,
    seeds: list[dict[str, Any]],
    *,
    category: CategoryName,
    model: str,
    temperature: float,
    batch_size: int = 5,
) -> tuple[dict[str, _GeneratedPromptItem], dict[str, int]]:
    generated_by_id: dict[str, _GeneratedPromptItem] = {}
    token_totals = {"input_tokens": 0, "output_tokens": 0}

    for start in range(0, len(seeds), batch_size):
        chunk = seeds[start : start + batch_size]
        prompt = (
            f"カテゴリ: {category}\n"
            f"以下の {len(chunk)} 件のシード情報それぞれについて、1 件ずつ質問文と GT メタデータを生成してください。\n"
            f"シード一覧(JSON):\n{json.dumps(chunk, ensure_ascii=False, indent=2)}"
        )
        parsed, usage = _call_gemini_structured(
            client,
            model=model,
            temperature=temperature,
            system_instruction=_GEN_SYSTEM_PROMPT,
            prompt=prompt,
            schema=_GeneratedBatchResponse,
        )
        token_totals["input_tokens"] += usage["input_tokens"]
        token_totals["output_tokens"] += usage["output_tokens"]
        assert isinstance(parsed, _GeneratedBatchResponse)
        for item in parsed.items:
            generated_by_id[item.seed_id] = item
        print(
            f"[gen] {category} {start + len(chunk)}/{len(seeds)} "
            f"(in={usage['input_tokens']}, out={usage['output_tokens']})",
            flush=True,
        )
    return generated_by_id, token_totals


def _merge_seed_and_generated(
    seed: dict[str, Any],
    gen: _GeneratedPromptItem | None,
    *,
    model: str,
    timestamp: str,
    valid_codes: set[str],
) -> Kansai100QuerySpec:
    cat: CategoryName = seed["category"]
    sid = seed["seed_id"]
    if gen is None:
        raise RuntimeError(f"Gemini output missing for seed_id={sid}")

    # Cat2/3/4 は一次データ由来の決定論的 GT を優先し、非循環整合性を担保する
    grades: dict[str, int] = {}
    if cat == "cat1_semantic":
        allowed = {str(c["course_code"]) for c in seed.get("candidate_slice", [])}
        for c in gen.grade1_codes:
            if c in allowed and c in valid_codes:
                grades[c] = 1
        for c in gen.grade2_codes:
            if c in allowed and c in valid_codes:
                grades[c] = 2
        if not grades:
            for c in list(allowed)[:3]:
                grades[c] = 2
        anchor = next(iter(grades), None)
    else:
        for c in seed.get("deterministic_grade1_codes", []):
            if c in valid_codes:
                grades[c] = 1
        for c in seed.get("deterministic_grade2_codes", []):
            if c in valid_codes:
                grades[c] = 2
        anchor = seed.get("anchor_code") or (next(iter(grades), None))

    forbidden = [c for c in seed.get("forbidden_codes", []) if c in valid_codes]
    for fc in forbidden:
        grades.pop(fc, None)

    return Kansai100QuerySpec(
        question_id=sid,
        category=cat,
        question=gen.question.strip(),
        fulltext_query=" ".join(gen.subject_keywords[:4]) or seed.get("theme_hint") or seed.get("target_label") or "",
        anchor_code=anchor,
        target_year=seed.get("target_year"),
        target_semester=seed.get("target_semester"),
        target_term_schedule=seed.get("target_term_schedule") or seed.get("blocked_slot"),
        subject_keywords=gen.subject_keywords[:6],
        completed_codes=[c for c in seed.get("completed_codes", []) if c in valid_codes],
        relevance_grades=grades,
        required_prereqs=[c for c in seed.get("required_prereqs", []) if c in valid_codes],
        forbidden_codes=forbidden,
        expected_exact_syllabus_ids=list(seed.get("exact_syllabus_ids") or []),
        expected_criteria=gen.expected_criteria,
        gt_rationale=gen.gt_rationale or seed.get("rule_note", ""),
        seed_context_summary=seed,
        generator_model=model,
        generated_at=timestamp,
    )


def generate_100_specs(
    *,
    data_dir: Path | None = None,
    out_path: Path = DEFAULT_OUT_PATH,
    model: str = DEFAULT_EVAL_AGENT_MODEL,
    temperature: float = DEFAULT_EVAL_TEMPERATURE,
    seed: int = DEFAULT_SEED,
    force: bool = False,
    client: Any | None = None,
) -> tuple[list[Kansai100QuerySpec], dict[str, Any]]:
    if out_path.exists() and not force:
        raise FileExistsError(
            f"{out_path} already exists. Refusing to overwrite frozen benchmark without --force."
        )

    bundle = load_kansai_bundle(data_dir)
    rng = random.Random(seed)
    valid_codes = {str(c["course_code"]) for c in bundle.courses}

    cat1_seeds = _build_cat1_seeds(bundle.courses, rng, 25)
    cat2_seeds = _build_cat2_seeds(bundle.courses, rng, 25)
    cat3_seeds = _build_cat3_seeds(bundle.courses, bundle.curriculum_graph, rng, 25)
    cat4_seeds = _build_cat4_seeds(bundle.courses, bundle.curriculum_graph, rng, 25)

    active_client = client or make_genai_client()
    all_specs: list[Kansai100QuerySpec] = []
    usage_summary = {"input_tokens": 0, "output_tokens": 0}
    ts = datetime.now(UTC).isoformat()

    for cat_name, cat_seeds in (
        ("cat1_semantic", cat1_seeds),
        ("cat2_metadata", cat2_seeds),
        ("cat3_prereq", cat3_seeds),
        ("cat4_substitution", cat4_seeds),
    ):
        gen_map, usage = _batch_generate_questions(
            active_client,
            cat_seeds,
            category=cat_name,  # type: ignore[arg-type]
            model=model,
            temperature=temperature,
        )
        usage_summary["input_tokens"] += usage["input_tokens"]
        usage_summary["output_tokens"] += usage["output_tokens"]
        for s in cat_seeds:
            all_specs.append(
                _merge_seed_and_generated(
                    s,
                    gen_map.get(s["seed_id"]),
                    model=model,
                    timestamp=ts,
                    valid_codes=valid_codes,
                )
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps([sp.model_dump() for sp in all_specs], ensure_ascii=False, indent=2) + "\n",
        "utf-8",
    )
    meta = {
        "count": len(all_specs),
        "model": model,
        "temperature": temperature,
        "seed": seed,
        "out_path": str(out_path),
        **usage_summary,
    }
    return all_specs, meta


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate 100 independent evaluation questions via Gemini API.")
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_PATH)
    parser.add_argument("--model", type=str, default=DEFAULT_EVAL_AGENT_MODEL)
    parser.add_argument("--temperature", type=float, default=DEFAULT_EVAL_TEMPERATURE)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    _, meta = generate_100_specs(
        data_dir=args.data_dir,
        out_path=args.out,
        model=args.model,
        temperature=args.temperature,
        seed=args.seed,
        force=args.force,
    )
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
