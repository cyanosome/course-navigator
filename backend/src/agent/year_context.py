"""Data year vs. current academic year comparison helpers for LLM responses."""

from __future__ import annotations

from datetime import date


def current_academic_year(today: date | None = None) -> int:
    """Return Japanese academic year (April-March): Jan-Mar belongs to previous calendar year."""
    d = today or date.today()
    return d.year - 1 if d.month < 4 else d.year


def build_year_notice(
    data_year: int,
    data_version: str,
    *,
    current_year: int | None = None,
) -> str:
    """Build a short note informing the LLM about the syllabus data year and any gap."""
    active_year = current_year if current_year is not None else current_academic_year()
    if data_year == active_year:
        return f"参照データ: {data_year}年度シラバス（更新日: {data_version}）"
    return (
        f"【年度注意】参照データは {data_year}年度シラバス（更新日: {data_version}）であり、"
        f"現在の {active_year}年度とは異なる可能性があります。"
        "開講学期・曜限・要件の変更有無は最新の大学公式シラバスで確認するよう回答内で明記してください。"
    )
