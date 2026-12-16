"""Cross-experiment run isolation, SHA-256 manifest lineage, and promotion helpers.

Ensures every experiment run writes into `runs/<run_id>/{outputs,reports,runbook.md,run_manifest.json}`
and downstream experiments verify upstream artifact SHA-256 hashes before consuming them.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def init_run_dir(
    experiment_dir: Path,
    run_id: str,
    *,
    template_name: str = "runbook_template.md",
) -> Path:
    """Create `runs/<run_id>/{outputs,reports}` and copy `runbook_template.md` if absent."""
    run_dir = experiment_dir / "runs" / run_id
    (run_dir / "outputs").mkdir(parents=True, exist_ok=True)
    (run_dir / "reports").mkdir(parents=True, exist_ok=True)

    runbook_dst = run_dir / "runbook.md"
    template_src = experiment_dir / template_name
    if not runbook_dst.exists() and template_src.exists():
        shutil.copy2(template_src, runbook_dst)

    manifest_path = run_dir / "run_manifest.json"
    if not manifest_path.exists():
        manifest = {
            "experiment": experiment_dir.name,
            "run_id": run_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "in_progress",
            "upstream_dependencies": [],
            "artifacts": {},
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return run_dir


def register_artifact(
    run_dir: Path,
    artifact_name: str,
    artifact_path: Path,
    *,
    metadata: dict[str, Any] | None = None,
) -> str:
    """Record an output/report artifact and its SHA-256 hash into `run_manifest.json`."""
    manifest_path = run_dir / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text("utf-8"))
    digest = sha256_file(artifact_path)
    manifest["artifacts"][artifact_name] = {
        "path": str(artifact_path.relative_to(run_dir)).replace("\\", "/"),
        "sha256": digest,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        **(metadata or {}),
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return digest


def record_upstream_dependency(
    run_dir: Path,
    upstream_exp_dir: Path,
    artifact_name: str,
    *,
    upstream_run_id: str | None = None,
) -> Path:
    """Resolve an upstream artifact (explicit run_id or `promoted.json`), verify SHA-256, and record lineage."""
    if upstream_run_id is None:
        promoted_path = upstream_exp_dir / "promoted.json"
        if not promoted_path.exists():
            raise FileNotFoundError(
                f"No promoted.json found in {upstream_exp_dir}; pass upstream_run_id explicitly."
            )
        upstream_run_id = str(json.loads(promoted_path.read_text("utf-8"))["promoted_run_id"])

    up_run_dir = upstream_exp_dir / "runs" / upstream_run_id
    up_manifest = json.loads((up_run_dir / "run_manifest.json").read_text("utf-8"))
    if artifact_name not in up_manifest.get("artifacts", {}):
        raise KeyError(f"Artifact '{artifact_name}' not registered in {up_run_dir / 'run_manifest.json'}")

    entry = up_manifest["artifacts"][artifact_name]
    artifact_path = up_run_dir / entry["path"]
    actual_hash = sha256_file(artifact_path)
    expected_hash = entry["sha256"]
    if actual_hash != expected_hash:
        raise ValueError(
            f"SHA-256 mismatch for {artifact_path}: expected {expected_hash}, got {actual_hash}"
        )

    manifest_path = run_dir / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text("utf-8"))
    deps = [
        d
        for d in manifest.get("upstream_dependencies", [])
        if not (d.get("experiment") == upstream_exp_dir.name and d.get("artifact") == artifact_name)
    ]
    deps.append(
        {
            "experiment": upstream_exp_dir.name,
            "run_id": upstream_run_id,
            "artifact": artifact_name,
            "sha256": actual_hash,
            "verified_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    manifest["upstream_dependencies"] = deps
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return artifact_path


def promote_run(experiment_dir: Path, run_id: str) -> Path:
    """Mark a run as completed and promote it as the official upstream source in `promoted.json`."""
    run_dir = experiment_dir / "runs" / run_id
    manifest_path = run_dir / "run_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"run_manifest.json not found in {run_dir}")
    manifest = json.loads(manifest_path.read_text("utf-8"))
    manifest["status"] = "promoted"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    promoted = {
        "experiment": experiment_dir.name,
        "promoted_run_id": run_id,
        "promoted_at": datetime.now(timezone.utc).isoformat(),
        "artifacts": manifest.get("artifacts", {}),
    }
    promoted_path = experiment_dir / "promoted.json"
    promoted_path.write_text(json.dumps(promoted, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return promoted_path
