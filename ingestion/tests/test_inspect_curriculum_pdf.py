"""Unit & verification tests for URL curriculum fetcher and GMS PDF structural inspector."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.fetchers.komazawa.fetch_curriculum import fetch_curriculum_by_url, resolve_url_target
from src.transformers.komazawa.inspect_curriculum_pdf import (
    DEFAULT_PDF_PATH,
    inspect_gms_curriculum_pdf,
    render_inspection_report,
)


def test_resolve_url_target_known_and_custom():
    known = resolve_url_target("https://www.komazawa-u.ac.jp/campuslife/files/2026_21.pdf")
    assert known["id"] == "gms_global_media"
    assert known["name"] == "2026_21.pdf"

    custom = resolve_url_target("https://example.com/path/test_doc.pdf")
    assert custom["name"] == "test_doc.pdf"
    assert custom["category"] == "curriculum"

    with pytest.raises(ValueError):
        resolve_url_target("https://example.com/not_a_pdf.html")


def test_fetch_curriculum_by_url_writes_canonical_path_and_manifest(monkeypatch, tmp_path: Path):
    def _fake_download(url: str, dest_path: Path, client: object) -> bool:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_bytes(b"%PDF-1.4 fake gms pdf")
        return True

    monkeypatch.setattr("src.fetchers.komazawa.fetch_curriculum.download_file", _fake_download)

    rec = fetch_curriculum_by_url(
        "https://www.komazawa-u.ac.jp/campuslife/files/2026_21.pdf",
        base_dir=tmp_path,
    )
    expected_pdf = tmp_path / "curriculum" / "2026_21.pdf"
    assert expected_pdf.is_file()
    assert rec["dest_path"] == str(expected_pdf)
    assert rec["size_bytes"] > 0

    manifest = json.loads((tmp_path / "curriculum" / "manifest.json").read_text("utf-8"))
    assert len(manifest) == 1
    assert manifest[0]["id"] == "gms_global_media"
    assert manifest[0]["name"] == "2026_21.pdf"


@pytest.mark.skipif(not DEFAULT_PDF_PATH.exists(), reason="Real 2026_21.pdf not present locally")
def test_inspect_real_gms_curriculum_pdf():
    data = inspect_gms_curriculum_pdf(DEFAULT_PDF_PATH, courses_detail_path=None)
    assert data["geometry"]["pages"] == 1
    assert data["geometry"]["lines"] == 0
    assert data["geometry"]["curves"] == 0
    assert data["geometry"]["rects"] > 100
    assert data["table_rows"] >= 120
    assert data["table_cols"] == 14
    assert data["table_extracted_count"] >= 145
    assert all(r["section_header"] for r in data["records"])
    assert all(r["tier"] for r in data["records"])

    md = render_inspection_report(data)
    assert "ノード・エッジ設計の決定" in md
    assert "選択必修①" in md
