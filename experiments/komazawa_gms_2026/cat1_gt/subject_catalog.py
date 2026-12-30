"""153 non-seminar :Subject unified syllabus cards & 248 general :Course snapshot builder.

Grounded in Deep Research §1, §5, and §6 Phase 0-1:
- Excludes 7 selective :Seminar stages (基礎セミナー, 入門演習, 応用演習, 卒業研究; 134 offerings).
- Deduplicates 248 regular lecture/skill offerings into 153 logical :Subject cards.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from experiments.shared.paths import REPO_ROOT, resolve_komazawa_data_dir
from experiments.shared.run_lineage import init_run_dir, register_artifact

DEFAULT_KOMAZAWA_DIR = resolve_komazawa_data_dir() or (
    REPO_ROOT / "ingestion" / "data" / "parsed" / "university" / "komazawa" / "2026"
)
EXPERIMENT_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT_PATH = EXPERIMENT_DIR / "outputs" / "subject_catalog.json"

SEMINAR_PREFIXES: tuple[str, ...] = ("基礎セミナー", "入門演習", "応用演習", "卒業研究")


def is_seminar_name(name: str | None) -> bool:
    text = (name or "").strip()
    return any(text.startswith(p) for p in SEMINAR_PREFIXES)


class SubjectCard(BaseModel):
    subject_key: str
    name: str
    normalized_name: str
    req_type: str | None = None
    credits: float | None = None
    year_range: str | None = None
    group_labels: list[str] = Field(default_factory=list)
    instructors: list[str] = Field(default_factory=list)
    description: str = ""
    objectives: str = ""
    syllabus_ids: list[str] = Field(default_factory=list)
    offering_count: int = 0
    is_seminar: bool = False


class SubjectCatalog(BaseModel):
    university_code: str = "komazawa"
    academic_year: int = 2026
    total_subjects_all: int
    total_courses_all: int
    excluded_seminar_subjects: int
    excluded_seminar_courses: int
    non_seminar_subjects_count: int
    non_seminar_courses_count: int
    subjects: list[SubjectCard] = Field(default_factory=list)
    sid_to_subject_key: dict[str, str] = Field(default_factory=dict)
    seminar_sids: list[str] = Field(default_factory=list)


def _extract_instructors(course: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for inst in course.get("instructors") or []:
        if isinstance(inst, dict) and inst.get("name"):
            n = str(inst["name"]).strip()
            if n and n not in names:
                names.append(n)
        elif isinstance(inst, str) and inst.strip():
            n = inst.strip()
            if n not in names:
                names.append(n)
    return names


def build_subject_catalog(data_dir: Path = DEFAULT_KOMAZAWA_DIR) -> SubjectCatalog:
    """Build unified 153 non-seminar :Subject cards and sid -> subject_key mapping."""
    courses: list[dict[str, Any]] = json.loads(
        (data_dir / "gms_specialized_courses_detail.json").read_text("utf-8")
    )
    graph: dict[str, Any] = json.loads(
        (data_dir / "curriculum_group_graph.json").read_text("utf-8")
    )

    by_sid = {str(c["syllabus_id"]): c for c in courses}

    sid_to_groups: dict[str, list[str]] = defaultdict(list)
    for g in graph.get("groups", []):
        label = str(g.get("label") or "")
        for m in g.get("member_courses", []):
            sid = str(m.get("syllabus_id") or "")
            if sid and label and label not in sid_to_groups[sid]:
                sid_to_groups[sid].append(label)

    seminar_sids: set[str] = set()
    for sem in graph.get("seminars", []):
        for item in sem.get("courses", []):
            sid = str(item.get("syllabus_id") or "")
            if sid:
                seminar_sids.add(sid)
    for c in courses:
        if is_seminar_name(c.get("subject_name")):
            seminar_sids.add(str(c["syllabus_id"]))

    raw_subjects = graph.get("subjects", [])
    cards: list[SubjectCard] = []
    sid_to_subject_key: dict[str, str] = {}
    excluded_seminar_subjects = 0
    non_seminar_sids: set[str] = set()

    for sub in raw_subjects:
        skey = str(sub["subject_key"])
        sname = str(sub["name"])
        sids = [str(s) for s in sub.get("syllabus_ids", []) if str(s) in by_sid]
        sem_flag = is_seminar_name(sname) or (bool(sids) and all(s in seminar_sids for s in sids))
        for sid in sids:
            sid_to_subject_key[sid] = skey
        if sem_flag:
            excluded_seminar_subjects += 1
            continue

        non_seminar_sids.update(sids)
        group_labels: list[str] = []
        instructors: list[str] = []
        descriptions: list[str] = []
        objectives_list: list[str] = []
        year_ranges: list[str] = []

        for sid in sids:
            c = by_sid[sid]
            for gl in sid_to_groups.get(sid, []):
                if gl not in group_labels:
                    group_labels.append(gl)
            for inst in _extract_instructors(c):
                if inst not in instructors:
                    instructors.append(inst)
            desc = " ".join(str(c.get("description") or "").split())
            if desc and desc not in descriptions:
                descriptions.append(desc)
            obj = " ".join(str(c.get("objectives") or "").split())
            if obj and obj not in objectives_list:
                objectives_list.append(obj)
            yr = str(c.get("year_range") or "").strip()
            if yr and yr not in year_ranges:
                year_ranges.append(yr)

        cards.append(
            SubjectCard(
                subject_key=skey,
                name=sname,
                normalized_name=str(sub.get("normalized_name") or sname),
                req_type=sub.get("req_type"),
                credits=sub.get("credits"),
                year_range=" / ".join(year_ranges) if year_ranges else None,
                group_labels=group_labels,
                instructors=instructors,
                description=descriptions[0] if descriptions else "",
                objectives=objectives_list[0] if objectives_list else "",
                syllabus_ids=sids,
                offering_count=len(sids),
                is_seminar=False,
            )
        )

    return SubjectCatalog(
        university_code=str(graph.get("university_code") or "komazawa"),
        academic_year=int(graph.get("academic_year") or 2026),
        total_subjects_all=len(raw_subjects),
        total_courses_all=len(courses),
        excluded_seminar_subjects=excluded_seminar_subjects,
        excluded_seminar_courses=len(seminar_sids),
        non_seminar_subjects_count=len(cards),
        non_seminar_courses_count=len(non_seminar_sids),
        subjects=sorted(cards, key=lambda c: c.subject_key),
        sid_to_subject_key=sid_to_subject_key,
        seminar_sids=sorted(seminar_sids),
    )


def main(argv: list[str] | None = None, *, experiment_dir: Path = EXPERIMENT_DIR) -> None:
    parser = argparse.ArgumentParser(description="Build 153 non-seminar :Subject unified catalog.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_KOMAZAWA_DIR)
    parser.add_argument("--run-id", type=str, default=None, help="Run ID under runs/<run_id>/")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    run_dir = init_run_dir(experiment_dir, args.run_id) if args.run_id else None
    out_path = args.out or (run_dir / "outputs" / "subject_catalog.json" if run_dir else DEFAULT_OUTPUT_PATH)

    catalog = build_subject_catalog(args.data_dir)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(catalog.model_dump_json(indent=2), encoding="utf-8")
    if run_dir is not None:
        register_artifact(run_dir, "subject_catalog", out_path)
    print(
        f"Wrote subject catalog: {out_path} "
        f"(non_seminar_subjects={catalog.non_seminar_subjects_count}, "
        f"non_seminar_courses={catalog.non_seminar_courses_count}, "
        f"excluded_seminars={catalog.excluded_seminar_subjects}/{catalog.excluded_seminar_courses})"
    )


if __name__ == "__main__":
    main()
