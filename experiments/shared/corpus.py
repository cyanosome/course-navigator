"""関西大学 2026 年度（1,029 科目）比較検証用の純粋コーパス読み込み・ハッシュ・類似度計算ヘルパー。"""

from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from experiments.shared.paths import REPO_ROOT, resolve_kansai_data_dir, resolve_komazawa_data_dir

EMBEDDING_DIMENSIONS = 768
EMBEDDING_MODEL = "gemini-embedding-001"
EVAL_EMBEDDING_TABLE = "eval_kansai_embeddings"
EVAL_QUERY_EMBEDDING_TABLE = "eval_kansai_query_embeddings"
FULLTEXT_INDEX = "eval_kansai_fulltext"
VECTOR_INDEX = "course_embedding_index"

DIRECT_PREREQ_RULES = (
    {
        "target_name": "特別研究２",
        "prereq_name": "特別研究１",
        "rule": "「特別研究Ⅱ」を履修するには、「特別研究Ⅰ」を修得していること。",
    },
    {
        "target_name": "特別研究１",
        "prereq_name": "化学工学実験",
        "rule": "特別研究着手要件：「化学工学実験」を修得していること。",
    },
    {
        "target_name": "特別研究１",
        "prereq_name": "有機化学実験",
        "rule": "特別研究着手要件：「有機化学実験」を修得していること。",
    },
)


def default_data_dir() -> Path:
    env_dir = os.getenv("EVAL_DATA_DIR") or os.getenv("KANSAI_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    univ = os.getenv("EVAL_UNIVERSITY", "kansai").strip().lower()
    if univ == "komazawa":
        return resolve_komazawa_data_dir() or (
            REPO_ROOT / "ingestion" / "data" / "parsed" / "university" / "komazawa" / "2026"
        )
    if univ == "kansai":
        return resolve_kansai_data_dir()
    return REPO_ROOT / "ingestion" / "data" / "parsed" / "university" / univ / "2026"


@dataclass(frozen=True)
class KansaiCorpusBundle:
    courses: list[dict[str, Any]]
    embeddings_meta: dict[str, Any]
    embeddings_by_sid: dict[str, dict[str, Any]]
    curriculum_graph: dict[str, Any]
    bulletin_requirements: dict[str, Any]


def load_kansai_bundle(data_dir: Path | None = None) -> KansaiCorpusBundle:
    root = data_dir or default_data_dir()
    courses_file = root / "gms_specialized_courses_detail.json"
    if not courses_file.exists():
        courses_file = root / "courses_detail.json"
    req_file = root / "bulletin_gms_requirements.json"
    if not req_file.exists():
        req_file = root / "bulletin_cee_requirements.json"
    courses = json.loads(courses_file.read_text("utf-8"))
    emb_json = json.loads((root / "course_embeddings.json").read_text("utf-8"))
    graph_json = json.loads((root / "curriculum_group_graph.json").read_text("utf-8"))
    req_json = json.loads(req_file.read_text("utf-8"))
    return KansaiCorpusBundle(
        courses=courses,
        embeddings_meta={
            "model": emb_json.get("model"),
            "dimension": emb_json.get("dimension"),
            "count": emb_json.get("count"),
        },
        embeddings_by_sid={str(k): v for k, v in emb_json["courses"].items()},
        curriculum_graph=graph_json,
        bulletin_requirements=req_json,
    )


def canonical_sha256(value: object) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def l2_normalize(vec: Sequence[float]) -> list[float]:
    vals = [float(x) for x in vec]
    norm = math.sqrt(math.sumprod(vals, vals))
    if norm == 0.0:
        raise ValueError("Zero-norm embedding cannot be normalized")
    return [x / norm for x in vals]


def vector_literal(vec: Sequence[float]) -> str:
    return "[" + ",".join(repr(float(x)) for x in vec) + "]"


def compute_similarity_pairs(
    embeddings_by_sid: Mapping[str, Mapping[str, Any]],
    threshold: float = 0.70,
    top_k: int = 5,
    model_name: str = EMBEDDING_MODEL,
) -> list[dict[str, Any]]:
    """Pure-Python equivalent of ingestion SimilarityEdgeLoader.compute_similarity_pairs."""
    sids = sorted(embeddings_by_sid.keys())
    normed_vecs = [l2_normalize(embeddings_by_sid[sid]["embedding"]) for sid in sids]
    n = len(sids)
    pairs: list[dict[str, Any]] = []
    for i in range(n):
        vi = normed_vecs[i]
        scored: list[tuple[float, int]] = []
        for j in range(n):
            if i == j:
                continue
            sim = math.sumprod(vi, normed_vecs[j])
            if sim >= threshold:
                scored.append((sim, j))
        scored.sort(key=lambda item: (-item[0], item[1]))
        for sim, j in scored[:top_k]:
            pairs.append(
                {
                    "source_id": sids[i],
                    "target_id": sids[j],
                    "score": round(float(sim), 4),
                    "model": model_name,
                }
            )
    return pairs
