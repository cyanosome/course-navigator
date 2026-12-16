"""Komazawa University Detail Syllabus HTML Fetcher (GMS / scoped departments).

Reads `syllabus_information.js`, filters target department records (default: ＧＭ),
and downloads individual detail HTML pages:
  https://www.komazawa-u.ac.jp/~kyoumu/syllabus_html2026/detail/{rishu_code}.html
to:
  data/raw/university/komazawa/2026/detail/{rishu_code}.html
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Iterable

import httpx

from src.transformers.komazawa.parser import extract_js_data

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
DEFAULT_RAW_DIR = BASE_DIR / "data" / "raw" / "university" / "komazawa" / "2026"
DEFAULT_DETAIL_URL_TEMPLATE = (
    "https://www.komazawa-u.ac.jp/~kyoumu/syllabus_html2026/detail/{rishu_code}.html"
)
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def select_target_records(
    raw_records: Iterable[dict[str, Any]],
    *,
    dept_tokens: set[str] = frozenset({"ＧＭ"}),  # type: ignore[assignment]
    extra_rishu_codes: set[str] | None = None,
    exact_dept_only: bool = False,
) -> list[dict[str, Any]]:
    """Select target undergraduate course records from `syllabus_information.js`."""
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()
    extras = extra_rishu_codes or set()

    for rec in raw_records:
        code = str(rec.get("rishu_code") or "").strip()
        if not code or code in seen:
            continue
        dept_str = str(rec.get("gakka_srnm") or "").strip()
        parts = {p.strip() for p in dept_str.split("/") if p.strip()}
        matched = (dept_str in dept_tokens) if exact_dept_only else bool(parts & dept_tokens)
        if matched or code in extras:
            seen.add(code)
            selected.append(rec)
    return selected


async def _fetch_one(
    client: httpx.AsyncClient,
    sem: asyncio.Semaphore,
    *,
    rishu_code: str,
    dest_path: Path,
    url_template: str,
    delay: float,
    max_retries: int = 3,
) -> tuple[str, str]:
    if dest_path.exists() and dest_path.stat().st_size > 0:
        return rishu_code, "skipped"

    url = url_template.format(rishu_code=rishu_code)
    tmp_path = dest_path.with_suffix(".html.tmp")
    for attempt in range(max_retries + 1):
        try:
            async with sem:
                resp = await client.get(url, follow_redirects=True, timeout=20.0)
                if delay > 0:
                    await asyncio.sleep(delay)
            if resp.status_code in RETRYABLE_STATUS and attempt < max_retries:
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            tmp_path.write_bytes(resp.content)
            tmp_path.replace(dest_path)
            return rishu_code, "downloaded"
        except Exception as exc:
            if tmp_path.exists():
                tmp_path.unlink()
            if attempt < max_retries:
                await asyncio.sleep(1.5 * (attempt + 1))
                continue
            logger.warning("Failed %s: %s", rishu_code, exc)
            return rishu_code, f"failed:{type(exc).__name__}"
    return rishu_code, "failed"


async def fetch_detail_html_batch(
    *,
    raw_dir: Path = DEFAULT_RAW_DIR,
    dept_tokens: set[str] | None = None,
    exact_dept_only: bool = False,
    curriculum_json: Path | None = None,
    concurrency: int = 4,
    delay: float = 0.1,
    limit: int | None = None,
) -> dict[str, Any]:
    js_path = raw_dir / "syllabus_information.js"
    if not js_path.exists():
        raise FileNotFoundError(f"syllabus_information.js not found: {js_path}")

    raw_records = extract_js_data(js_path.read_text("utf-8"))
    extras: set[str] = set()
    if curriculum_json and curriculum_json.exists():
        for item in json.loads(curriculum_json.read_text("utf-8")):
            for c in item.get("matched_syllabus_codes") or []:
                extras.add(str(c))

    targets = select_target_records(
        raw_records,
        dept_tokens=dept_tokens or {"ＧＭ"},
        extra_rishu_codes=extras,
        exact_dept_only=exact_dept_only,
    )
    if limit is not None:
        targets = targets[:limit]

    detail_dir = raw_dir / "detail"
    detail_dir.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(max(1, concurrency))

    counts = {"downloaded": 0, "skipped": 0, "failed": 0}
    failed_ids: list[str] = []
    manifest_entries: list[dict[str, Any]] = []

    async with httpx.AsyncClient() as client:
        tasks = [
            _fetch_one(
                client,
                sem,
                rishu_code=str(rec["rishu_code"]).strip(),
                dest_path=detail_dir / f"{str(rec['rishu_code']).strip()}.html",
                url_template=DEFAULT_DETAIL_URL_TEMPLATE,
                delay=delay,
            )
            for rec in targets
        ]
        results = await asyncio.gather(*tasks)

    rec_by_code = {str(r["rishu_code"]).strip(): r for r in targets}
    for code, status in results:
        if status == "downloaded":
            counts["downloaded"] += 1
        elif status == "skipped":
            counts["skipped"] += 1
        else:
            counts["failed"] += 1
            failed_ids.append(code)
        rec = rec_by_code[code]
        manifest_entries.append(
            {
                "rishu_code": code,
                "kamoku_name": rec.get("kamoku_name"),
                "gakka_srnm": rec.get("gakka_srnm"),
                "status": status,
                "url": DEFAULT_DETAIL_URL_TEMPLATE.format(rishu_code=code),
            }
        )

    manifest = {
        "total_targets": len(targets),
        "counts": counts,
        "failed_ids": failed_ids,
        "entries": manifest_entries,
    }
    (detail_dir / "detail_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        "utf-8",
    )
    logger.info("Detail HTML fetch summary: %s", counts)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch Komazawa GMS detail syllabus HTML pages.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--dept", type=str, default="ＧＭ", help="Comma-separated department tokens")
    parser.add_argument("--exact-dept-only", action="store_true")
    parser.add_argument("--curriculum-json", type=Path, default=None)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--delay", type=float, default=0.1)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    dept_tokens = {d.strip() for d in args.dept.split(",") if d.strip()}
    res = asyncio.run(
        fetch_detail_html_batch(
            raw_dir=args.raw_dir,
            dept_tokens=dept_tokens,
            exact_dept_only=args.exact_dept_only,
            curriculum_json=args.curriculum_json,
            concurrency=args.concurrency,
            delay=args.delay,
            limit=args.limit,
        )
    )
    print(json.dumps({"total_targets": res["total_targets"], "counts": res["counts"], "failed_ids": res["failed_ids"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
