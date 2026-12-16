"""Unit tests for Komazawa GMS detail HTML fetcher, DOM parser, graph builder, and loader."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

from src.fetchers.komazawa.fetch_detail_html import select_target_records
from src.transformers.komazawa.detail_parser import parse_detail_html
from src.transformers.komazawa.gms_graph_builder import _assign_group_id, _clean_pdf_course_name


_SAMPLE_DETAIL_HTML = """<!DOCTYPE html>
<html><body>
<table>
  <tr><th>　履修コード/科目名称</th><td>406701 / メディアリテラシー</td></tr>
  <tr>
    <th>　開講年度・期</th><td>2026年 後期</td>
    <th>　開講曜日・時限</th><td>月曜日 3時限</td>
  </tr>
  <tr><th>　単位数</th><td>2</td></tr>
  <tr><th>　付記</th><td>オンライン（ハイブリッド）</td></tr>
  <tr><th>　主担当教員氏名(カナ)</th><td>勝野 正博（カツノ マサヒロ）</td></tr>
  <tr><th>　副担当教員氏名(カナ)</th><td></td></tr>
  <tr><th>　授業概要</th><td>メディアを批判的に理解する講義です。</td></tr>
  <tr><th>　到達目標(ねらい)</th><td>実践的なリテラシーを身につけます。</td></tr>
  <tr>
    <th>　授業スケジュール</th>
    <td><table>
      <tr><th>第 1 回</th><th>授業の計画・内容</th><td>オリエンテーション<br />全体像の共有</td></tr>
      <tr><th>準備学習（予習・復習等）</th><td>ニュースを振り返る</td><td>60分</td></tr>
    </table></td>
  </tr>
  <tr><th>　履修上の留意点等</th><td>・対面3回とオンデマンド11回</td></tr>
  <tr>
    <th>　成績評価の方法</th>
    <td class="outer">
      <table class="syllabus_inner_seiseki">
        <tr><td class="percent p_right">50 %</td><th>レポート</th></tr>
        <tr><td class="percent p_right">50 %</td><th>平常点</th></tr>
      </table>
    </td>
  </tr>
  <tr><th>　教科書/テキスト</th><td>・指定テキストA</td></tr>
  <tr><th>　参考書</th><td>・参考書B<br />・参考書C</td></tr>
  <tr><th>　アクティブラーニング型の授業科目</th><td>・グループディスカッション</td></tr>
</table>
</body></html>
"""


def test_select_target_records_filters_undergrad_gm():
    raw = [
        {"rishu_code": "100001", "gakka_srnm": "ＧＭ", "kamoku_name": "A"},
        {"rishu_code": "100002", "gakka_srnm": "英/ＧＭ", "kamoku_name": "B"},
        {"rishu_code": "100003", "gakka_srnm": "修ＧＭ", "kamoku_name": "Grad"},
        {"rishu_code": "100004", "gakka_srnm": "経", "kamoku_name": "Other"},
    ]
    picked = select_target_records(raw, dept_tokens={"ＧＭ"}, extra_rishu_codes={"100004"})
    codes = [r["rishu_code"] for r in picked]
    assert codes == ["100001", "100002", "100004"]


def test_parse_detail_html_extracts_nested_tables_cleanly():
    course = parse_detail_html(
        _SAMPLE_DETAIL_HTML,
        rishu_code="406701",
        raw_meta={"rishu_code": "406701", "kamoku_name": "メディアリテラシー", "gakka_srnm": "ＧＭ", "syllabus_nendo": 2026},
        curriculum_entry={"year": 1, "curriculum_code": "3111188525", "field_code": "311"},
    )
    assert course.syllabus_id == "406701"
    assert course.course_code == "3111188525"
    assert course.year_range == "１年次"
    assert course.semester == "後期(秋)"
    assert course.term_schedule == "月3"
    assert course.credits == 2.0
    assert course.instructors[0].name == "勝野 正博"
    assert course.instructors[0].is_primary is True
    assert "批判的に理解" in course.description
    assert "実践的なリテラシー" in (course.objectives or "")
    assert "レポート: 50 %" in (course.grading_policy or "")
    assert "平常点: 50 %" in (course.grading_policy or "")
    assert len(course.schedule_sessions) == 1
    assert course.textbooks == ["指定テキストA"]
    assert course.references == ["参考書B", "参考書C"]


def test_gms_graph_helpers():
    assert _clean_pdf_course_name("Global Management of 2・3 3711049040 Technology") == "Global Management of Technology"
    assert _assign_group_id("メディアリテラシー", "311", "必修", 1) == "G_Basic1_Req_1Y"
    assert _assign_group_id("卒業研究", "302", "選択", 4) == "G_Thesis_4Y"
    assert _assign_group_id("インターネットとメディア", "111", "選択必修", 1) == "G_Basic2_Info"
