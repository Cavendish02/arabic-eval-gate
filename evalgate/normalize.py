"""Text normalisation used before any string comparison.

`arabic` mode treats spelling variants that Arabic writers use interchangeably as equal,
so a model is not penalised for writing ة as ه or for adding diacritics.
"""
from __future__ import annotations

import re
import unicodedata

TASHKEEL = re.compile("[ؐ-ًؚ-ٰٟۖ-ۭ]")
TATWEEL = "ـ"
ARABIC_MAP = str.maketrans({
    "إ": "ا", "أ": "ا", "آ": "ا", "ٱ": "ا",
    "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي",
    **{chr(0x0660 + i): str(i) for i in range(10)},   # Arabic-Indic digits
    **{chr(0x06F0 + i): str(i) for i in range(10)},   # Persian digits
})
# Arabic comma, semicolon, question mark, full stop, quotes + everything Unicode calls punctuation
PUNCT = re.compile(r"[،؛؟۔«»]|[^\w\s]", re.UNICODE)
SPACES = re.compile(r"\s+")

MODES = ("arabic", "basic", "none")


def normalize(text: str, mode: str = "arabic") -> str:
    if mode not in MODES:
        raise ValueError(f"normalize must be one of {MODES}, got {mode!r}")
    if mode == "none":
        return text
    t = unicodedata.normalize("NFKC", str(text))
    if mode == "arabic":
        t = TASHKEEL.sub("", t).replace(TATWEEL, "").translate(ARABIC_MAP)
    t = PUNCT.sub(" ", t).casefold()
    return SPACES.sub(" ", t).strip()


def tokens(text: str, mode: str = "arabic") -> list[str]:
    return normalize(text, mode).split()
