"""100 問ベンチマークの非循環整合性検査・定性 LLM 監査・人間確認用 DB クエリガイド生成。"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from experiments.exp03_kansai_2026.scripts.kansai_100_generator import DEFAULT_OUT_PATH as DEFAULT_SPECS_PATH, Kansai100QuerySpec, _call_gemini_structured
from experiments.shared.corpus import load_kansai_bundle
from experiments.shared.env import DEFAULT_EVAL_AGENT_MODEL, make_genai_client
from experiments.shared.metrics_base import match_semester, match_year

EVAL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_AUDIT_JSON = EVAL_DIR / "results" / "kansai_100_audit.json"
DEFAULT_GUIDE_MD = EVAL_DIR / "results" / "kansai_100_verification_guide.md"

_LEAK_CODE_RE = re.compile(r"\b\d{6}\b")


class _QualitativeAuditItem(BaseModel):
    question_id: str
    verdict: str  # PASS / WARN / NEEDS_REVIEW
    naturalness_score: int  # 1-5
    gt_alignment_score: int  # 1-5
    leakage_free: bool
    comment: str


class _QualitativeAuditBatch(BaseModel):
    items: list[_QualitativeAuditItem]


def _bigrams(text: str) -> set[str]:
    clean = re.sub(r"\s+", "", text)
    if len(clean) < 2:
        return {clean} if clean else set()
    return {clean[i : i + 2] for i in range(len(clean) - 1)}


def verify_specs_deterministically(
    specs: list[Kansai100QuerySpec],
    *,
    courses: list[dict[str, Any]],
) -> dict[str, Any]:
    """一次コーパスのみを用いて 100 問仕様の整合性・多様性・メタデータ一致を検証する。"""
    by_code: dict[str, list[dict[str, Any]]] = {}
    by_sid: dict[str, dict[str, Any]] = {}
    for c in courses:
        code = str(c["course_code"])
        sid = str(c["syllabus_id"])
        by_code.setdefault(code, []).append(c)
        by_sid[sid] = c

    cat_counts = Counter(sp.category for sp in specs)
    issues: list[dict[str, Any]] = []
    per_question: dict[str, dict[str, Any]] = {}

    q_bigrams = [(sp.question_id, _bigrams(sp.question)) for sp in specs]
    for i, (qid_a, bg_a) in enumerate(q_bigrams):
        for qid_b, bg_b in q_bigrams[i + 1 :]:
            if bg_a and bg_b:
                jacc = len(bg_a & bg_b) / len(bg_a | bg_b)
                if jacc >= 0.78:
                    issues.append({"question_id": qid_a, "kind": "near_duplicate", "other": qid_b, "jaccard": round(jacc, 3)})

    for sp in specs:
        q_issues: list[str] = []
        if not sp.question.strip():
            q_issues.append("empty_question")
        if _LEAK_CODE_RE.search(sp.question):
            q_issues.append("numeric_code_leak_in_question")
        if sp.anchor_code and sp.anchor_code not in by_code:
            q_issues.append(f"unknown_anchor_code:{sp.anchor_code}")
        missing_rel = [c for c in sp.relevance_grades if c not in by_code]
        if missing_rel:
            q_issues.append(f"unknown_relevance_codes:{missing_rel[:3]}")
        if not sp.relevance_grades:
            q_issues.append("empty_relevance_grades")
        overlap = set(sp.forbidden_codes) & {c for c, g in sp.relevance_grades.items() if g >= 1}
        if overlap:
            q_issues.append(f"forbidden_overlaps_relevant:{sorted(overlap)}")
        missing_sids = [s for s in sp.expected_exact_syllabus_ids if s not in by_sid]
        if missing_sids:
            q_issues.append(f"unknown_syllabus_ids:{missing_sids[:3]}")

        # Cat2 メタデータの再現検証
        if sp.category == "cat2_metadata" and (sp.target_year or sp.target_semester or sp.target_term_schedule):
            recomputed = {
                str(c["course_code"])
                for c in courses
                if (not sp.target_year or match_year(str(c.get("year_range") or ""), sp.target_year))
                and (not sp.target_semester or match_semester(str(c.get("semester") or ""), sp.target_semester))
                and (not sp.target_term_schedule or sp.target_term_schedule in str(c.get("term_schedule") or ""))
            }
            if not set(sp.relevance_grades).issubset(recomputed):
                q_issues.append("cat2_metadata_mismatch_with_primary_corpus")

        per_question[sp.question_id] = {
            "status": "FAIL" if q_issues else "PASS",
            "issues": q_issues,
            "relevant_count": len(sp.relevance_grades),
            "grade2_count": sum(1 for g in sp.relevance_grades.values() if g == 2),
        }
        for msg in q_issues:
            issues.append({"question_id": sp.question_id, "kind": msg})

    return {
        "total_questions": len(specs),
        "category_counts": dict(cat_counts),
        "all_25x4_valid": (
            len(specs) == 100
            and all(cat_counts.get(c, 0) == 25 for c in ("cat1_semantic", "cat2_metadata", "cat3_prereq", "cat4_substitution"))
        ),
        "issue_count": len(issues),
        "issues": issues,
        "per_question": per_question,
    }


def run_llm_qualitative_audit(
    specs: list[Kansai100QuerySpec],
    *,
    courses: list[dict[str, Any]],
    model: str = DEFAULT_EVAL_AGENT_MODEL,
    batch_size: int = 10,
    client: Any | None = None,
) -> dict[str, dict[str, Any]]:
    by_code: dict[str, list[dict[str, Any]]] = {}
    by_sid: dict[str, dict[str, Any]] = {}
    for c in courses:
        by_code.setdefault(str(c["course_code"]), []).append(c)
        by_sid[str(c["syllabus_id"])] = c

    active_client = client or make_genai_client()
    results: dict[str, dict[str, Any]] = {}
    sys_inst = (
        "あなたは大学履修ベンチマークの品質監査員です。各質問文と想定正解科目リストを確認し、"
        "日本語の自然さ(1-5)、GT整合性(1-5)、コード/IDリーク有無(leakage_free)、"
        "判定(PASS/WARN/NEEDS_REVIEW)、短い監査コメントを出力してください。"
        "なお Cat2・Cat4 で expected_exact_syllabus_ids がある場合は特定の開講クラス・曜限の正解集合を示します。"
    )

    for start in range(0, len(specs), batch_size):
        chunk = specs[start : start + batch_size]
        payload = []
        for sp in chunk:
            if sp.expected_exact_syllabus_ids:
                gt_titles = [
                    f"{by_sid[sid]['course_code']}[{sid}]:{by_sid[sid]['subject_name']}({by_sid[sid].get('year_range')}/{by_sid[sid].get('semester')}/{by_sid[sid].get('term_schedule')})"
                    for sid in sp.expected_exact_syllabus_ids[:8]
                    if sid in by_sid
                ]
            else:
                gt_titles = [
                    f"{code}:{by_code[code][0]['subject_name']}({by_code[code][0].get('year_range')}/{by_code[code][0].get('semester')}/{by_code[code][0].get('term_schedule')})"
                    for code in sorted(sp.relevance_grades)[:8]
                    if code in by_code
                ]
            payload.append(
                {
                    "question_id": sp.question_id,
                    "category": sp.category,
                    "question": sp.question,
                    "constraints": {
                        "year": sp.target_year,
                        "semester": sp.target_semester,
                        "term_schedule": sp.target_term_schedule,
                        "completed_codes": sp.completed_codes,
                        "forbidden_codes": sp.forbidden_codes,
                    },
                    "expected_criteria": sp.expected_criteria,
                    "gt_courses_preview": gt_titles,
                }
            )
        parsed, _ = _call_gemini_structured(
            active_client,
            model=model,
            temperature=0.0,
            system_instruction=sys_inst,
            prompt=json.dumps(payload, ensure_ascii=False, indent=2),
            schema=_QualitativeAuditBatch,
        )
        assert isinstance(parsed, _QualitativeAuditBatch)
        for item in parsed.items:
            results[item.question_id] = item.model_dump()
        print(f"[audit] {min(start + len(chunk), len(specs))}/{len(specs)} done", flush=True)
    return results


def _sql_and_cypher_for_spec(sp: Kansai100QuerySpec) -> tuple[str, str]:
    codes = sorted(sp.relevance_grades)
    codes_literal = ", ".join(f"'{c}'" for c in codes[:12]) or "'NONE'"
    if sp.category == "cat2_metadata":
        yr_cond = f"AND year_range LIKE '%{sp.target_year}%'" if sp.target_year else ""
        sem_cond = f"AND semester LIKE '%{sp.target_semester}%'" if sp.target_semester else ""
        sched_cond = f"AND term_schedule LIKE '%{sp.target_term_schedule}%'" if sp.target_term_schedule else ""
        sql = (
            "SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule "
            f"FROM courses WHERE 1=1 {yr_cond} {sem_cond} {sched_cond} ORDER BY course_code, syllabus_id;"
        )
        cypher = (
            f"MATCH (c:Course) WHERE c.course_code IN [{codes_literal}] "
            "RETURN c.syllabus_id, c.course_code, c.name, c.year_range, c.semester, c.term_schedule;"
        )
        return sql, cypher

    if sp.category == "cat3_prereq":
        sql = (
            f"SELECT syllabus_id, course_code, subject_name, year_range, semester FROM courses "
            f"WHERE course_code IN [{codes_literal}] ORDER BY year_range, course_code;"
        ).replace("[", "(").replace("]", ")")
        anchor = sp.anchor_code or ""
        cypher = (
            f"MATCH (c:Course {{course_code: '{anchor}'}})-[:BELONGS_TO_GROUP]->(g:CourseGroup) "
            "OPTIONAL MATCH (pre:CourseGroup)-[:PREREQUISITE_FOR*1..3]->(g) "
            "OPTIONAL MATCH (c)-[r:REQUIRES_PREREQUISITE]->(req:Course) "
            "RETURN c.name, g.group_id, collect(DISTINCT pre.group_id) AS prereq_groups, collect(DISTINCT req.name) AS direct_prereqs;"
        )
        return sql, cypher

    sql = (
        "SELECT syllabus_id, course_code, subject_name, class_name, year_range, semester, term_schedule "
        f"FROM courses WHERE course_code IN ({codes_literal}) ORDER BY course_code, syllabus_id;"
    )
    cypher = (
        f"MATCH (c:Course) WHERE c.course_code IN [{codes_literal}] "
        "OPTIONAL MATCH (c)-[:BELONGS_TO_GROUP]->(g:CourseGroup) "
        "RETURN c.syllabus_id, c.course_code, c.name, c.term_schedule, collect(DISTINCT g.group_id) AS groups;"
    )
    return sql, cypher


def render_verification_guide(
    specs: list[Kansai100QuerySpec],
    *,
    courses: list[dict[str, Any]],
    det_report: dict[str, Any],
    llm_audit: dict[str, dict[str, Any]] | None = None,
) -> str:
    by_code: dict[str, list[dict[str, Any]]] = {}
    for c in courses:
        by_code.setdefault(str(c["course_code"]), []).append(c)

    lines = [
        "# 関西大学 2026 実運用想定 100 問ベンチマーク 確認・DB 監査ドキュメント",
        "",
        "## 1. 全体サマリ",
        f"- 総問題数: **{det_report['total_questions']}** 問",
        f"- カテゴリ内訳: `{det_report['category_counts']}` (25×4 構成: `{det_report['all_25x4_valid']}`)",
        f"- 決定論的整合性エラー数: **{det_report['issue_count']}** 件",
        "",
        "### コンテナ経由での DB 直接確認コマンド例",
        "```powershell",
        "# PostgreSQL (cn-eval-pgvector)",
        'docker exec -it cn-eval-pgvector psql -U eval -d coursenavigator_eval',
        "# Neo4j cypher-shell (cn-eval-neo4j)",
        'docker exec -it cn-eval-neo4j cypher-shell -u neo4j -p eval_password_only',
        "```",
        "",
        "## 2. 問題別チェックリスト（GT 科目・妥当性監査・確認用 SQL/Cypher）",
        "",
    ]

    for sp in specs:
        det = det_report["per_question"].get(sp.question_id, {})
        qual = (llm_audit or {}).get(sp.question_id)
        gt_labels = [
            f"{code} ({by_code[code][0]['subject_name']} / grade={sp.relevance_grades[code]})"
            if code in by_code
            else f"{code} (grade={sp.relevance_grades[code]})"
            for code in sorted(sp.relevance_grades)[:8]
        ]
        sql, cypher = _sql_and_cypher_for_spec(sp)

        lines.extend(
            [
                f"### [{sp.question_id}] `{sp.category}` — Det: `{det.get('status')}`"
                + (f" | LLM Audit: `{qual['verdict']}` (自然さ={qual['naturalness_score']}/5, GT整合={qual['gt_alignment_score']}/5)" if qual else ""),
                f"- **質問文**: {sp.question}",
                f"- **制約**: `year={sp.target_year}`, `semester={sp.target_semester}`, `schedule={sp.target_term_schedule}`, `completed={sp.completed_codes}`, `forbidden={sp.forbidden_codes}`",
                f"- **期待 GT 科目 (最大8件表示 / 全{len(sp.relevance_grades)}件)**: {', '.join(gt_labels) or 'なし'}",
                f"- **完全一致 syllabus_id**: `{sp.expected_exact_syllabus_ids[:10]}`" if sp.expected_exact_syllabus_ids else "- **完全一致 syllabus_id**: (course_code 単位で判定)",
                f"- **評価基準ルーブリック**: {sp.expected_criteria}",
            ]
        )
        if det.get("issues"):
            lines.append(f"- **整合性警告**: `{det['issues']}`")
        if qual and qual.get("comment"):
            lines.append(f"- **監査コメント**: {qual['comment']}")
        lines.extend(
            [
                "<details><summary>DB 確認用 SQL / Cypher クエリ</summary>",
                "",
                "```sql",
                sql,
                "```",
                "",
                "```cypher",
                cypher,
                "```",
                "</details>",
                "",
            ]
        )
    return "\n".join(lines) + "\n"


def verify_and_write_guide(
    *,
    specs_path: Path = DEFAULT_SPECS_PATH,
    audit_json_path: Path = DEFAULT_AUDIT_JSON,
    guide_md_path: Path = DEFAULT_GUIDE_MD,
    with_llm_audit: bool = False,
    model: str = DEFAULT_EVAL_AGENT_MODEL,
) -> dict[str, Any]:
    raw = json.loads(specs_path.read_text("utf-8"))
    specs = [Kansai100QuerySpec.model_validate(item) for item in raw]
    bundle = load_kansai_bundle()

    det = verify_specs_deterministically(specs, courses=bundle.courses)
    llm_audit: dict[str, dict[str, Any]] | None = None
    if with_llm_audit:
        llm_audit = run_llm_qualitative_audit(specs, courses=bundle.courses, model=model)

    guide_md = render_verification_guide(
        specs,
        courses=bundle.courses,
        det_report=det,
        llm_audit=llm_audit,
    )
    audit_json_path.parent.mkdir(parents=True, exist_ok=True)
    guide_md_path.parent.mkdir(parents=True, exist_ok=True)
    report = {"deterministic": det, "llm_qualitative_audit": llm_audit}
    audit_json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")
    guide_md_path.write_text(guide_md, "utf-8")
    return {
        "total_questions": det["total_questions"],
        "issue_count": det["issue_count"],
        "audit_json": str(audit_json_path),
        "guide_md": str(guide_md_path),
        "llm_audited": len(llm_audit) if llm_audit else 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify 100-question specs and generate human DB verification guide.")
    parser.add_argument("--specs", type=Path, default=DEFAULT_SPECS_PATH)
    parser.add_argument("--audit-out", type=Path, default=DEFAULT_AUDIT_JSON)
    parser.add_argument("--guide-out", type=Path, default=DEFAULT_GUIDE_MD)
    parser.add_argument("--with-llm-audit", action="store_true")
    parser.add_argument("--model", type=str, default=DEFAULT_EVAL_AGENT_MODEL)
    args = parser.parse_args()

    res = verify_and_write_guide(
        specs_path=args.specs,
        audit_json_path=args.audit_out,
        guide_md_path=args.guide_out,
        with_llm_audit=args.with_llm_audit,
        model=args.model,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
