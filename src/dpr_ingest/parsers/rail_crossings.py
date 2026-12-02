"""Railway level crossings and their TVU (train vehicle units), checklist C10: every level crossing the DPR lists must
come with a TVU count, the basis for deciding an ROB/RUB (RFP Appendix VII: 'Justification for need of an ROB/RUB (on
basis of TVU count)'). A statement that the road crosses no railway is read too, so the check can say so instead of
'not found'.

Records: railway_crossing with kind ('crossing' | 'none'), name, ch_km, tvu where stated, and tvu_stated (derived:
1 when a TVU is given for the crossing or the record is a no-crossing statement, else 0).

'ROB = Nil' is not read as a no-crossing statement: it says no bridge is proposed, not that there is no crossing."""
from __future__ import annotations

import re

from ..inventory import FileInfo
from ..models import Fact, Method, Source
from .project_facts import texts
from .summary import _fact, table_rows

NONE_TEXT = re.compile(r"\bno\s+(?:existing\s+or\s+proposed\s+|existing\s+|proposed\s+)?(?:railway|rail)\s+"
                       r"(?:level\s+)?crossings?\b", re.I)
CROSSING_LABEL = re.compile(r"\b(?:rail(?:way)?\s+(?:level\s+)?crossings?|level\s+crossings?)\b", re.I)
NIL = re.compile(r"^\s*(?:nil|none)\s*\.?\s*$", re.I)
CROSSING = re.compile(r"(?:\blevel\s+crossing|\bLC\b)[^.\d]{0,20}?No\.?\s*(\d{1,4}[A-Z]?)\b", re.I)
CHAINAGE = re.compile(r"^[^.]{0,40}?(\d{1,4}\s*\+\s*\d{3})")
TVU = re.compile(r"\bTVUs?\b\D{0,30}?(\d{1,3}(?:,\d{2,3})+|\d{4,})")
WINDOW = 200


def _num(raw: str) -> int:
    return int(raw.replace(",", ""))


def _km(raw: str) -> float:
    a, b = re.split(r"\s*\+\s*", raw.strip())
    return int(a) + int(b) / 1000


def _record(doc: str, ident: str, kind: str, name: str, kind_src: Source, kind_raw: str,
            ch: tuple[str, Source] | None, tvu: tuple[str, Source] | None) -> list[Fact]:
    key = f"{doc}:RLY#{ident}"
    out = [_fact("railway_crossing", key, "kind", kind_raw, kind, kind_src, Method.regex),
           _fact("railway_crossing", key, "name", kind_raw, name, kind_src, Method.regex)]
    if ch:
        out.append(_fact("railway_crossing", key, "ch_km", ch[0], _km(ch[0]), ch[1], Method.regex, unit="km"))
    if tvu:
        out.append(_fact("railway_crossing", key, "tvu", tvu[0], _num(tvu[0]), tvu[1], Method.regex))
    inputs = [f"{key}|kind"] + ([f"{key}|tvu"] if tvu else [])
    stated = 1 if (kind == "none" or tvu) else 0
    why = "no railway crossing stated" if kind == "none" else ("TVU stated" if tvu else "no TVU stated")
    out.append(_fact("railway_crossing", key, "tvu_stated", why, stated,
                     [kind_src] + ([tvu[1]] if tvu else []), Method.derived, inputs))
    return out


def _from_tables(fi: FileInfo, doc: str, seen: set[str]) -> list[Fact]:
    out: list[Fact] = []
    for _tid, _page, rows in table_rows(fi):
        for r in rows:
            none = next((c for c in r if NONE_TEXT.search(c.text)), None)
            if none is None and any(CROSSING_LABEL.search(c.text) for c in r):
                none = next((c for c in r if NIL.match(c.text)), None)
            if none is not None and "none" not in seen:
                seen.add("none")
                out += _record(doc, "none", "none", "no railway crossing", none.src, none.text, None, None)
    return out


def _from_text(fi: FileInfo, doc: str, seen: set[str]) -> list[Fact]:
    out: list[Fact] = []
    for t in texts(fi):
        m = NONE_TEXT.search(t.text)
        if m and "none" not in seen:
            src = t.locate(m.group(0), "crossing")
            if src is not None:
                seen.add("none")
                out += _record(doc, "none", "none", "no railway crossing", src, m.group(0), None, None)
        hits = list(CROSSING.finditer(t.text))
        for i, c in enumerate(hits):
            ident = f"LC {c.group(1)}"
            if ident in seen:
                continue
            end = min(hits[i + 1].start() if i + 1 < len(hits) else len(t.text), c.end() + WINDOW)
            tail = t.text[c.end():end]
            src = t.locate(c.group(1), "LC")
            if src is None:
                continue
            seen.add(ident)
            ch = tvu = None
            cm = CHAINAGE.search(tail)
            if cm:
                csrc = t.locate(cm.group(1), cm.group(1))
                ch = (cm.group(1), csrc) if csrc is not None else None
            tm = TVU.search(tail)
            if tm:
                tsrc = t.locate(tm.group(1), "TVU")
                tvu = (tm.group(1), tsrc) if tsrc is not None else None
            out += _record(doc, ident, "crossing", f"level crossing {ident}", src, c.group(1), ch, tvu)
    return out


def parse_rail_crossings(fi: FileInfo) -> list[Fact]:
    doc, seen = fi.doc_type.value, set()
    return _from_tables(fi, doc, seen) + _from_text(fi, doc, seen)
