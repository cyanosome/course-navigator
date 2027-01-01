"""Unit tests for build_run_image.py and shared module isolation (no Docker/DB/LLM required)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from experiments.scripts.build_run_image import build_snapshot_plan
from experiments.shared import agent_metrics, retrieval_metrics, run_lineage, seed_metrics


def _init_fake_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "backend" / "src").mkdir(parents=True)
    (repo / "backend" / "src" / "app.py").write_text("VALUE = 1\n", encoding="utf-8")

    (repo / "experiments" / "shared").mkdir(parents=True)
    (repo / "experiments" / "shared" / "__init__.py").write_text("", encoding="utf-8")

    # Upstream run
    up_run = repo / "experiments" / "up_exp" / "runs" / "run_001"
    (up_run / "outputs").mkdir(parents=True)
    up_out = up_run / "outputs" / "gt.json"
    up_out.write_text('{"ok": true}\n', encoding="utf-8")
    up_hash = run_lineage.sha256_file(up_out)
    (up_run / "run_manifest.json").write_text(
        json.dumps(
            {
                "experiment": "up_exp",
                "run_id": "run_001",
                "artifacts": {"gt": {"path": "outputs/gt.json", "sha256": up_hash}},
                "upstream_dependencies": [],
            }
        ),
        encoding="utf-8",
    )

    # Target run
    tgt_exp = repo / "experiments" / "demo_exp"
    (tgt_exp / "runner.py").parent.mkdir(parents=True, exist_ok=True)
    (tgt_exp / "runner.py").write_text("print('hi')\n", encoding="utf-8")

    tgt_run = tgt_exp / "runs" / "run_002"
    (tgt_run / "outputs").mkdir(parents=True)
    tgt_out = tgt_run / "outputs" / "score.json"
    tgt_out.write_text('{"score": 1.0}\n', encoding="utf-8")
    tgt_hash = run_lineage.sha256_file(tgt_out)
    (tgt_run / "run_manifest.json").write_text(
        json.dumps(
            {
                "experiment": "demo_exp",
                "run_id": "run_002",
                "artifacts": {"score": {"path": "outputs/score.json", "sha256": tgt_hash}},
                "upstream_dependencies": [
                    {
                        "experiment": "up_exp",
                        "run_id": "run_001",
                        "artifact": "gt",
                        "sha256": up_hash,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    # Unrelated run (must NOT be staged)
    other_run = tgt_exp / "runs" / "run_999" / "outputs"
    other_run.mkdir(parents=True)
    (other_run / "old.json").write_text("{}\n", encoding="utf-8")

    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
    return repo


def test_shared_modules_do_not_depend_on_archived_experiments() -> None:
    assert callable(agent_metrics.score_agent_run)
    assert callable(retrieval_metrics.recall_at_k)
    assert callable(seed_metrics.compare_rates)


def test_build_snapshot_plan_stages_coupled_files_and_upstream_outputs(tmp_path: Path) -> None:
    repo = _init_fake_repo(tmp_path)
    staging = tmp_path / "staging"
    staging.mkdir()

    plan = build_snapshot_plan(
        repo_root=repo,
        experiment="demo_exp",
        run_id="run_002",
        base_tag="lock123",
        staging_root=staging,
    )

    assert plan["image_tag"] == "cn-eval-run:demo_exp-run_002"
    assert plan["base_image"] == "cn-eval-deps:lock123"
    assert "backend/src/app.py" in plan["files"]
    assert "experiments/demo_exp/runner.py" in plan["files"]
    assert "experiments/demo_exp/runs/run_002/outputs/score.json" in plan["files"]
    assert "experiments/up_exp/runs/run_001/outputs/gt.json" in plan["files"]
    assert "experiments/demo_exp/runs/run_999/outputs/old.json" not in plan["files"]
    assert plan["docker_cmd"][0] == "docker"


def test_build_snapshot_plan_rejects_forbidden_parsed_data(tmp_path: Path) -> None:
    repo = _init_fake_repo(tmp_path)
    bad_file = repo / "experiments" / "demo_exp" / "data" / "parsed" / "syllabus.json"
    bad_file.parent.mkdir(parents=True)
    bad_file.write_text('{"text": "secret"}\n', encoding="utf-8")

    staging = tmp_path / "staging"
    staging.mkdir()
    with pytest.raises(ValueError, match="Forbidden non-public data path"):
        build_snapshot_plan(
            repo_root=repo,
            experiment="demo_exp",
            run_id="run_002",
            base_tag="lock123",
            staging_root=staging,
        )


def test_build_snapshot_plan_rejects_tampered_upstream_artifact(tmp_path: Path) -> None:
    repo = _init_fake_repo(tmp_path)
    up_out = repo / "experiments" / "up_exp" / "runs" / "run_001" / "outputs" / "gt.json"
    up_out.write_text('{"ok": false}\n', encoding="utf-8")

    staging = tmp_path / "staging"
    staging.mkdir()
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        build_snapshot_plan(
            repo_root=repo,
            experiment="demo_exp",
            run_id="run_002",
            base_tag="lock123",
            staging_root=staging,
        )
