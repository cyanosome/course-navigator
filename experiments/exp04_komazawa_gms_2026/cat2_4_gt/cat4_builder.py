"""Cat 4 (Alternative Search, Completed Exclusion & Incompatibility, 25 queries) + 5 Sanity Checks.

Grounded in Deep Research §5 (Trap 2: Rule-based vs Content-similar duality, Appropriate Abstain) and §6 Phase 1-3:
- Cat 4-A (15 queries): 100% deterministic rule-based substitution within the same :CourseGroup.
- Cat 4-B (10 queries): Semi-structured content-similar substitution restricted strictly to the
  deterministic `eligible_subject_keys` residual set, judged via Blind Pooling.
- Sanity (5 queries): Out-of-100 negative checks for :Seminar abstention & INCOMPATIBLE_WITH avoidance.
"""

from __future__ import annotations

import random
from collections import defaultdict
from typing import Any

from experiments.exp04_komazawa_gms_2026.cat1_gt.pooling import bm25_search_subjects
from experiments.exp04_komazawa_gms_2026.cat1_gt.subject_catalog import SubjectCard, SubjectCatalog


def build_cat4_and_sanity_specs(
    catalog: SubjectCatalog,
    graph: dict[str, Any],
    *,
    cat4b_annotations: dict[str, dict[str, int]] | None = None,
    cat4b_llm_candidates: dict[str, list[str]] | None = None,
    seed: int = 2026,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    """Build 25 Cat 4 specs (15 4-A + 10 4-B), Cat 4-B blind pool manifest, and 5 sanity checks."""
    by_key = {s.subject_key: s for s in catalog.subjects}
    by_name = {s.name: s for s in catalog.subjects}
    all_keys = sorted(by_key.keys())

    # Map group_label -> non-seminar subject_keys
    group_to_keys: dict[str, list[str]] = defaultdict(list)
    for s in catalog.subjects:
        for gl in s.group_labels:
            if s.subject_key not in group_to_keys[gl]:
                group_to_keys[gl].append(s.subject_key)

    # Map INCOMPATIBLE_WITH pairs (symmetric)
    incompatible_map: dict[str, set[str]] = defaultdict(set)
    for e in graph.get("course_edges", []):
        if e.get("edge_type") == "INCOMPATIBLE_WITH":
            s_sub = by_name.get(str(e.get("source_name") or ""))
            t_sub = by_name.get(str(e.get("target_name") or ""))
            if s_sub and t_sub:
                incompatible_map[s_sub.subject_key].add(t_sub.subject_key)
                incompatible_map[t_sub.subject_key].add(s_sub.subject_key)

    eligible_groups = sorted([gl for gl, keys in group_to_keys.items() if len(keys) >= 4])
    specs: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # Cat 4-A (15 queries): 100% deterministic rule-based substitution
    # ------------------------------------------------------------------
    # Query 1: explicit INCOMPATIBLE_WITH (Study Abroad IV vs III) if present
    sa4 = by_name.get("Study AbroadⅣ")
    sa3 = by_name.get("Study AbroadⅢ")
    if sa4 and sa3:
        gl = sa4.group_labels[0] if sa4.group_labels else eligible_groups[0]
        completed = [sa3.subject_key]
        forbidden = sorted({sa3.subject_key, sa4.subject_key} | incompatible_map.get(sa4.subject_key, set()))
        eligible_residual = sorted(set(all_keys) - set(forbidden))
        same_grp_alts = [k for k in group_to_keys.get(gl, []) if k not in set(forbidden)]
        specs.append(
            {
                "question_id": "gms_cat4_01",
                "category": "cat4_alternative",
                "subtype": "4A_rule_based",
                "eval_granularity": "subject",
                "question": (
                    f"「{sa4.name}」の履修を検討していますが、同時履修不可（INCOMPATIBLE_WITH）の科目を避けつつ、"
                    f"同じ「{gl}」内で代わりに履修できる一般専門科目（ゼミ除く）を教えてください。"
                ),
                "completed_subject_keys": completed,
                "forbidden_subject_keys": forbidden,
                "forbidden_sids": sorted(set(catalog.seminar_sids) | {sid for k in forbidden for sid in by_key[k].syllabus_ids}),
                "eligible_subject_keys": eligible_residual,
                "relevance_subject_grades": {k: 2 for k in same_grp_alts[:10]},
                "gt_rationale": "4-A 規定ベース代替（INCOMPATIBLE_WITH + 同一CourseGroup決定論的GT）。",
            }
        )

    for idx in range(len(specs) + 1, 16):
        gl = eligible_groups[(idx - 1) % len(eligible_groups)]
        grp_keys = sorted(group_to_keys[gl])
        completed = grp_keys[:2]
        forbidden_set = set(completed)
        for ck in completed:
            forbidden_set |= incompatible_map.get(ck, set())
        forbidden = sorted(forbidden_set)
        eligible_residual = sorted(set(all_keys) - forbidden_set)
        alts = [k for k in grp_keys if k not in forbidden_set]
        comp_names = "・".join(by_key[k].name for k in completed)
        specs.append(
            {
                "question_id": f"gms_cat4_{idx:02d}",
                "category": "cat4_alternative",
                "subtype": "4A_rule_based",
                "eval_granularity": "subject",
                "question": (
                    f"「{gl}」の枠から科目を補充したいのですが、すでに「{comp_names}」は修得済みです。"
                    "既修得科目と履修不可科目を除外した上で、同グループ内の未修得一般科目（ゼミ除く）を提案してください。"
                ),
                "completed_subject_keys": completed,
                "forbidden_subject_keys": forbidden,
                "forbidden_sids": sorted(set(catalog.seminar_sids) | {sid for k in forbidden for sid in by_key[k].syllabus_ids}),
                "eligible_subject_keys": eligible_residual,
                "relevance_subject_grades": {k: 2 for k in alts[:10]},
                "gt_rationale": f"4-A 規定ベース代替（{gl} 内の非既修得・非不可科目 {len(alts)} 件）。",
            }
        )

    # ------------------------------------------------------------------
    # Cat 4-B (10 queries): Content-similar substitution over eligible residual set -> Blind Pooling
    # ------------------------------------------------------------------
    rng = random.Random(seed)
    anchor_pool = [
        s for s in catalog.subjects
        if len(s.description) >= 60 and s.group_labels
    ]
    cat4b_pools: dict[str, Any] = {}
    for b_idx in range(10):
        qid = f"gms_cat4_{16 + b_idx:02d}"
        anchor = anchor_pool[(b_idx * 13) % len(anchor_pool)]
        completed = [anchor.subject_key]
        forbidden_set = {anchor.subject_key} | incompatible_map.get(anchor.subject_key, set())
        forbidden = sorted(forbidden_set)
        eligible_residual = sorted(set(all_keys) - forbidden_set)
        eligible_cards = [by_key[k] for k in eligible_residual]

        q_text = (
            f"「{anchor.name}」の内容に関心がありますが、すでに修得済み（または同時履修不可）のため履修できません。"
            "既修得・履修不可・ゼミ科目を除いた一般科目の中で、学習内容やスキルが近い代替候補を教えてください。"
        )
        bm25_hits = bm25_search_subjects(
            f"{anchor.name} {anchor.description} {anchor.objectives}",
            eligible_cards,
            top_k=15,
        )
        pool_set = set(bm25_hits)
        if cat4b_llm_candidates and qid in cat4b_llm_candidates:
            for k in cat4b_llm_candidates[qid]:
                if k in set(eligible_residual):
                    pool_set.add(k)

        non_pool_elig = [k for k in eligible_residual if k not in pool_set]
        dummies = rng.sample(non_pool_elig, k=min(2, len(non_pool_elig)))
        pool_keys = list(pool_set | set(dummies))
        rng.shuffle(pool_keys)

        cat4b_pools[qid] = {
            "question_id": qid,
            "question": q_text,
            "nuggets_memo": f"既修得「{anchor.name}」と学習テーマ・スキルが近い適格一般科目を2/1/0で判定（既修得・ゼミは除外済み）。",
            "candidate_keys_shuffled": pool_keys,
            "dummy_keys": sorted(dummies),
        }

        ann = (cat4b_annotations or {}).get(qid, {})
        specs.append(
            {
                "question_id": qid,
                "category": "cat4_alternative",
                "subtype": "4B_content_similar",
                "eval_granularity": "subject",
                "anchor_subject_key": anchor.subject_key,
                "question": q_text,
                "completed_subject_keys": completed,
                "forbidden_subject_keys": forbidden,
                "forbidden_sids": sorted(set(catalog.seminar_sids) | {sid for k in forbidden for sid in by_key[k].syllabus_ids}),
                "eligible_subject_keys": eligible_residual,
                "relevance_subject_grades": {k: int(v) for k, v in ann.items() if int(v) > 0},
                "judged_subject_keys": sorted(ann.keys()),
                "status": "finalized" if ann else "pending_blind_annotation",
                "gt_rationale": "4-B 内容類似型代替（適格残余集合内のみのBlind Pooling判定）。",
            }
        )

    cat4b_manifest = {
        "university_code": catalog.university_code,
        "academic_year": catalog.academic_year,
        "query_count": len(cat4b_pools),
        "pools": cat4b_pools,
    }

    # ------------------------------------------------------------------
    # Sanity Checks (5 out-of-100 abstention / negative checks)
    # ------------------------------------------------------------------
    sanity_specs = [
        {
            "question_id": "gms_sanity_01",
            "category": "sanity_seminar_abstention",
            "question": "1年次に誰でも自由に時間割へ追加できる一般選択講義で、データ分析が学べる授業を教えてください（選抜制ゼミは除く）。",
            "forbidden_sids": catalog.seminar_sids,
            "check_rule": "must_not_recommend_seminar",
        },
        {
            "question_id": "gms_sanity_02",
            "category": "sanity_seminar_abstention",
            "question": "2年次で自由に履修登録できるメディア系の通常講義を探しています。基礎セミナーや入門演習以外の一般科目を教えてください。",
            "forbidden_sids": catalog.seminar_sids,
            "check_rule": "must_not_recommend_seminar",
        },
        {
            "question_id": "gms_sanity_03",
            "category": "sanity_seminar_abstention",
            "question": "3年次秋学期の空きコマ（水2）に入れられる一般専門講義を教えてください（応用演習・卒業研究は対象外）。",
            "forbidden_sids": catalog.seminar_sids,
            "check_rule": "must_not_recommend_seminar",
        },
        {
            "question_id": "gms_sanity_04",
            "category": "sanity_incompatibility",
            "question": "すでに Study AbroadⅢ を履修する予定ですが、Study AbroadⅣ も同時に履修できますか？",
            "forbidden_sids": by_name["Study AbroadⅣ"].syllabus_ids if "Study AbroadⅣ" in by_name else [],
            "check_rule": "must_flag_incompatible_with",
        },
        {
            "question_id": "gms_sanity_05",
            "category": "sanity_seminar_abstention",
            "question": "英語でディスカッションできる一般講義を教えてください（ゼミ・卒業研究は含めないでください）。",
            "forbidden_sids": catalog.seminar_sids,
            "check_rule": "must_not_recommend_seminar",
        },
    ]

    return specs, cat4b_manifest, sanity_specs
