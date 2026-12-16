"""Tests for Komazawa GMS handbook parser and 4-source specialized course transform."""

from __future__ import annotations

import pytest

from src.transformers.komazawa.gms_handbook_parser import (
    DEFAULT_PDF_PATH,
    _norm_title_clean,
    parse_gms_handbook,
)
from src.transformers.komazawa.gms_specialized_course_transform import (
    DEFAULT_CURRICULUM_JSON,
    DEFAULT_DETAIL_JSON,
    DEFAULT_SCHEDULE_JSON,
    _extract_elective_group,
    build_specialized_course_master,
)
from src.transformers.komazawa.title_normalizer import (
    classify_delivery_mode,
    expand_curriculum_range_title,
    normalize_komazawa_title,
)


def test_norm_title_clean_strips_star_and_discontinued() -> None:
    title, is_star, is_disc = _norm_title_clean("グローバルマネジメント ★")
    assert title == "グローバルマネジメント"
    assert is_star is True
    assert is_disc is False

    title2, is_star2, is_disc2 = _norm_title_clean("統計分析基礎 ※")
    assert title2 == "統計分析基礎"
    assert is_star2 is False
    assert is_disc2 is True


def test_extract_elective_group() -> None:
    assert _extract_elective_group("法律・政治・国際関係（選択必修①、4単位）") == "1"
    assert _extract_elective_group("情報（選択必修③、2単位）") == "3"
    assert _extract_elective_group("基礎1") is None


def test_title_normalizer_and_range_expansion() -> None:
    assert normalize_komazawa_title("Intanational Communication Ⅰ") == "internationalcommunicationi"
    assert normalize_komazawa_title("海外演習Ⅹ") == "海外演習x"
    expanded = expand_curriculum_range_title("海外演習実践講座Ⅰ～III")
    assert expanded == ["海外演習実践講座i", "海外演習実践講座ii", "海外演習実践講座iii"]


def test_classify_delivery_mode() -> None:
    assert classify_delivery_mode("オンライン（ハイブリッド）・◎予") == ("online_hybrid", True)
    assert classify_delivery_mode("オンライン（オンデマンド）・◎予") == ("online_ondemand", True)
    assert classify_delivery_mode("◎予") == ("face_to_face", False)
    assert classify_delivery_mode(None) == ("face_to_face", False)


@pytest.mark.skipif(not DEFAULT_PDF_PATH.exists(), reason="07.gms2026book1.pdf not downloaded")
def test_parse_real_gms_handbook() -> None:
    result = parse_gms_handbook(DEFAULT_PDF_PATH)
    s = result["summary"]
    assert result["total_pages"] == 112
    assert s["specialized_course_rows"] > 100
    assert s["req_type_counts"].get("elective_required", 0) == 20
    assert s["ineligible_old_course_rows"] > 30
    assert s["course_program_item_rows"] > 80
    assert s["explicit_prereq_count"] >= 5


@pytest.mark.skipif(
    not (
        DEFAULT_PDF_PATH.exists()
        and DEFAULT_CURRICULUM_JSON.exists()
        and DEFAULT_SCHEDULE_JSON.exists()
        and DEFAULT_DETAIL_JSON.exists()
    ),
    reason="Parsed Komazawa datasets not present",
)
def test_build_specialized_course_master_real(tmp_path) -> None:
    hb_json = tmp_path / "hb.json"
    import json

    hb_payload = parse_gms_handbook(DEFAULT_PDF_PATH)
    hb_json.write_text(json.dumps(hb_payload, ensure_ascii=False), encoding="utf-8")

    master = build_specialized_course_master(
        handbook_json_path=hb_json,
        curriculum_json_path=DEFAULT_CURRICULUM_JSON,
        schedule_json_path=DEFAULT_SCHEDULE_JSON,
        detail_json_path=DEFAULT_DETAIL_JSON,
    )
    assert master["summary"]["total_specialized_nodes"] > 100
    assert master["summary"]["offered_2026_count"] > 100
    assert "curriculum_pdf" not in master["summary"]["source_combo_counts"]
    assert master["summary"]["online_68_capped_offering_count"] == 11
