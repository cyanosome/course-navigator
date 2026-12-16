"""Tests for Stage 2 (cat2_4_gt): Cat 2, Cat 3, Cat 4 (4-A/4-B), Sanity Checks & Lineage."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from experiments.exp04_komazawa_gms_2026.cat1_gt.subject_catalog import (
    DEFAULT_KOMAZAWA_DIR,
    build_subject_catalog,
)
from experiments.exp04_komazawa_gms_2026.cat2_4_gt import pipeline
from experiments.exp04_komazawa_gms_2026.cat2_4_gt.cat2_builder import build_cat2_specs
from experiments.exp04_komazawa_gms_2026.cat2_4_gt.cat3_builder import (
    build_cat3_specs,
    render_cat3_implicit_prereq_audit_html,
)
from experiments.exp04_komazawa_gms_2026.cat2_4_gt.cat4_builder import build_cat4_and_sanity_specs


@pytest.mark.skipif(
    not (DEFAULT_KOMAZAWA_DIR / "gms_specialized_courses_detail.json").exists(),
    reason="Komazawa parsed data not present",
)
def test_cat2_builder_non_empty_no_seminar_and_sql_cypher_specs() -> None:
    courses = json.loads((DEFAULT_KOMAZAWA_DIR / "gms_specialized_courses_detail.json").read_text("utf-8"))
    reqs = json.loads((DEFAULT_KOMAZAWA_DIR / "bulletin_gms_requirements.json").read_text("utf-8"))
    catalog = build_subject_catalog(DEFAULT_KOMAZAWA_DIR)
    sem_sids = set(catalog.seminar_sids)

    specs = build_cat2_specs(courses, reqs)
    assert len(specs) == 25
    for sp in specs:
        assert sp["eval_granularity"] == "course"
        assert 2 <= len(sp["relevance_grades"]) <= 15
        assert not (set(sp["relevance_grades"].keys()) & sem_sids)
        assert "SELECT DISTINCT c.syllabus_id FROM courses" in sp["sql_verification"]["query"]
        assert "NOT (c)-[:PART_OF_SEMINAR]->(:Seminar)" in sp["cypher_verification"]["query"]


@pytest.mark.skipif(
    not (DEFAULT_KOMAZAWA_DIR / "curriculum_group_graph.json").exists(),
    reason="Komazawa graph JSON not present",
)
def test_cat3_builder_subject_granularity_overrides_and_audit_html() -> None:
    graph = json.loads((DEFAULT_KOMAZAWA_DIR / "curriculum_group_graph.json").read_text("utf-8"))
    catalog = build_subject_catalog(DEFAULT_KOMAZAWA_DIR)
    valid_keys = {s.subject_key for s in catalog.subjects}

    specs = build_cat3_specs(catalog, graph)
    assert len(specs) == 25
    for sp in specs:
        assert sp["eval_granularity"] == "subject"
        assert set(sp["relevance_subject_grades"].keys()).issubset(valid_keys)
        assert len(sp["relevance_subject_grades"]) >= 1

    # Verify override injection
    extra_key = catalog.subjects[-1].subject_key
    specs_ov = build_cat3_specs(
        catalog,
        graph,
        overrides={"gms_cat3_01": {"add_subjects": {extra_key: 2}}},
    )
    assert specs_ov[0]["relevance_subject_grades"][extra_key] == 2

    audit_html = render_cat3_implicit_prereq_audit_html(specs, catalog)
    assert "Cat 3 一次シラバス暗黙前提監査" in audit_html
    assert "gms_cat3_01" in audit_html
    assert "cat3_overrides.json" in audit_html
    assert "exportOverrides()" in audit_html
    assert "filterCatalog(" in audit_html
    assert "updateGtSection(" in audit_html
    assert "syncPickerButtons(" in audit_html


@pytest.mark.skipif(
    not (DEFAULT_KOMAZAWA_DIR / "curriculum_group_graph.json").exists(),
    reason="Komazawa graph JSON not present",
)
def test_cat4_builder_4a_4b_exclusions_and_sanity() -> None:
    graph = json.loads((DEFAULT_KOMAZAWA_DIR / "curriculum_group_graph.json").read_text("utf-8"))
    catalog = build_subject_catalog(DEFAULT_KOMAZAWA_DIR)

    specs, manifest_4b, sanity = build_cat4_and_sanity_specs(catalog, graph)
    assert len(specs) == 25
    assert sum(1 for s in specs if s["subtype"] == "4A_rule_based") == 15
    assert sum(1 for s in specs if s["subtype"] == "4B_content_similar") == 10
    assert len(sanity) == 5

    for sp in specs:
        forb = set(sp["forbidden_subject_keys"])
        assert not (set(sp["eligible_subject_keys"]) & forb)
        assert not (set(sp["relevance_subject_grades"].keys()) & forb)
        if sp["subtype"] == "4B_content_similar":
            pool_cands = set(manifest_4b["pools"][sp["question_id"]]["candidate_keys_shuffled"])
            assert not (pool_cands & forb)


@pytest.mark.skipif(
    not (DEFAULT_KOMAZAWA_DIR / "gms_specialized_courses_detail.json").exists(),
    reason="Komazawa parsed data not present",
)
def test_cat2_4_pipeline_run_id_finalize_and_promote(tmp_path: Path) -> None:
    exp_dir = tmp_path / "cat2_4_gt"
    exp_dir.mkdir()
    (exp_dir / "runbook_template.md").write_text("# Stage 2 Runbook\n", encoding="utf-8")

    pipeline.main(["--run-id", "run_01", "--finalize", "--promote"], experiment_dir=exp_dir)
    run_dir = exp_dir / "runs" / "run_01"
    assert (run_dir / "runbook.md").exists()
    assert (run_dir / "outputs" / "gt_cat2_4.json").exists()
    assert (run_dir / "outputs" / "cat3_implicit_prereq_audit.html").exists()
    assert (run_dir / "outputs" / "cat4b_blind_annotation.html").exists()
    assert (exp_dir / "promoted.json").exists()

    gt = json.loads((run_dir / "outputs" / "gt_cat2_4.json").read_text("utf-8"))
    assert len(gt["specs"]) == 75
    assert len(gt["sanity_specs"]) == 5
