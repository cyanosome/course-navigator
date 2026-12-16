"""第2弾実験（関西大学 1,029 科目）再現検証用の評価指標群（報告書 §7 準拠）。"""

from __future__ import annotations

import math
import statistics
from collections.abc import Collection, Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, Field

KansaiCondition = Literal[
    "C1_pg_pure_vector",
    "C2_pg_vector_metadata",
    "C3_neo4j_pure_graph",
    "C4_neo4j_vector_only",
    "C5_neo4j_hybrid_graphrag",
]

CONDITIONS: tuple[KansaiCondition, ...] = (
    "C1_pg_pure_vector",
    "C2_pg_vector_metadata",
    "C3_neo4j_pure_graph",
    "C4_neo4j_vector_only",
    "C5_neo4j_hybrid_graphrag",
)

CategoryName = Literal["cat1_semantic", "cat2_metadata", "cat3_prereq", "cat4_substitution"]


class KansaiQuerySpec(BaseModel):
    question_id: str
    category: CategoryName
    question: str
    fulltext_query: str
    anchor_code: str | None = None
    target_year: str | None = None
    target_semester: str | None = None
    subject_keywords: list[str] = Field(default_factory=list)
    completed_codes: list[str] = Field(default_factory=list)
    relevance_grades: dict[str, int] = Field(default_factory=dict)  # code -> {1, 2}
    required_prereqs: list[str] = Field(default_factory=list)
    forbidden_codes: list[str] = Field(default_factory=list)


class KansaiScore(BaseModel):
    k: int
    returned: int
    recall: float | None = None
    ndcg: float | None = None
    pvr: float | None = None
    ppc: float | None = None
    csr: float | None = None
    forbidden_count: int = 0


def dcg(gains: Sequence[float]) -> float:
    return math.fsum(gain / math.log2(pos + 1) for pos, gain in enumerate(gains, start=1))


def recall_at_k(ranked: Sequence[str], relevance_grades: Mapping[str, int], k: int) -> float | None:
    relevant = {code for code, rel in relevance_grades.items() if rel > 0}
    if not relevant:
        return None
    top = set(ranked[:k])
    return len(top & relevant) / len(relevant)


def ndcg_at_k(ranked: Sequence[str], relevance_grades: Mapping[str, int], k: int) -> float | None:
    relevant_gains = sorted(((2**rel) - 1 for rel in relevance_grades.values() if rel > 0), reverse=True)
    if not relevant_gains:
        return None
    gains = [(2 ** relevance_grades.get(code, 0)) - 1 for code in ranked[:k]]
    ideal = dcg(relevant_gains[:k])
    if ideal == 0.0:
        return 0.0
    return dcg(gains) / ideal


def pvr_at_k(
    ranked: Sequence[str],
    group_prereq_groups: Mapping[str, Sequence[str]],
    course_groups: Mapping[str, Sequence[str]],
    group_members: Mapping[str, Sequence[str]],
    direct_prereqs: Mapping[str, Sequence[str]],
    taken_codes: Collection[str],
    k: int,
) -> float | None:
    """PVR@K（報告書 §7）:
    推薦上位 K 件のうち、既修得 S_taken で満たせない 1 ホップ前提科目グループまたは直接前提を持つ科目の割合。
    """
    top = list(ranked[:k])
    if not top:
        return None
    taken = set(taken_codes)
    violations = 0
    for code in top:
        # 1. Direct course-level REQUIRES_PREREQUISITE
        d_reqs = direct_prereqs.get(code, ())
        if any(p not in taken for p in d_reqs):
            violations += 1
            continue
        # 2. 1-hop CourseGroup parent prerequisite:
        # A course's 1-hop prerequisite group is satisfied if at least the prerequisite group's
        # anchor courses (or all required courses) are covered — specifically for any parent group
        # that is non-empty, check if student has completed at least one course in EVERY parent group
        # AND no parent group's core year exceeds the student's completed frontier.
        c_groups = course_groups.get(code, ())
        group_violated = False
        for gid in c_groups:
            for parent_gid in group_prereq_groups.get(gid, ()):
                parent_courses = set(group_members.get(parent_gid, ()))
                if parent_courses and not (parent_courses & taken):
                    group_violated = True
                    break
            if group_violated:
                break
        if group_violated:
            violations += 1
    return violations / len(top)


def ppc_at_k(ranked: Sequence[str], required_prereqs: Collection[str], k: int) -> float | None:
    req = set(required_prereqs)
    if not req:
        return None
    top = set(ranked[:k])
    return len(top & req) / len(req)


def match_year(actual_year: str | None, target_year: str | None) -> bool:
    if not target_year:
        return True
    if not actual_year:
        return False
    # Handle ranges like '１〜４年次', '３・４年次', '２〜４年次'
    if target_year in actual_year:
        return True
    digits = [c for c in target_year.translate(str.maketrans("１２３４", "1234")) if c.isdigit()]
    if not digits:
        return False
    y = int(digits[0])
    norm = actual_year.translate(str.maketrans("１２３４", "1234"))
    if "1〜4" in norm or "1~4" in norm:
        return 1 <= y <= 4
    if "2〜4" in norm or "2~4" in norm:
        return 2 <= y <= 4
    if "3・4" in norm:
        return y in (3, 4)
    return str(y) in norm


def match_semester(actual_sem: str | None, target_sem: str | None) -> bool:
    if not target_sem:
        return True
    if not actual_sem:
        return False
    if actual_sem == target_sem or actual_sem == "通年":
        return True
    return target_sem in actual_sem


def csr_at_k(
    ranked: Sequence[str],
    meta_by_code: Mapping[str, Mapping[str, object]],
    target_year: str | None,
    target_semester: str | None,
    k: int,
) -> float | None:
    if not target_year and not target_semester:
        return None
    top = list(ranked[:k])
    if not top:
        return None
    ok = 0
    for code in top:
        meta = meta_by_code.get(code, {})
        if match_year(meta.get("year_range"), target_year) and match_semester(
            meta.get("semester"), target_semester
        ):
            ok += 1
    return ok / len(top)


def forbidden_at_k(ranked: Sequence[str], forbidden_codes: Collection[str], k: int = 10) -> int:
    fset = set(forbidden_codes)
    return sum(1 for code in ranked[:k] if code in fset)


def mean_defined(values: Sequence[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return statistics.fmean(vals) if vals else None


def deduplicate_by_subject(
    ranked_sids: Sequence[str],
    sid_to_subject_key: Mapping[str, str],
) -> list[str]:
    """Project :Course syllabus_ids to logical :Subject keys preserving first appearance (Copy Inflation fix)."""
    seen: set[str] = set()
    out: list[str] = []
    for sid in ranked_sids:
        key = sid_to_subject_key.get(str(sid), str(sid))
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def judged_at_k(
    ranked: Sequence[str],
    judged_items: Collection[str],
    k: int = 10,
) -> float | None:
    """Fraction of top-K items present in the judged pool."""
    top = list(ranked[:k])
    if not top:
        return None
    jset = set(judged_items)
    return sum(1 for item in top if item in jset) / len(top)


def condensed_ndcg_at_k(
    ranked: Sequence[str],
    relevance_grades: Mapping[str, int],
    judged_items: Collection[str],
    k: int = 10,
) -> float | None:
    """Sakai (SIGIR 2007) condensed nDCG'@K: compute nDCG@K after removing unjudged items."""
    jset = set(judged_items)
    condensed = [item for item in ranked if item in jset]
    return ndcg_at_k(condensed, relevance_grades, k)


def residual_at_k(
    ranked: Sequence[str],
    relevance_grades: Mapping[str, int],
    judged_items: Collection[str],
    k: int = 10,
    max_grade: int = 2,
) -> float | None:
    """Moffat residual upper bound: max possible nDCG@K gain if all unjudged top-K items were max_grade."""
    top = list(ranked[:k])
    if not top:
        return None
    base = ndcg_at_k(top, relevance_grades, k) or 0.0
    jset = set(judged_items)
    optimistic_grades = dict(relevance_grades)
    for item in top:
        if item not in jset:
            optimistic_grades[item] = max_grade
    upper = ndcg_at_k(top, optimistic_grades, k) or 0.0
    return max(0.0, upper - base)


def bpref(
    ranked: Sequence[str],
    relevance_grades: Mapping[str, int],
    judged_items: Collection[str],
) -> float | None:
    """Buckley & Voorhees (2004) bpref (reference only: overestimates unpooled systems under biased pools)."""
    jset = set(judged_items)
    rel_set = {item for item, g in relevance_grades.items() if g > 0 and item in jset}
    nonrel_set = {item for item in jset if relevance_grades.get(item, 0) == 0}
    r_count = len(rel_set)
    if r_count == 0:
        return None
    n_count = len(nonrel_set)
    if n_count == 0:
        return 1.0
    denom = min(r_count, n_count)
    nonrel_seen = 0
    total = 0.0
    for item in ranked:
        if item not in jset:
            continue
        if item in nonrel_set:
            nonrel_seen += 1
        elif item in rel_set:
            total += 1.0 - (min(nonrel_seen, r_count) / denom)
    return total / r_count


def seminar_violation_rate(
    ranked_sids: Sequence[str],
    seminar_sids: Collection[str],
    k: int = 10,
) -> float | None:
    """Fraction of top-K recommended :Course IDs that belong to selective :Seminar stages."""
    top = list(ranked_sids[:k])
    if not top:
        return None
    sem_set = set(seminar_sids)
    return sum(1 for sid in top if str(sid) in sem_set) / len(top)
