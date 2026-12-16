"""Transform-layer Title Normalization Dictionary & Delivery Mode Classifier for Komazawa GMS.

Provides:
  1. `normalize_komazawa_title`: NFKC + full Roman numeral normalization (Ⅰ-Ⅹ) +
     punctuation/whitespace folding + explicit alias dictionary (`KOMAZAWA_TITLE_ALIAS_MAP`).
  2. `CURRICULUM_RANGE_EXPANSION_MAP`: Expands bundled curriculum-tree range titles
     (e.g. `海外演習Ⅰ～Ⅹ`, `海外演習実践講座Ⅰ～III`) to individual handbook/syllabus titles.
  3. `classify_delivery_mode`: Deterministically extracts 68-credit-cap online status
     (`online_hybrid` / `online_ondemand` / `face_to_face`) from syllabus `teaching_type`.
"""

from __future__ import annotations

import re
import unicodedata

_ROMAN_TRANS = str.maketrans(
    {
        "Ⅰ": "I",
        "Ⅱ": "II",
        "Ⅲ": "III",
        "Ⅳ": "IV",
        "Ⅴ": "V",
        "Ⅵ": "VI",
        "Ⅶ": "VII",
        "Ⅷ": "VIII",
        "Ⅸ": "IX",
        "Ⅹ": "X",
        "ⅰ": "i",
        "ⅱ": "ii",
        "ⅲ": "iii",
        "ⅳ": "iv",
        "ⅴ": "v",
        "ⅵ": "vi",
        "ⅶ": "vii",
        "ⅷ": "viii",
        "ⅸ": "ix",
        "ⅹ": "x",
    }
)

# Explicit normalization dictionary for known typos/orthographic variants across
# Handbook (07.gms2026book1.pdf), Curriculum Tree (2026_21.pdf), Schedule PDF, and Syllabi.
KOMAZAWA_TITLE_ALIAS_MAP: dict[str, str] = {
    "intanationalcommunicationi": "internationalcommunicationi",
    "intanationalcommunicationii": "internationalcommunicationii",
    "webコンテンツ基礎": "webデザイン基礎",
}

# Range titles used in 2026_21.pdf that correspond to multiple individual courses in the handbook.
CURRICULUM_RANGE_EXPANSION_MAP: dict[str, tuple[str, ...]] = {
    "海外演習i~x": tuple(f"海外演習{r}" for r in ("Ⅰ", "Ⅱ", "Ⅲ", "Ⅳ", "Ⅴ", "Ⅵ", "Ⅶ", "Ⅷ", "Ⅸ", "Ⅹ")),
    "海外演習実践講座i~iii": ("海外演習実践講座Ⅰ", "海外演習実践講座Ⅱ", "海外演習実践講座Ⅲ"),
}


def normalize_komazawa_title(title: str) -> str:
    """Normalize a Komazawa course title for cross-source matching."""
    t = unicodedata.normalize("NFKC", title or "")
    t = t.translate(_ROMAN_TRANS)
    t = re.sub(r"[★※\s\u3000]+", "", t)
    t = t.replace("～", "~").replace("〜", "~")
    key = t.lower()
    return KOMAZAWA_TITLE_ALIAS_MAP.get(key, key)


def expand_curriculum_range_title(title: str) -> list[str]:
    """Return expanded individual normalized keys if `title` is a bundled range title."""
    norm = normalize_komazawa_title(title)
    if norm in CURRICULUM_RANGE_EXPANSION_MAP:
        return [normalize_komazawa_title(item) for item in CURRICULUM_RANGE_EXPANSION_MAP[norm]]
    return [norm]


def classify_delivery_mode(teaching_type: str | None) -> tuple[str, bool]:
    """Classify syllabus `teaching_type` into `(delivery_mode, is_online_68_capped)`.

    Per Komazawa GMS Handbook p.13 & p.56:
      - `オンライン（ハイブリッド）` -> `("online_hybrid", True)`
      - `オンライン（オンデマンド）` -> `("online_ondemand", True)`
      - Otherwise -> `("face_to_face", False)`
    """
    raw = (teaching_type or "").strip()
    if "オンライン（ハイブリッド）" in raw or "オンライン(ハイブリッド)" in raw:
        return "online_hybrid", True
    if "オンライン（オンデマンド）" in raw or "オンライン(オンデマンド)" in raw:
        return "online_ondemand", True
    return "face_to_face", False
