"""Build or dry-run a coupled experiment Run snapshot Docker image (ADR-0026).

Layer 1 (`experiments/Dockerfile.base`) holds only third-party Python dependencies.
Layer 2 (`experiments/Dockerfile.run`) bundles the exact coupled snapshot:
  - backend/src/
  - experiments/shared/
  - experiments/<experiment>/ (code/specs, excluding unrelated runs/)
  - experiments/<experiment>/runs/<run_id>/
  - verified upstream runs/<upstream_run_id>/outputs/

Raw/parsed syllabus data (`data/parsed/`, `data/raw/`) is strictly forbidden.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from experiments.shared.run_lineage import sha256_file

FORBIDDEN_PARTS = frozenset({"parsed", "raw"})
IGNORED_DIR_NAMES = frozenset({"__pycache__", ".pytest_cache", ".venv", ".git"})


def _hash_tree(root: Path) -> str:
    """Compute a deterministic SHA-256 digest over all files under `root`."""
    h = hashlib.sha256()
    if not root.exists():
        return h.hexdigest()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        if any(part in IGNORED_DIR_NAMES for part in path.parts):
            continue
        rel = path.relative_to(root).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(sha256_file(path).encode("ascii"))
        h.update(b"\n")
    return h.hexdigest()


def _assert_no_forbidden_data(rel_path: Path) -> None:
    """Reject paths containing syllabus raw/parsed data."""
    parts = rel_path.parts
    if "data" in parts and any(part in FORBIDDEN_PARTS for part in parts):
        raise ValueError(f"Forbidden non-public data path detected: {rel_path.as_posix()}")


def _copy_tree_filtered(
    src: Path,
    dst: Path,
    *,
    exclude_rel_prefixes: tuple[str, ...] = (),
    collected: list[str],
    repo_root: Path,
) -> None:
    if not src.exists():
        return
    for item in sorted(src.rglob("*")):
        if not item.is_file():
            continue
        if any(part in IGNORED_DIR_NAMES for part in item.parts):
            continue
        rel_to_src = item.relative_to(src).as_posix()
        if any(rel_to_src == p or rel_to_src.startswith(p + "/") for p in exclude_rel_prefixes):
            continue
        rel_to_repo = item.relative_to(repo_root)
        _assert_no_forbidden_data(rel_to_repo)
        target = dst / item.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
        collected.append(rel_to_repo.as_posix())


def _resolve_git_sha(repo_root: Path, git_ref: str) -> str:
    res = subprocess.run(
        ["git", "rev-parse", git_ref],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    return res.stdout.strip()


def _verify_manifest_and_dependencies(
    repo_root: Path,
    experiment: str,
    run_id: str,
) -> tuple[Path, dict[str, Any], str, list[Path]]:
    exp_dir = repo_root / "experiments" / experiment
    run_dir = exp_dir / "runs" / run_id
    manifest_path = run_dir / "run_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"run_manifest.json not found: {manifest_path}")

    manifest_sha = sha256_file(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    # Verify own artifacts
    for name, entry in manifest.get("artifacts", {}).items():
        artifact_path = run_dir / entry["path"]
        if not artifact_path.exists():
            raise FileNotFoundError(f"Artifact '{name}' missing: {artifact_path}")
        actual = sha256_file(artifact_path)
        expected = entry["sha256"]
        if actual != expected:
            raise ValueError(f"Artifact '{name}' SHA-256 mismatch: expected {expected}, got {actual}")

    # Verify upstream dependencies
    upstream_dirs: list[Path] = []
    seen: set[Path] = set()
    for dep in manifest.get("upstream_dependencies", []):
        up_exp = dep["experiment"]
        up_run = dep["run_id"]
        up_art = dep["artifact"]
        expected = dep["sha256"]

        up_run_dir = repo_root / "experiments" / up_exp / "runs" / up_run
        up_manifest_path = up_run_dir / "run_manifest.json"
        if not up_manifest_path.exists():
            raise FileNotFoundError(f"Upstream manifest missing: {up_manifest_path}")
        up_manifest = json.loads(up_manifest_path.read_text(encoding="utf-8"))
        if up_art not in up_manifest.get("artifacts", {}):
            raise KeyError(f"Upstream artifact '{up_art}' missing in {up_manifest_path}")

        up_art_path = up_run_dir / up_manifest["artifacts"][up_art]["path"]
        actual = sha256_file(up_art_path)
        if actual != expected:
            raise ValueError(
                f"Upstream artifact '{up_exp}/{up_run}/{up_art}' SHA-256 mismatch: "
                f"expected {expected}, got {actual}"
            )
        outputs_dir = up_run_dir / "outputs"
        if outputs_dir.exists() and outputs_dir not in seen:
            seen.add(outputs_dir)
            upstream_dirs.append(outputs_dir)

    return run_dir, manifest, manifest_sha, upstream_dirs


def build_snapshot_plan(
    *,
    repo_root: Path,
    experiment: str,
    run_id: str,
    base_tag: str,
    git_ref: str = "HEAD",
    staging_root: Path,
) -> dict[str, Any]:
    """Verify manifest/dependencies, stage coupled snapshot files, and build plan metadata."""
    run_dir, _manifest, manifest_sha, upstream_dirs = _verify_manifest_and_dependencies(
        repo_root, experiment, run_id
    )
    git_sha = _resolve_git_sha(repo_root, git_ref)
    collected: list[str] = []

    # 1. Coupled backend/src/
    backend_src = repo_root / "backend" / "src"
    _copy_tree_filtered(
        backend_src,
        staging_root / "backend" / "src",
        collected=collected,
        repo_root=repo_root,
    )
    backend_src_sha = _hash_tree(staging_root / "backend" / "src")

    # 2. experiments/shared/
    _copy_tree_filtered(
        repo_root / "experiments" / "shared",
        staging_root / "experiments" / "shared",
        collected=collected,
        repo_root=repo_root,
    )

    # 3. Target experiment code (excluding all runs/)
    exp_dir = repo_root / "experiments" / experiment
    _copy_tree_filtered(
        exp_dir,
        staging_root / "experiments" / experiment,
        exclude_rel_prefixes=("runs",),
        collected=collected,
        repo_root=repo_root,
    )

    # 4. Target run directory
    _copy_tree_filtered(
        run_dir,
        staging_root / "experiments" / experiment / "runs" / run_id,
        collected=collected,
        repo_root=repo_root,
    )

    # 5. Verified upstream outputs/
    for up_out in upstream_dirs:
        rel = up_out.relative_to(repo_root)
        _copy_tree_filtered(
            up_out,
            staging_root / rel,
            collected=collected,
            repo_root=repo_root,
        )

    total_bytes = sum((staging_root / p).stat().st_size for p in collected if (staging_root / p).exists())
    image_tag = f"cn-eval-run:{experiment}-{run_id}"
    base_image = f"cn-eval-deps:{base_tag}"

    docker_cmd = [
        "docker",
        "build",
        "-f",
        str(repo_root / "experiments" / "Dockerfile.run"),
        "-t",
        image_tag,
        "--build-arg",
        f"BASE_IMAGE={base_image}",
        "--build-arg",
        f"GIT_SHA={git_sha}",
        "--build-arg",
        f"EXPERIMENT_NAME={experiment}",
        "--build-arg",
        f"RUN_ID={run_id}",
        "--build-arg",
        f"MANIFEST_SHA256={manifest_sha}",
        "--build-arg",
        f"BACKEND_SRC_SHA256={backend_src_sha}",
        str(staging_root.parent),
    ]

    return {
        "image_tag": image_tag,
        "base_image": base_image,
        "git_sha": git_sha,
        "experiment": experiment,
        "run_id": run_id,
        "manifest_sha256": manifest_sha,
        "backend_src_sha256": backend_src_sha,
        "file_count": len(collected),
        "total_bytes": total_bytes,
        "files": collected,
        "docker_cmd": docker_cmd,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or dry-run a coupled experiment Run Docker image.")
    parser.add_argument("--experiment", required=True, help="Experiment directory name under experiments/")
    parser.add_argument("--run-id", required=True, help="Target run ID under experiments/<exp>/runs/<run_id>/")
    parser.add_argument("--base-tag", required=True, help="Tag for cn-eval-deps:<base-tag>")
    parser.add_argument("--git-ref", default="HEAD", help="Git ref to record in image labels (default: HEAD)")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--dry-run", action="store_true", help="Verify and print staging plan without running Docker")
    args = parser.parse_args(argv)

    with tempfile.TemporaryDirectory(prefix="cn-eval-stage-") as tmp:
        staging_root = Path(tmp) / "staging"
        staging_root.mkdir(parents=True, exist_ok=True)
        plan = build_snapshot_plan(
            repo_root=args.repo_root.resolve(),
            experiment=args.experiment,
            run_id=args.run_id,
            base_tag=args.base_tag,
            git_ref=args.git_ref,
            staging_root=staging_root,
        )
        if args.dry_run:
            print(json.dumps(plan, ensure_ascii=False, indent=2))
            return 0
        subprocess.run(plan["docker_cmd"], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
