"""experiments.shared.metrics_base の決定論的単体テスト（DB・API 不要）。"""

import pytest

from experiments.shared.metrics_base import (
    bpref,
    condensed_ndcg_at_k,
    csr_at_k,
    deduplicate_by_subject,
    forbidden_at_k,
    judged_at_k,
    match_semester,
    match_year,
    ndcg_at_k,
    ppc_at_k,
    pvr_at_k,
    recall_at_k,
    residual_at_k,
    seminar_violation_rate,
)


def test_recall_and_ndcg_graded_relevance():
    grades = {"A": 2, "B": 1, "C": 2}
    ranked = ["A", "X", "B", "C"]
    # relevant={A,B,C}: all 3 in top 4
    assert recall_at_k(ranked, grades, k=4) == pytest.approx(1.0)
    assert recall_at_k(ranked, grades, k=2) == pytest.approx(1 / 3)

    # gain(2)=3, gain(1)=1, gain(0)=0
    # actual = 3/log2(2) + 0 + 1/log2(4) + 3/log2(5)
    # ideal@4 = 3/log2(2) + 3/log2(3) + 1/log2(4)
    val = ndcg_at_k(ranked, grades, k=4)
    assert val is not None
    assert 0.0 < val < 1.0
    assert ndcg_at_k(["A", "C", "B"], grades, k=3) == pytest.approx(1.0)


def test_pvr_direct_and_group_prereqs():
    group_prereq_groups = {"G_3Y": ["G_2Y"], "G_2Y": ["G_1Y"]}
    course_groups = {"301": ["G_3Y"], "201": ["G_2Y"], "101": ["G_1Y"]}
    group_members = {"G_2Y": ["201"], "G_1Y": ["101"]}
    direct_prereqs = {"RES1": ["EXP1"]}
    taken = {"101"}  # 1年次修了時点

    # 201 (G_2Y) needs G_1Y (satisfied), 301 (G_3Y) needs G_2Y (missing!), RES1 needs EXP1 (missing!)
    pvr = pvr_at_k(
        ["201", "301", "RES1", "101"],
        group_prereq_groups=group_prereq_groups,
        course_groups=course_groups,
        group_members=group_members,
        direct_prereqs=direct_prereqs,
        taken_codes=taken,
        k=4,
    )
    assert pvr == pytest.approx(0.5)


def test_ppc_csr_and_forbidden():
    assert ppc_at_k(["X", "P1", "Y", "P2"], ["P1", "P2", "P3"], k=4) == pytest.approx(2 / 3)
    assert forbidden_at_k(["A", "F1", "B", "F2"], ["F1", "F2", "F3"], k=3) == 1

    meta = {
        "C1": {"year_range": "２年次", "semester": "春"},
        "C2": {"year_range": "２年次", "semester": "秋"},
        "C3": {"year_range": "１〜４年次", "semester": "通年"},
    }
    assert match_year("１〜４年次", "２年次") is True
    assert match_semester("通年", "春") is True
    assert csr_at_k(["C1", "C2", "C3"], meta, "２年次", "春", k=3) == pytest.approx(2 / 3)


def test_subject_dedup_incomplete_metrics_and_seminar_violation():
    sid_map = {"c1": "S1", "c2": "S1", "c3": "S2", "c4": "S3"}
    assert deduplicate_by_subject(["c1", "c2", "c3", "c4"], sid_map) == ["S1", "S2", "S3"]

    grades = {"S1": 2, "S2": 1, "S3": 0}
    judged = {"S1", "S2", "S3"}
    ranked = ["U1", "S1", "U2", "S2", "S3"]

    assert judged_at_k(ranked, judged, k=4) == pytest.approx(0.5)
    # Condensed list removes U1, U2 -> ["S1", "S2", "S3"], which is ideal for {S1:2, S2:1, S3:0}
    assert condensed_ndcg_at_k(ranked, grades, judged, k=4) == pytest.approx(1.0)
    assert residual_at_k(ranked, grades, judged, k=4, max_grade=2) > 0.0
    assert residual_at_k(["S1", "S2", "S3"], grades, judged, k=3, max_grade=2) == pytest.approx(0.0)
    assert bpref(ranked, grades, judged) == pytest.approx(1.0)
    assert seminar_violation_rate(["c1", "sem1", "c3", "sem2"], {"sem1", "sem2"}, k=4) == pytest.approx(0.5)
