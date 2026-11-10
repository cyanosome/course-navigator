"""関西大学シラバス比較実験のコーパス接続・母集団一致検証・正規化モジュール。

本番・開発 DB（postgres / neo4j）への誤接続を防ぐため、実験専用コンテナ
（cn-eval-pgvector / cn-eval-neo4j）への接続のみを許可する安全ガードを備える。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import asyncpg
from neo4j import AsyncDriver

EXPECTED_COURSE_COUNT = 1029

# 稼働中コンテナ名への誤接続を防ぐ禁止ホスト名
_FORBIDDEN_PG_HOSTS = frozenset({"postgres", "localhost", "127.0.0.1"})
_FORBIDDEN_NEO4J_HOSTS = frozenset({"neo4j", "localhost", "127.0.0.1"})

# ベンチマーク記述（ローマ数字・履修系統図表記）から実 DB の全角数字・正式表記への変換辞書
_ROMAN_TO_FULLWIDTH = str.maketrans({"Ⅰ": "１", "Ⅱ": "２", "Ⅲ": "３", "Ⅳ": "４"})
_ASCII_TO_FULLWIDTH = str.maketrans({"1": "１", "2": "２", "3": "３", "4": "４"})

# 2026 年度開講シラバス 1,029 件に物理的に存在しない未開講科目（curriculum_group_graph.json でも syllabus_id=null）
UNOFFERED_2026_TITLES: frozenset[str] = frozenset(
    {
        "グリーンケミストリー",
        "エネルギー材料学",
        "品質管理",
    }
)

# 履修系統図の表記とシラバス DB の科目名表記の対応（表記揺れ補完）
TITLE_ALIASES: Mapping[str, tuple[str, ...]] = {
    "微分積分Ⅰ": ("数学を学ぶ（微分積分１）", "数学を学ぶ（微分積分演習１）"),
    "微分積分Ⅱ・演習Ⅱ": ("数学を学ぶ（微分積分２）", "数学を学ぶ（微分積分演習２）"),
    "特別研究": ("特別研究１", "特別研究２"),
}

# 学年数値 -> DB の year_range 表記（完全一致対象および範囲包含対象）
YEAR_TO_FULLWIDTH: Mapping[int, str] = {1: "１年次", 2: "２年次", 3: "３年次", 4: "４年次"}


@dataclass(frozen=True)
class EvalDbConfig:
    pg_host: str
    pg_port: int
    pg_name: str
    pg_user: str
    pg_password: str
    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str


def load_eval_db_config() -> EvalDbConfig:
    """実験専用 DB 接続設定を読み込む（本番コンテナへの誤接続を禁止）。"""
    pg_host = os.getenv("EVAL_DB_HOST", "cn-eval-pgvector").strip()
    if pg_host in _FORBIDDEN_PG_HOSTS:
        raise ValueError(f"安全ガード: EVAL_DB_HOST={pg_host!r} は本番またはホストであり使用できません")

    neo4j_uri = os.getenv("EVAL_NEO4J_URI", "bolt://cn-eval-neo4j:7687").strip()
    if any(f"//{h}:" in neo4j_uri or neo4j_uri.endswith(f"//{h}") for h in _FORBIDDEN_NEO4J_HOSTS):
        raise ValueError(f"安全ガード: EVAL_NEO4J_URI={neo4j_uri!r} は本番またはホストであり使用できません")

    return EvalDbConfig(
        pg_host=pg_host,
        pg_port=int(os.getenv("EVAL_DB_PORT", "5432")),
        pg_name=os.getenv("EVAL_DB_NAME", "coursenavigator_eval"),
        pg_user=os.getenv("EVAL_DB_USER", "eval"),
        pg_password=os.getenv("EVAL_DB_PASSWORD", "evalpassword"),
        neo4j_uri=neo4j_uri,
        neo4j_user=os.getenv("EVAL_NEO4J_USER", "neo4j"),
        neo4j_password=os.getenv("EVAL_NEO4J_PASSWORD", "evalpassword"),
    )


def normalize_course_title(title: str) -> str:
    """ローマ数字・半角数字を実 DB の全角数字表記に正規化する。"""
    cleaned = title.strip()
    cleaned = cleaned.translate(_ROMAN_TO_FULLWIDTH).translate(_ASCII_TO_FULLWIDTH)
    return cleaned


def resolve_title_candidates(title: str) -> tuple[str, ...]:
    """ベンチマーク表記から実 DB 上で照合すべき科目名候補タプルを返す。"""
    raw = title.strip()
    if raw in TITLE_ALIASES:
        return TITLE_ALIASES[raw]
    norm = normalize_course_title(raw)
    if norm != raw:
        return (norm, raw)
    return (raw,)


def build_course_embedding_text(row: Mapping[str, Any]) -> str:
    """ingestion/src/transformers/kansai/embedding_generator.py と同一形式の埋め込み文書を生成する。"""
    parts: list[str] = []
    subject_name = (row.get("subject_name") or "").strip()
    if subject_name:
        parts.append(f"【科目名】{subject_name}")

    subtitle = (row.get("subtitle") or "").strip()
    if subtitle:
        parts.append(f"【副題】{subtitle}")

    desc = (row.get("description") or "").strip()
    if desc:
        parts.append(f"【講義概要】\n{desc}")

    objs = (row.get("objectives") or "").strip()
    if objs:
        parts.append(f"【到達目標】\n{objs}")

    sessions = row.get("schedule_sessions") or []
    if isinstance(sessions, str):
        try:
            sessions = json.loads(sessions)
        except json.JSONDecodeError:
            sessions = []
    if isinstance(sessions, list):
        session_topics = [
            f"第{s.get('session_no', i + 1)}回: {s.get('theme', '')}"
            for i, s in enumerate(sessions)
            if isinstance(s, dict) and s.get("theme")
        ]
        if session_topics:
            parts.append("【主な講義計画】\n" + " / ".join(session_topics[:8]))

    return "\n\n".join(parts)


def year_matches(year_range: str | None, target_year: int | None) -> bool:
    """DB の year_range（例: '２年次', '１〜４年次'）が指定学年と適合するか判定する。

    Cat 2 の学年限定質問では主配当年次（例: '２年次'）の科目を抽出する。
    """
    if target_year is None:
        return True
    if not year_range:
        return False
    exact = YEAR_TO_FULLWIDTH.get(target_year)
    if exact and year_range.strip() == exact:
        return True
    return False


def term_matches(semester: str | None, target_term: str | None) -> bool:
    """DB の semester（例: '春', '秋', '通年', '春集'）が指定学期（例: '春学期'）に適合するか判定する。"""
    if not target_term:
        return True
    if not semester:
        return False
    s = semester.strip()
    if target_term.startswith("春"):
        return s.startswith("春") or s == "通年"
    if target_term.startswith("秋"):
        return s.startswith("秋") or s == "通年"
    return s == target_term


def matches_constraints(
    course_meta: Mapping[str, Any],
    constraints: Mapping[str, Any] | None,
) -> bool:
    """科目メタデータが QuerySpec.constraints（year, term など）を満たすか判定する。"""
    if not constraints:
        return True
    target_year = constraints.get("year")
    target_term = constraints.get("term")
    return year_matches(course_meta.get("year_range"), target_year) and term_matches(
        course_meta.get("semester"), target_term
    )


def canonical_sha256(value: object) -> str:
    """決定論的 SHA-256 ハッシュ。"""
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def verify_corpus_parity(
    pg_conn: asyncpg.Connection,
    neo_driver: AsyncDriver,
) -> dict[str, Any]:
    """PostgreSQL (courses) と Neo4j (Course) の syllabus_id 集合一致とシード除外を検証する。"""
    pg_rows = await pg_conn.fetch("SELECT syllabus_id, course_code, subject_name FROM courses ORDER BY syllabus_id")
    pg_ids = {str(r["syllabus_id"]) for r in pg_rows}

    async with neo_driver.session() as session:
        res = await session.run(
            "MATCH (c:Course) RETURN c.syllabus_id AS syllabus_id, c.code AS code, c.academic_year AS academic_year"
        )
        neo_rows = await res.data()

    neo_ids = {str(r["syllabus_id"]) for r in neo_rows if r.get("syllabus_id") is not None}
    seed_nodes = [r for r in neo_rows if r.get("syllabus_id") is None or (r.get("code") or "").startswith("GMS-")]

    intersection = pg_ids & neo_ids
    union = pg_ids | neo_ids
    jaccard = len(intersection) / len(union) if union else 0.0

    pg_only = sorted(pg_ids - neo_ids)
    neo_only = sorted(neo_ids - pg_ids)

    return {
        "pg_count": len(pg_ids),
        "neo_count": len(neo_ids),
        "neo_total_nodes": len(neo_rows),
        "intersection_count": len(intersection),
        "union_count": len(union),
        "jaccard": jaccard,
        "pg_only_sample": pg_only[:10],
        "neo_only_sample": neo_only[:10],
        "seed_leaks_count": len(seed_nodes),
        "seed_leaks_sample": seed_nodes[:5],
        "is_valid": (
            len(pg_ids) == EXPECTED_COURSE_COUNT
            and len(neo_ids) == EXPECTED_COURSE_COUNT
            and jaccard == 1.0
            and len(seed_nodes) == 0
        ),
        "pg_ids_sha256": canonical_sha256(sorted(pg_ids)),
        "neo_ids_sha256": canonical_sha256(sorted(neo_ids)),
    }
