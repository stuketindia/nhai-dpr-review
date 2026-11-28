"""Turn DPR spellings into typed values. Every function returns None when unsure; it never guesses."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

from .models import StructureType

_NIL = {"nil", "-", "--", "n.a.", "na", "n/a", "deleted", "not applicable", ""}

_CH_PLUS = re.compile(r"(\d{1,3})\s*\+\s*(\d{1,3}(?:\.\d+)?)")
_CH_KM = re.compile(r"(?:km\.?\s*)?(\d{1,3}\.\d{1,3})\s*(?:km)?", re.I)
_NUM = re.compile(r"^-?\d[\d,]*(?:\.\d+)?|^-?\.\d+")


def is_nil(raw) -> bool:
    return raw is None or str(raw).strip().lower() in _NIL


def parse_chainage(raw) -> float | None:
    """Chainage in km, rounded to 3 dp (1 m)."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        v = float(raw)
        return round(v / 1000.0, 3) if v >= 1000 else round(v, 3)
    s = str(raw).strip()
    if is_nil(s):
        return None
    m = _CH_PLUS.search(s)
    if m:
        return round(int(m.group(1)) + float(m.group(2)) / 1000.0, 3)
    if re.fullmatch(r"\d{4,6}(?:\.\d+)?", s):  # metres, e.g. 136100
        return round(float(s) / 1000.0, 3)
    m = _CH_KM.fullmatch(s.replace("Km", "km").strip())
    if m:
        return round(float(m.group(1)), 3)
    return None


def parse_quantity(raw) -> tuple[float | None, str | None]:
    """Number plus trailing unit: '300.000m' -> (300.0, 'm')."""
    if raw is None or isinstance(raw, bool):
        return (None, None)
    if isinstance(raw, (int, float)):
        return (float(raw), None)
    s = str(raw).strip()
    if is_nil(s):
        return (None, None)
    m = _NUM.match(s)
    if not m:
        return (None, None)
    num = float(m.group(0).replace(",", ""))
    unit = s[m.end():].strip() or None
    return (num, unit)


_SPAN_TERM = re.compile(r"(\d+)\s*[x×X\*]\s*(\d+(?:\.\d+)?)")


def parse_spans(raw: str) -> dict | None:
    """'3 x 10 + 1 x 12.5' -> span_count 4, spans_m [10,10,10,12.5], total 42.5."""
    if raw is None:
        return None
    s = str(raw).strip()
    terms = _SPAN_TERM.findall(s)
    if not terms:
        return None
    # everything other than the terms and '+' signs must be whitespace, else we don't trust it
    leftover = _SPAN_TERM.sub("", s).replace("+", "").strip()
    if leftover:
        return None
    spans: list[float] = []
    for n, length in terms:
        spans.extend([float(length)] * int(n))
    return {"span_count": len(spans), "spans_m": spans, "total_span_m": round(sum(spans), 3)}


@lru_cache(maxsize=1)
def _vocab() -> list[tuple[str, StructureType]]:
    data = yaml.safe_load((Path(__file__).parent / "vocab.yaml").read_text())
    pairs = [(p.lower(), StructureType(k)) for k, phrases in data["structure_types"].items() for p in phrases]
    return sorted(pairs, key=lambda x: -len(x[0]))


def map_structure_type(raw: str) -> StructureType:
    s = " " + re.sub(r"[^a-z/ ]", " ", str(raw).lower()) + " "
    s = re.sub(r"\s+", " ", s)
    for phrase, t in _vocab():
        if len(phrase) <= 4:  # abbreviations must be whole words
            if re.search(rf"(?<![a-z]){re.escape(phrase)}(?![a-z])", s):
                return t
        elif phrase in s or phrase.rstrip("s") in s:
            return t
    return StructureType.OTHER
