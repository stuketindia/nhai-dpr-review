"""Project summary tables in the Main Report and the PATSC deck: feature counts ("PUP 12 Nos.") and the cost
abstract ("iii Financing Cost @ 1.5% on Debt (70% of (A))"). Spec: docs/superpowers/specs/2026-12-01-project-summary-design.md

Both PDF tables and PowerPoint tables are read into the same rows of (text, Source) cells."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

import pymupdf

from .. import names
from ..inventory import FileInfo
from ..models import Fact, Method, Source

EXTRACTOR_VER = "summary-0.1"


@dataclass
class Cell:
    text: str
    src: Source


def _clean(s) -> str:
    return " ".join(str(s or "").split())


def table_rows(fi: FileInfo) -> Iterator[tuple[str, int, list[list[Cell]]]]:
    """(table_id, page or slide, rows); empty cells are dropped, column numbers kept in Source.col."""
    if fi.path.suffix.lower() == ".pptx":
        from pptx import Presentation
        prs = Presentation(str(fi.path))
        for n, slide in enumerate(prs.slides, start=1):
            tables = [s for s in slide.shapes if getattr(s, "has_table", False) and s.has_table]
            for k, shape in enumerate(tables, start=1):
                tid, rows = f"s{n}_t{k}", []
                for i, row in enumerate(shape.table.rows):
                    cells = []
                    for j, c in enumerate(row.cells):
                        t = _clean(c.text)
                        if t:
                            cells.append(Cell(t, Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type,
                                                        page=n, slide=n, section=f"Slide {n}", table_id=tid,
                                                        row=i, col=j, text_snippet=t[:200])))
                    rows.append(cells)
                yield tid, n, rows
        return
    doc = pymupdf.open(fi.path)
    try:
        for pno, page in enumerate(doc, start=1):
            for k, t in enumerate(sorted(page.find_tables().tables, key=lambda t: t.bbox[1]), start=1):
                tid, rows = f"p{pno}_t{k}", []
                texts = t.extract()
                for i, r in enumerate(t.rows):
                    cells = []
                    for j, box in enumerate(r.cells):
                        txt = _clean(texts[i][j]) if j < len(texts[i]) else ""
                        if box is not None and txt:
                            cells.append(Cell(txt, Source(file_id=fi.file_id, file_name=fi.name,
                                                          doc_type=fi.doc_type, page=pno,
                                                          bbox=tuple(round(v, 2) for v in box), table_id=tid,
                                                          row=i, col=j, text_snippet=txt[:200])))
                    rows.append(cells)
                yield tid, pno, rows
    finally:
        doc.close()


def _fact(rtype: str, key: str, fld: str, raw: str, norm, src: Source | list[Source], method=Method.table_parse,
          inputs=None, unit=None) -> Fact:
    return Fact(record_type=rtype, record_key=key, field=fld, value_raw=str(raw), value_norm=norm, unit=unit,
                sources=src if isinstance(src, list) else [src], method=method, inputs=inputs or [],
                extractor_ver=EXTRACTOR_VER)


def _unique(seen: dict, key: str) -> str:
    seen[key] = seen.get(key, 0) + 1
    return key if seen[key] == 1 else f"{key}~{seen[key]}"


# ---------------------------------------------------------------- feature counts

# order matters: specific names before the general ones that would also match them
KINDS: list[tuple[str, str]] = [
    ("junction_below_gss", r"junctions?\s+below\s+grade"),
    ("major_junction", r"major\s+junctions?"),
    ("minor_junction", r"minor\s+junctions?"),
    ("lvup", r"\blvups?\b|light\s+vehicular\s+under\s*pass(?:es)?"),
    ("svup", r"\bsvups?\b|small\s+vehicular\s+under\s*pass(?:es)?"),
    ("vup", r"\bvups?\b|vehicular\s+under\s*pass(?:es)?"),
    ("pup", r"\bpups?\b|pedestrian\s*(?:/|or|and|&)?\s*(?:cattle\s*)?under\s*pass(?:es)?|cattle\s+under\s*pass(?:es)?"),
    ("fob", r"foot\s*over\s*bridges?|\bfobs?\b"),
    ("rob", r"\brobs?\b|road\s+over\s+bridges?"),
    ("major_bridge", r"major\s+bridges?"),
    ("minor_bridge", r"minor\s+bridges?"),
    ("viaduct", r"viaducts?"),
    ("flyover", r"fly\s*-?\s*overs?"),
    ("box_culvert", r"box\s+culverts?"),
    ("pipe_culvert", r"pipe\s+culverts?"),
    ("culvert", r"\bculverts?\b"),
    ("toll_plaza", r"toll\s+plazas?"),
    ("truck_layby", r"truck\s+lay[\s-]*by"),
    ("bus_shelter", r"(?:bus\s*)?shelters?"),
    ("bus_bay", r"bus[\s-]*bays?|\bbays?\b"),
]
NAMES = {"junction_below_gss": "junctions below grade separators", "major_junction": "major junctions",
         "minor_junction": "minor junctions", "lvup": "light vehicular underpasses (LVUP)",
         "svup": "small vehicular underpasses (SVUP)", "vup": "vehicular underpasses (VUP)",
         "pup": "pedestrian/cattle underpasses", "fob": "foot over bridges", "rob": "road over bridges",
         "major_bridge": "major bridges", "minor_bridge": "minor bridges", "viaduct": "viaducts", "flyover": "flyovers",
         "box_culvert": "box culverts", "pipe_culvert": "pipe culverts", "culvert": "culverts",
         "toll_plaza": "toll plazas", "truck_layby": "truck lay-byes", "bus_shelter": "bus shelters",
         "bus_bay": "bus bays"}
_NUM_AFTER = r"[\s:=–\-]*(?:total\s*=\s*)?(\d+)(?![\d.+])"
_FIRST_INT = re.compile(r"(?<![\d.+])(\d+)(?![\d.+])")


def kind_of(text: str) -> str | None:
    for kind, rx in KINDS:
        if kind != "bus_bay" and re.search(rx, text, re.I) or kind == "bus_bay" and re.search(r"bus[\s-]*bays?",
                                                                                                 text, re.I):
            return kind
    return None


def value_counts(text: str, desc_kind: str | None) -> dict[str, int]:
    """Counts in one value cell. Several kinds named in the cell ('VUP – 07 Nos. LVUP – 12 Nos.', '07 Bays / 20
    Shelter') give one count each; otherwise the description's kind gets 'Total = N' or the first number."""
    text = _clean(text)
    if not text or re.fullmatch(r"[-–—]+|nil|na|n/a", text, re.I):
        return {}
    claimed: list[tuple[int, int]] = []
    out: dict[str, int] = {}
    for kind, rx in KINDS:
        for m in re.finditer(rx, text, re.I):
            if any(m.start() < b and a < m.end() for a, b in claimed):
                continue
            after = re.match(_NUM_AFTER, text[m.end():], re.I)
            before = re.search(r"(?<![\d.+])(\d+)\s*$", text[:m.start()])
            n = after.group(1) if after else before.group(1) if before else None
            claimed.append((m.start(), m.end()))
            if n is not None and kind not in out:
                out[kind] = int(n)
            break
    if out:
        return out
    if desc_kind is None:
        return {}
    m = re.search(r"total\s*=\s*(\d+)", text, re.I) or _FIRST_INT.search(text)
    return {desc_kind: int(m.group(1))} if m else {}


def _is_header(text: str) -> bool:
    return names.match("table.feature_header", text)


def parse_feature_counts(fi: FileInfo) -> list[Fact]:
    """Feature tables (a cell says 'Features'; tables of existing features are skipped). With 'Current road |
    Proposed' columns only the Proposed column counts; that column carries over to a continuation table at the top
    of the next page."""
    out: list[Fact] = []
    seen: dict = {}
    carry: tuple[int, int | None] | None = None  # (page, proposed column) of the previous feature table
    for tid, page, rows in table_rows(fi):
        heads = [c for r in rows for c in r if _is_header(c.text)]
        prop_col = None
        for r in rows:
            for c in r:
                if c.text.strip().lower() == "proposed":
                    prop_col = c.src.col
        continuation = carry is not None and page == carry[0] + 1 and tid.endswith("_t1")
        if not heads and not continuation:
            carry = None
            continue
        if any(re.search(r"existing", c.text, re.I) for c in heads):
            carry = None
            continue
        if prop_col is None and continuation:
            prop_col = carry[1]
        carry = (page, prop_col)
        for r in rows:
            # drop a leading Sr. No. cell (a bare number followed by a text cell); bare count cells stay
            texts = r[1:] if len(r) > 1 and re.fullmatch(r"\d+\.?", r[0].text) and not re.fullmatch(
                r"[\d\s.\-–]+", r[1].text) else r
            if len(texts) < 2:
                continue
            desc, values = texts[0], texts[1:]
            if prop_col is not None:
                values = [c for c in r if c.src.col == prop_col and c is not desc]
                if not values and len([c for c in texts[1:] if re.search(r"\d", c.text)]) > 1:
                    continue
            dk = kind_of(desc.text)
            found: list[tuple[str, int, Cell]] = []
            for c in values:
                for kind, n in value_counts(c.text, None).items():
                    found.append((kind, n, c))
            if not found and dk and values:
                for kind, n in value_counts(values[0].text, dk).items():
                    found.append((kind, n, values[0]))
            for kind, n, c in found:
                key = _unique(seen, f"{fi.doc_type.value}:FEAT#{kind}@{tid}")
                kind_src = desc.src if kind == dk else c.src
                kind_raw = desc.text if kind == dk else c.text
                out.append(_fact("feature_count", key, "kind", kind_raw, kind, kind_src))
                out.append(_fact("feature_count", key, "name", kind_raw, NAMES[kind], kind_src))
                out.append(_fact("feature_count", key, "count", c.text, n, c.src))
    return out


# ---------------------------------------------------------------- cost abstract

_REF = re.compile(r"^\(?([A-E])\)?$|^(i|ii|iii|iv|v|vi|vii|viii|ix|x|xi|xii)$")
HEADS: list[tuple[str, str]] = [
    ("total_civil", r"^total\s+civil\s+cost\s*:?\s*$"),
    ("total_project", r"^total\s+project\s+cost\b"),
    ("labour_cess", r"labou?r\s+cess"),
    ("utility", r"utility\s+shifting"),
    ("main_carriageway", r"main\s+carriageway"),
    ("service_road", r"service\s+road"),
    ("drain", r"\bdrains?\b"),
    ("misc", r"miscellaneous"),
    ("signs", r"signs?\s*(?:&|and)\s*markings?"),
    ("re_wall", r"(?:reinforced|re|rs)\s+earth\s+wall|\bre\s*wall"),
    ("gss", r"grade\s+separated"),
    ("major_bridges", r"major\s+bridges?"),
    ("minor_bridges", r"minor\s+bridges?"),
    ("culverts", r"culverts?"),
    ("toe_wall", r"toe\s+wall"),
    ("breast_wall", r"breast\s+wall"),
    ("retaining_wall", r"retaining\s+wall"),
    ("junction", r"junction"),
    ("lighting", r"lighting"),
    ("toll", r"\btoll"),
    ("bus_bay", r"bus[\s-]*bays?"),
]
ROMAN = ("i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii")


def _ref(text: str) -> str | None:
    m = _REF.match(text.strip())
    if not m:
        return None
    return f"({m.group(1)})" if m.group(1) else m.group(2)


def _amount(text: str) -> float | None:
    t = re.sub(r"(?i)rs\.?|inr|cr\.?|crores?|/-", "", text).replace(",", "").strip().rstrip(":")
    try:
        return float(t)
    except ValueError:
        return None


def _term(t: str) -> str:
    t = t.strip()
    return f"({t.upper()})" if re.fullmatch(r"[A-Ea-e]", t) else t.lower()


def cost_expectation(label: str, lines: dict[str, float]) -> tuple[float, list[str]] | None:
    """What a cost line must be from its own label, or None when the label does not say it fully.
    lines: ref -> amount (and 'GST' -> rate in %)."""
    if re.search(r"\bp\.?\s*a\b\.?", label, re.I):
        return None  # per annum: depends on a construction period the abstract does not state
    m = re.search(r"@\s*([\d.]+)\s*%\s*(?:on|of)\s+(.*)$", label, re.I)
    if m:
        pct, base = float(m.group(1)), m.group(2)
        refs = re.findall(r"\(([A-E])\)", base)
        if len(refs) != 1 or f"({refs[0]})" not in lines:
            return None
        ref = f"({refs[0]})"
        f = re.search(r"([\d.]+)\s*%\s*of\s*\([A-E]\)", base)
        factor = float(f.group(1)) / 100 if f else 1.0
        used = [ref]
        gst = 1.0
        if re.search(r"with\s+gst", label, re.I):
            if "GST" not in lines:
                return None
            gst, used = 1 + lines["GST"] / 100, used + ["GST"]
        return pct / 100 * factor * lines[ref] * gst, used
    m = re.search(r"\(\s*((?:[A-Ea-e]|[ivx]+)(?:\s*\+\s*(?:[A-Ea-e]|[ivx]+))+)\s*\)", label)
    if m:
        terms = [_term(t) for t in m.group(1).split("+")]
        if all(t in lines for t in terms):
            return sum(lines[t] for t in terms), terms
    return None


def parse_cost_lines(fi: FileInfo) -> list[Fact]:
    """Cost abstract rows (tables with an 'Amount' header), amounts in crore, and for each line whose label states
    how it is computed, the expected amount and the excess over the rounding allowance."""
    rows_out: list[dict] = []
    unit_div = None
    for tid, page, rows in table_rows(fi):
        head = next((c.text for r in rows for c in r if names.match("table.cost_amount_header", c.text)), None)
        if head is None:
            continue
        unit_div = 1.0 if re.search(r"\bcr", head, re.I) else 100.0 if re.search(r"lakh", head, re.I) else 1e7
        unit = 0.01 if unit_div == 1.0 else 1 / unit_div
        for r in rows:
            if len(r) < 2:
                continue
            amt = _amount(r[-1].text)
            if amt is None:
                continue
            ref = _ref(r[0].text) if len(r) >= 3 else None
            label_cell = r[1] if ref else (r[1] if len(r) >= 3 and re.fullmatch(r"\d+\.?", r[0].text) else r[0])
            if label_cell is r[-1]:
                continue
            head_kind = None
            if ref is None:
                head_kind = next((h for h, rx in HEADS if re.search(rx, label_cell.text, re.I)), None)
                if head_kind is None:
                    continue
            rows_out.append(dict(tid=tid, ref=ref, head=head_kind, ref_cell=r[0] if ref else None, label=label_cell,
                                 amt_cell=r[-1], amount=amt / unit_div, unit=unit))
    return cost_line_facts(fi, rows_out)


def cost_line_facts(fi: FileInfo, rows_out: list[dict]) -> list[Fact]:
    """Shared abstract normalization and label arithmetic for tables and workbook cells."""
    seen: dict = {}
    out: list[Fact] = []
    lines: dict[str, float] = {}
    keys: dict[str, str] = {}
    for d in rows_out:
        key = _unique(seen, f"{fi.doc_type.value}:COST#{d['ref'] or d['head']}")
        d["key"] = key
        if d["ref"]:
            lines[d["ref"]], keys[d["ref"]] = d["amount"], key
        g = re.search(r"gst\s*@\s*([\d.]+)\s*%", d["label"].text, re.I)
        if g:
            lines["GST"], keys["GST"] = float(g.group(1)), key
        if d["ref"]:
            out.append(_fact("cost_line", key, "ref", d["ref_cell"].text, d["ref"], d["ref_cell"].src))
        if d["head"]:
            out.append(_fact("cost_line", key, "head", d["label"].text, d["head"], d["label"].src))
        out.append(_fact("cost_line", key, "label", d["label"].text, d["label"].text, d["label"].src))
        if re.search(r"@\s*[\d.]+\s*%", d["label"].text) or re.search(
                r"\(\s*(?:[A-Ea-e]|[ivx]+)(?:\s*\+\s*(?:[A-Ea-e]|[ivx]+))+\s*\)", d["label"].text):
            out.append(_fact("cost_line", key, "formula", d["label"].text, "yes", d["label"].src))
        else:
            out.append(_fact("cost_line", key, "formula", d["label"].text, "no", d["label"].src))
        out.append(_fact("cost_line", key, "amount_cr", d["amt_cell"].text, round(d["amount"], 10), d["amt_cell"].src,
                         unit="Cr"))
    for d in rows_out:
        exp = cost_expectation(d["label"].text, lines)
        if exp is None:
            continue
        value, used = exp
        inputs = [f"{d['key']}|label"] + [f"{keys[u]}|{'label' if u == 'GST' else 'amount_cr'}" for u in used]
        n_terms = len([u for u in used if u != "GST"])
        tol = d["unit"] / 2 * (n_terms + 1)
        diff = abs(d["amount"] - value)
        src = [d["label"].src, d["amt_cell"].src]
        how = f"{d['label'].text} = {value:.4f} Cr from {', '.join(used)}"
        out.append(_fact("cost_line", d["key"], "expected_cr", how, round(value, 10), src, Method.derived, inputs, "Cr"))
        out.append(_fact("cost_line", d["key"], "excess_cr", f"|{d['amount']:.4f} - {value:.4f}| - {tol:g}",
                         round(diff - tol, 10), src, Method.derived, [f"{d['key']}|amount_cr", f"{d['key']}|expected_cr"],
                         "Cr"))
    from .cost_batch import cost_details
    return out + cost_details(fi, out)
