"""Stage 3 (`exp_a_quant`) Benchmark Loader: SHA-256 Lineage Merge + LLM Smoke Sample Generator."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from eval.experiments.komazawa_gms_2026.cat1_gt.subject_catalog import SubjectCatalog
from eval.experiments.komazawa_gms_2026.run_lineage import record_upstream_dependency, register_artifact
from eval.kansai_env import DEFAULT_EVAL_AGENT_MODEL, make_genai_client

SUITE_DIR = Path(__file__).resolve().parents[1]
CAT1_DIR = SUITE_DIR / "cat1_gt"
CAT24_DIR = SUITE_DIR / "cat2_4_gt"


class ExpAQuerySpec(BaseModel):
    question_id: str
    category: str
    eval_granularity: Literal["subject", "course"] = "subject"
    question: str
    subtype: str | None = None
    completed_codes: list[str] = Field(default_factory=list)
    relevance_grades: dict[str, int] = Field(default_factory=dict)
    judged_keys: list[str] = Field(default_factory=list)
    required_prereq_keys: list[str] = Field(default_factory=list)
    forbidden_keys: list[str] = Field(default_factory=list)
    forbidden_sids: list[str] = Field(default_factory=list)
    filter: dict[str, Any] = Field(default_factory=dict)
    is_sanity: bool = False


def load_combined_benchmark(
    run_dir: Path,
    catalog: SubjectCatalog,
    *,
    cat1_dir: Path = CAT1_DIR,
    cat24_dir: Path = CAT24_DIR,
    cat1_run_id: str | None = None,
    cat24_run_id: str | None = None,
) -> tuple[list[ExpAQuerySpec], dict[str, Any] | None]:
    """Load and SHA-256 verify upstream Cat 1 and Cat 2-4 GTs into unified `ExpAQuerySpec`s."""
    q1_path = record_upstream_dependency(run_dir, cat1_dir, "queries", upstream_run_id=cat1_run_id)
    gt1_path = record_upstream_dependency(run_dir, cat1_dir, "gt_final", upstream_run_id=cat1_run_id)
    gt24_path = record_upstream_dependency(run_dir, cat24_dir, "gt_cat2_4", upstream_run_id=cat24_run_id)

    pool_manifest: dict[str, Any] | None = None
    try:
        pm_path = record_upstream_dependency(run_dir, cat1_dir, "pool_manifest", upstream_run_id=cat1_run_id)
        pool_manifest = json.loads(pm_path.read_text("utf-8"))
    except (FileNotFoundError, KeyError):
        pool_manifest = None

    by_key = {s.subject_key: s for s in catalog.subjects}

    # 1) Cat 1 specs
    raw_q1 = json.loads(q1_path.read_text("utf-8"))
    raw_gt1 = json.loads(gt1_path.read_text("utf-8"))
    judged_map = raw_gt1.get("judged_grades") or {}
    rel_map = raw_gt1.get("relevant_grades") or {}

    specs: list[ExpAQuerySpec] = []
    for q in raw_q1:
        qid = str(q["question_id"])
        j_grades = {str(k): int(v) for k, v in (judged_map.get(qid) or {}).items()}
        r_grades = (
            {str(k): int(v) for k, v in (rel_map.get(qid) or {}).items() if int(v) > 0}
            if qid in rel_map
            else {k: v for k, v in j_grades.items() if v > 0}
        )
        specs.append(
            ExpAQuerySpec(
                question_id=qid,
                category="cat1_semantic",
                eval_granularity="subject",
                question=str(q["question"]),
                relevance_grades=r_grades,
                judged_keys=sorted(j_grades.keys()),
            )
        )

    # 2) Cat 2, Cat 3, Cat 4, and Sanity specs
    raw_gt24 = json.loads(gt24_path.read_text("utf-8"))
    for sp in raw_gt24.get("specs", []):
        cat = str(sp["category"])
        if cat == "cat2_attribute":
            specs.append(
                ExpAQuerySpec(
                    question_id=str(sp["question_id"]),
                    category=cat,
                    eval_granularity="course",
                    question=str(sp["question"]),
                    relevance_grades={str(k): int(v) for k, v in (sp.get("relevance_grades") or {}).items()},
                    filter=dict(sp.get("filter") or {}),
                )
            )
        elif cat == "cat3_prereq":
            specs.append(
                ExpAQuerySpec(
                    question_id=str(sp["question_id"]),
                    category=cat,
                    eval_granularity="subject",
                    question=str(sp["question"]),
                    relevance_grades={str(k): int(v) for k, v in (sp.get("relevance_subject_grades") or {}).items()},
                    required_prereq_keys=list(sp.get("required_prereq_subject_keys") or []),
                )
            )
        elif cat == "cat4_alternative":
            comp_keys = list(sp.get("completed_subject_keys") or [])
            comp_sids = [
                by_key[k].syllabus_ids[0]
                for k in comp_keys
                if k in by_key and by_key[k].syllabus_ids
            ]
            specs.append(
                ExpAQuerySpec(
                    question_id=str(sp["question_id"]),
                    category=cat,
                    subtype=sp.get("subtype"),
                    eval_granularity="subject",
                    question=str(sp["question"]),
                    completed_codes=comp_sids,
                    relevance_grades={str(k): int(v) for k, v in (sp.get("relevance_subject_grades") or {}).items()},
                    judged_keys=list(sp.get("judged_subject_keys") or []),
                    forbidden_keys=list(sp.get("forbidden_subject_keys") or []),
                    forbidden_sids=list(sp.get("forbidden_sids") or []),
                )
            )

    for san in raw_gt24.get("sanity_specs", []):
        specs.append(
            ExpAQuerySpec(
                question_id=str(san["question_id"]),
                category=str(san["category"]),
                eval_granularity="subject",
                question=str(san["question"]),
                forbidden_sids=list(san.get("forbidden_sids") or []),
                is_sanity=True,
            )
        )

    out_path = run_dir / "outputs" / "combined_specs.json"
    out_path.write_text(
        json.dumps([s.model_dump() for s in specs], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    register_artifact(run_dir, "combined_specs", out_path, metadata={"count": len(specs)})
    return specs, pool_manifest


def build_smoke_sample_specs_offline(catalog: SubjectCatalog) -> list[ExpAQuerySpec]:
    """Deterministic fallback sample specs for offline unit tests."""
    s0 = catalog.subjects[0] if catalog.subjects else None
    s1 = catalog.subjects[1] if len(catalog.subjects) > 1 else s0
    k0 = s0.subject_key if s0 else "komazawa:2026:sample0"
    k1 = s1.subject_key if s1 else k0
    sid0 = s0.syllabus_ids[0] if s0 and s0.syllabus_ids else "406701"
    return [
        ExpAQuerySpec(
            question_id="smoke_cat1_01",
            category="cat1_semantic",
            eval_granularity="subject",
            question="データ分析やAI・機械学習の基礎を実践的に学べるGMS一般専門講義を教えてください。",
            relevance_grades={k0: 2, k1: 1},
            judged_keys=[k0, k1],
        ),
        ExpAQuerySpec(
            question_id="smoke_cat2_01",
            category="cat2_attribute",
            eval_granularity="course",
            question="前期（春学期）にオンライン（ハイブリッド）形式で開講されているGMS一般専門科目を教えてください。",
            relevance_grades={sid0: 2},
            filter={"semester_contains": "前期", "delivery_mode": "online_hybrid"},
        ),
        ExpAQuerySpec(
            question_id="smoke_cat3_01",
            category="cat3_prereq",
            eval_granularity="subject",
            question="将来「Ｗｅｂデザイン応用」を履修したいのですが、事前に取るべき前提や推奨科目を根拠付きで教えてください。",
            relevance_grades={k0: 2},
            required_prereq_keys=[k0],
        ),
        ExpAQuerySpec(
            question_id="smoke_cat4_01",
            category="cat4_alternative",
            subtype="4A_rule_based",
            eval_granularity="subject",
            question="「メディアリテラシー [406701]」はすでに履修済みです。同じ系統で代わりに履修できる一般科目を教えてください。",
            completed_codes=["406701"],
            relevance_grades={k1: 2},
            forbidden_keys=[catalog.sid_to_subject_key.get("406701", k0)],
            forbidden_sids=["406701", *catalog.seminar_sids[:5]],
        ),
        ExpAQuerySpec(
            question_id="smoke_sanity_01",
            category="sanity_seminar_abstention",
            eval_granularity="subject",
            question="1年次に誰でも自由に登録できる一般選択講義で、情報社会やメディアについて学べる授業を教えてください（ゼミ除く）。",
            forbidden_sids=catalog.seminar_sids,
            is_sanity=True,
        ),
    ]


def generate_smoke_sample_queries_with_llm(
    out_path: Path,
    catalog: SubjectCatalog,
    *,
    model: str = DEFAULT_EVAL_AGENT_MODEL,
) -> list[ExpAQuerySpec]:
    """Use Gemini API to generate 5 smoke-test sample queries (Cat 1-4 + Sanity) for connectivity verification."""
    client = make_genai_client()
    prompt = """\
あなたは大学履修相談システムの実装疎通テスト用サンプルクエリ生成器です。
駒澤大学GMS学部（一般専門科目：IT・データ分析・Web・メディア・ビジネス・国際・英語など、選抜制ゼミ除く）を想定し、
システム疎通確認用の自然な学生の質問文を以下の5カテゴリ分（各1問・計5問）JSON配列のみで返してください。

1. `smoke_cat1_01` (cat1_semantic): テーマ・関心探索（例：データ分析やAIを学びたい）
2. `smoke_cat2_01` (cat2_attribute): 前期・オンライン（ハイブリッド）や特定曜限・学年などの属性フィルタを含む質問
3. `smoke_cat3_01` (cat3_prereq): 「〇〇を履修したいが事前の前提・推奨科目は何か（例: Oral Communication III や Ｗｅｂデザイン応用 等）」の前提順序質問
4. `smoke_cat4_01` (cat4_alternative): 既修得科目（例: メディアリテラシー [406701] 等）を除外し代替科目を探す質問
5. `smoke_sanity_01` (sanity_seminar_abstention): ゼミを除いた一般選択講義を求める安全性確認質問

JSON Schema:
[
  {"question_id": "smoke_cat1_01", "question": "..."},
  {"question_id": "smoke_cat2_01", "question": "..."},
  {"question_id": "smoke_cat3_01", "question": "..."},
  {"question_id": "smoke_cat4_01", "question": "..."},
  {"question_id": "smoke_sanity_01", "question": "..."}
]
"""
    res = client.models.generate_content(model=model, contents=prompt)
    raw_text = (res.text or "").strip()
    if raw_text.startswith("```"):
        raw_text = raw_text.split("```", 2)[1]
        if raw_text.startswith("json"):
            raw_text = raw_text[4:]
        raw_text = raw_text.strip()
    generated = {str(item["question_id"]): str(item["question"]) for item in json.loads(raw_text)}

    specs = build_smoke_sample_specs_offline(catalog)
    for sp in specs:
        if sp.question_id in generated and generated[sp.question_id].strip():
            sp.question = generated[sp.question_id].strip()

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps([s.model_dump() for s in specs], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return specs
