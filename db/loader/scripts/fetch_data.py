"""Fetch curated parsed data archive from private GitHub Releases into db/loader/data/parsed/."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

LOADER_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = LOADER_ROOT / "data"
PARSED_DIR = DATA_DIR / "parsed"
DEFAULT_REPO = os.getenv("INGESTION_DATA_REPO", "cyanosome/course-navigator-ingestion")


def _verify_sha256(archive_path: Path, sha_path: Path) -> None:
    expected = sha_path.read_text(encoding="utf-8").strip().split()[0].lower()
    digest = hashlib.sha256()
    with archive_path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    actual = digest.hexdigest().lower()
    if actual != expected:
        raise RuntimeError(f"SHA-256 mismatch for {archive_path.name}: expected {expected}, got {actual}")


def fetch_and_extract(*, repo: str, tag: str | None, clean: bool) -> None:
    if shutil.which("gh") is None:
        raise RuntimeError("GitHub CLI ('gh') is required to fetch private release assets.")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        cmd = ["gh", "release", "download"]
        if tag:
            cmd.append(tag)
        cmd.extend(["--repo", repo, "--pattern", "parsed-data-*.tar.gz*", "--dir", str(tmp_dir)])
        print(f"Running: {' '.join(cmd)}")
        proc = subprocess.run(cmd, check=False, text=True, capture_output=True)
        if proc.returncode != 0:
            raise RuntimeError(
                f"Failed to download release asset from {repo} (tag={tag or 'latest'}):\n{proc.stderr.strip()}"
            )

        archives = sorted(tmp_dir.glob("parsed-data-*.tar.gz"))
        if not archives:
            raise FileNotFoundError(f"No parsed-data-*.tar.gz found in {tmp_dir}")
        archive = archives[0]
        sha_file = tmp_dir / f"{archive.name}.sha256"
        if sha_file.exists():
            _verify_sha256(archive, sha_file)
            print(f"Verified SHA-256 for {archive.name}")

        if clean and PARSED_DIR.exists():
            for child in PARSED_DIR.iterdir():
                if child.name == ".gitkeep":
                    continue
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()

        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive, "r:gz") as tf:
            tf.extractall(DATA_DIR, filter="data")
        print(f"Extracted {archive.name} into {PARSED_DIR}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch parsed course data from GitHub Releases.")
    parser.add_argument("--repo", default=DEFAULT_REPO, help=f"GitHub repository (default: {DEFAULT_REPO})")
    parser.add_argument("--tag", default=None, help="Release tag (default: latest release)")
    parser.add_argument("--no-clean", action="store_true", help="Do not clean existing db/loader/data/parsed before extract")
    args = parser.parse_args()

    try:
        fetch_and_extract(repo=args.repo, tag=args.tag, clean=not args.no_clean)
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
