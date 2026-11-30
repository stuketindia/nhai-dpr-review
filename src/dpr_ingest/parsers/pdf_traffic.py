"""Traffic and pavement reports: the MSA table, the PCU projection and the pavement design inputs.

Tables are found by what they hold, not by page number:
  - MSA table: a header with "Year" and "MSA", and a "VDF ... LDF ... <direction factor>" line above it
    (carried over to continuation pages with the same header);
  - PCU projection: a header with "Year" and "PCU";
  - flexible crust table: a header with "Design CBR" and "Design Traffic".
Rows start with a year. A row whose count of numbers doesn't fit the table is skipped, never guessed.
Every derived value (recomputed MSA, sums, growth, 90th percentile, margins) cites the cells it uses."""
from __future__ import annotations

import math
import re

import pymupdf

from ..inventory import FileInfo
from ..models import Fact, Method, Source

EXTRACTOR_VER = "pdf-traffic-0.1"
YEAR = re.compile(r"^(19|20)\d{2}$")
NUM = re.compile(r"^-?\d[\d,]*(\.\d+)?%?$")
MIN_GROWTH_BASE = 20  # classes with fewer vehicles than this in the first year are too small to show a growth rate


def _num(s: str) -> float | None:
    s = (s or "").strip()
    if not NUM.match(s):
        return None
    return float(s.replace(",", "").rstrip("%"))


def _half_unit(raw: str) -> float:
    """Half of the last printed digit: '7.29' -> 0.005, '1181' -> 0.5."""
    raw = raw.strip().replace(",", "").rstrip("%")
    return 0.5 * 10 ** -(len(raw.split(".")[1]) if "." in raw else 0)


def msa_slack(expected: float, vdf_raw: str, traffic_raw: str, msa_raw: str) -> float:
    """How far a printed class MSA may differ from traffic x VDF x LDF x dir x 365/1e6 because the printed VDF,
    traffic and MSA are rounded (first-order error propagation); anything beyond it is a real difference."""
    vdf, t = _num(vdf_raw) or 0, _num(traffic_raw) or 0
    rel = (_half_unit(vdf_raw) / vdf if vdf else 0) + (_half_unit(traffic_raw) / t if t else 0)
    return _half_unit(msa_raw) + abs(expected) * rel + 1e-9


def _bbox(r) -> tuple:
    return tuple(round(float(v), 2) for v in r)


def _fact(fi, page, key, rtype, fld, raw, bbox, norm, unit=None, method=Method.table_parse, inputs=None,
          section="") -> Fact:
    return Fact(record_type=rtype, record_key=key, field=fld, value_raw=str(raw), value_norm=norm, unit=unit,
                sources=[Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=page,
                                bbox=_bbox(bbox), section=section, text_snippet=str(raw)[:200])],
                method=method, inputs=inputs or [], extractor_ver=EXTRACTOR_VER)


def _slug(s: str) -> str:
    return re.sub(r"\W+", "_", s.strip().lower()).strip("_")[:40] or "table"


class _Tab:
    """A found table: header text, and data rows of (text, bbox) cells in x order."""

    def __init__(self, page_no: int, t):
        self.page = page_no
        self.bbox = tuple(t.bbox)
        texts = t.extract()
        boxes = [r.cells for r in t.rows]
        first = next((i for i, r in enumerate(texts) if r and YEAR.match(str(r[0] or "").strip())), len(texts))
        self.header_cells = [(str(texts[i][j] or "").strip(), boxes[i][j]) for i in range(first)
                             for j in range(len(texts[i])) if boxes[i][j] is not None and str(texts[i][j] or "").strip()]
        self.header = " ".join(" ".join(c.split()) for c, _ in self.header_cells).lower()
        self.rows = [[(" ".join(str(texts[i][j] or "").split()), boxes[i][j]) for j in range(len(texts[i]))
                      if boxes[i][j] is not None and str(texts[i][j] or "").strip()] for i in range(first, len(texts))]
        self.rows = [sorted(r, key=lambda c: c[1][0]) for r in self.rows if r]
        self.first_data_text = str(texts[first][0]).strip() if first < len(texts) and texts[first] else ""


def _pages(fi: FileInfo):
    doc = pymupdf.open(fi.path)
    try:
        for pno, page in enumerate(doc, start=1):
            if "year" not in page.get_text().lower() and "cbr" not in page.get_text().lower():
                continue
            yield pno, page, [_Tab(pno, t) for t in sorted(page.find_tables().tables, key=lambda t: t.bbox[1])]
    finally:
        doc.close()


def _words_above(page, y_top: float) -> list:
    return [w for w in page.get_text("words") if w[3] <= y_top + 2]


def _msa_params(page, tab: _Tab):
    """VDFs, LDF and direction factor (with their word boxes) from the words above the table, or None."""
    ws = _words_above(page, tab.bbox[1])
    idx = next((i for i, w in enumerate(ws) if w[4].upper() == "VDF"), None)
    if idx is None:
        return None
    vdf = []
    j = idx + 1
    while j < len(ws) and _num(ws[j][4]) is not None:
        vdf.append((ws[j][4], ws[j][:4]))
        j += 1
    k = next((i for i in range(j, len(ws)) if ws[i][4].upper() == "LDF"), None)
    if not vdf or k is None or k + 1 >= len(ws) or _num(ws[k + 1][4]) is None:
        return None
    ldf = (ws[k + 1][4], ws[k + 1][:4])
    d = next((i for i in range(k + 2, min(k + 8, len(ws))) if re.match(r"(?i)traffic|direction", ws[i][4])
              and i + 1 < len(ws) and (_num(ws[i + 1][4]) or 2) <= 1), None)
    direction = (ws[d + 1][4], ws[d + 1][:4]) if d is not None else None
    text = page.get_text("text", clip=pymupdf.Rect(0, 0, page.rect.width, tab.bbox[1]))
    m = re.search(r"Location\s*:?\s*([^\n]+)", text)
    loc = " ".join(m.group(1).split()) if m else ""
    return {"vdf": vdf, "ldf": ldf, "dir": direction, "location": loc}


def parse_msa_tables(fi: FileInfo) -> list[Fact]:
    out: list[Fact] = []
    params = None
    last_header = None
    groups: dict[str, list[tuple[int, dict]]] = {}  # location -> [(year, row data)]
    group_params: dict[str, tuple] = {}
    for pno, page, tabs in _pages(fi):
        for tab in tabs:
            if not ("year" in tab.header and "msa" in tab.header):
                continue
            here = _msa_params(page, tab)
            if here:
                params = (pno, here)
            elif params is None or tab.header != last_header:
                continue  # an MSA table without its VDF/LDF line: cannot be checked, not guessed
            last_header = tab.header
            ppage, p = params
            loc = p["location"] or "msa"
            gkey = f"{fi.doc_type.value}:MSAP#{_slug(loc)}"
            if gkey not in group_params:
                group_params[gkey] = (ppage, p)
            n = len(p["vdf"])
            for row in tab.rows:
                if not YEAR.match(row[0][0]):
                    continue
                nums = [(c, b, _num(c)) for c, b in row[1:] if _num(c) is not None]
                if len(nums) not in (2 * n + 1, 2 * n + 2):
                    continue
                groups.setdefault(gkey, []).append((int(row[0][0]), {"page": pno, "year": row[0], "nums": nums}))
    for gkey, rows in groups.items():
        ppage, p = group_params[gkey]
        n = len(p["vdf"])
        loc = p["location"]
        pk = gkey
        vdf_vals = [_num(v) for v, _ in p["vdf"]]
        ldf, dirf = _num(p["ldf"][0]), (_num(p["dir"][0]) if p["dir"] else 1.0)
        for k, (raw, box) in enumerate(p["vdf"], start=1):
            out.append(_fact(fi, ppage, pk, "msa_param", f"vdf_{k}", raw, box, _num(raw), method=Method.regex))
        out.append(_fact(fi, ppage, pk, "msa_param", "ldf", p["ldf"][0], p["ldf"][1], ldf, method=Method.regex))
        if p["dir"]:
            out.append(_fact(fi, ppage, pk, "msa_param", "dir_factor", p["dir"][0], p["dir"][1], dirf,
                             method=Method.regex))
        par_refs = [f"{pk}|vdf_{k}" for k in range(1, n + 1)] + [f"{pk}|ldf"] + ([f"{pk}|dir_factor"] if p["dir"] else [])
        rows.sort(key=lambda r: r[0])
        prev_cum_key = None
        prev_cum = None
        first_row = last_row = None
        opening = None
        for year, r in rows:
            key = f"{fi.doc_type.value}:MSA#{_slug(loc or 'msa')}.{year}"
            pg = r["page"]
            out.append(_fact(fi, pg, key, "msa_year", "year", r["year"][0], r["year"][1], year))
            if loc:
                out.append(_fact(fi, ppage, key, "msa_year", "location", loc, p["vdf"][0][1], loc, method=Method.derived,
                                 inputs=[f"{pk}|vdf_1"]))
            nums = r["nums"]
            traffic, msa, total = nums[:n], nums[n:2 * n], nums[2 * n]
            cum = nums[2 * n + 1] if len(nums) == 2 * n + 2 else None
            for k, (c, b, v) in enumerate(traffic, start=1):
                out.append(_fact(fi, pg, key, "msa_year", f"traffic_{k}", c, b, v))
            for k, (c, b, v) in enumerate(msa, start=1):
                out.append(_fact(fi, pg, key, "msa_year", f"msa_{k}", c, b, v))
            out.append(_fact(fi, pg, key, "msa_year", "total", total[0], total[1], total[2]))
            row_refs = [f"{key}|traffic_{k}" for k in range(1, n + 1)] + [f"{key}|msa_{k}" for k in range(1, n + 1)]
            exp = [traffic[k][2] * vdf_vals[k] * ldf * dirf * 365 / 1e6 for k in range(n)]
            diff = max(abs(msa[k][2] - exp[k]) for k in range(n))
            excess = max(max(0.0, abs(msa[k][2] - exp[k]) - msa_slack(exp[k], p["vdf"][k][0], traffic[k][0], msa[k][0]))
                         for k in range(n))
            shown = "; ".join(f"{msa[k][0]} vs {exp[k]:.4f}" for k in range(n))
            out.append(_fact(fi, pg, key, "msa_year", "msa_diff", shown, msa[0][1], round(diff, 6),
                             method=Method.derived, inputs=row_refs + par_refs))
            out.append(_fact(fi, pg, key, "msa_year", "msa_excess", shown + " (beyond rounding of the printed inputs)",
                             msa[0][1], round(excess, 6), method=Method.derived, inputs=row_refs + par_refs))
            out.append(_fact(fi, pg, key, "msa_year", "total_diff", f"{sum(m[2] for m in msa):.2f} vs {total[0]}",
                             total[1], round(abs(sum(m[2] for m in msa) - total[2]), 6), method=Method.derived,
                             inputs=[f"{key}|msa_{k}" for k in range(1, n + 1)] + [f"{key}|total"]))
            if cum is not None:
                out.append(_fact(fi, pg, key, "msa_year", "cumulative", cum[0], cum[1], cum[2]))
                base = prev_cum if prev_cum is not None else 0.0
                refs = [f"{key}|cumulative", f"{key}|total"] + ([f"{prev_cum_key}|cumulative"] if prev_cum_key else [])
                out.append(_fact(fi, pg, key, "msa_year", "cum_diff", f"{base:.2f} + {total[0]} vs {cum[0]}", cum[1],
                                 round(abs(base + total[2] - cum[2]), 6), method=Method.derived, inputs=refs))
                if opening is None:
                    opening = (year, key, cum)
                prev_cum, prev_cum_key = cum[2], key
            first_row = first_row or (year, key, traffic)
            last_row = (year, key, traffic)
        if opening:
            out.append(_fact(fi, ppage, pk, "msa_param", "opening_year", opening[0], opening[2][1], opening[0],
                             method=Method.derived, inputs=[f"{opening[1]}|cumulative"]))
        if first_row and last_row and last_row[0] > first_row[0]:
            span = last_row[0] - first_row[0]
            rates, refs = [], []
            for k in range(n):
                a, b = first_row[2][k][2], last_row[2][k][2]
                if a >= MIN_GROWTH_BASE and b > 0:
                    rates.append(((b / a) ** (1 / span) - 1) * 100)
                    refs += [f"{first_row[1]}|traffic_{k + 1}", f"{last_row[1]}|traffic_{k + 1}"]
            if rates:
                out.append(_fact(fi, ppage, pk, "msa_param", "growth_min_pct",
                                 f"lowest compound growth {first_row[0]}–{last_row[0]} over {len(rates)} classes",
                                 p["vdf"][0][1], round(min(rates), 3), "%", method=Method.derived, inputs=refs))
    return out


def parse_pcu_projection(fi: FileInfo) -> list[Fact]:
    out: list[Fact] = []
    loc = ""
    last_header = None
    seen: set[int] = set()
    for pno, page, tabs in _pages(fi):
        for tab in tabs:
            if not ("year" in tab.header and "pcu" in tab.header):
                continue
            text = page.get_text("text", clip=pymupdf.Rect(0, 0, page.rect.width, tab.bbox[1]))
            m = re.search(r"PCU\s+Projection\s+at\s+([A-Za-z .]+?)(?:\s+Road)?\s*\n", text, re.I)
            if m:
                loc = " ".join(m.group(1).split())
            elif tab.header != last_header:
                loc = loc or ""
            last_header = tab.header
            for row in tab.rows:
                if not YEAR.match(row[0][0]):
                    continue
                nums = [(c, b, _num(c)) for c, b in row[1:] if _num(c) is not None]
                if len(nums) < 3:
                    continue
                year = int(row[0][0])
                key = f"{fi.doc_type.value}:PCU#{_slug(loc or 'pcu')}.{year}"
                if year in seen:
                    key += f"~{pno}"
                seen.add(year)
                *parts, total = nums
                out.append(_fact(fi, pno, key, "pcu_year", "year", row[0][0], row[0][1], year))
                for k, (c, b, v) in enumerate(parts, start=1):
                    out.append(_fact(fi, pno, key, "pcu_year", f"pcu_{k}", c, b, v))
                out.append(_fact(fi, pno, key, "pcu_year", "total_pcu", total[0], total[1], total[2]))
                s = sum(v for _, _, v in parts)
                out.append(_fact(fi, pno, key, "pcu_year", "sum_diff", f"{s:g} vs {total[0]}", total[1],
                                 round(abs(s - total[2]), 6), method=Method.derived,
                                 inputs=[f"{key}|pcu_{k}" for k in range(1, len(parts) + 1)] + [f"{key}|total_pcu"]))
    return out


# ---------------- pavement design inputs ----------------
LAYERS = [(r"\bbc\b|bituminous concrete", "layer_bc_mm"), (r"\bdbm\b|dense\s+(?:graded\s+)?bituminous", "layer_dbm_mm"),
          (r"\bwmm\b|wet mix", "layer_wmm_mm"), (r"\bgsb\b|granular sub", "layer_gsb_mm"),
          (r"\bpqc\b|pavement quality|cement concrete pavement", "layer_pqc_mm"), (r"\bdlc\b|dry lean", "layer_dlc_mm")]


def layer_field(label: str) -> str | None:
    """'Reinforced WMM' -> layer_wmm_mm; None for anything else."""
    return next((f for pat, f in LAYERS if re.search(pat, label.lower())), None)
def _label(tab: _Tab, cell_box) -> str:
    cx = (cell_box[0] + cell_box[2]) / 2
    return " ".join(t for t, b in tab.header_cells if b[0] - 0.5 <= cx <= b[2] + 0.5).lower()


def _p90(values: list[float]) -> float | None:
    """Value where '% of results equal to or greater' crosses 90 (linear between the two bracketing results)."""
    v = sorted(values)
    n = len(v)
    if n < 2:
        return None
    pct = [(n - i) / n * 100 for i in range(n)]
    for i in range(n - 1):
        if pct[i] >= 90 >= pct[i + 1]:
            if pct[i] == pct[i + 1]:
                return v[i]
            return v[i] + (pct[i] - 90) / (pct[i] - pct[i + 1]) * (v[i + 1] - v[i])
    return None


def parse_pavement_design(fi: FileInfo) -> list[Fact]:
    out: list[Fact] = []
    def K(param: str) -> str:  # one record per design parameter, so the same parameter links across documents
        return f"{fi.doc_type.value}:DP#{param}"
    life = p90_rep = None
    crusts: dict[str, tuple[int, dict]] = {}  # "" main flexible, "service_", "rigid_", "service_rigid_"
    cbr_tests: list[tuple[str, float]] = []
    doc = pymupdf.open(fi.path)
    try:
        for pno, page in enumerate(doc, start=1):
            text = " ".join(page.get_text().split())
            if life is None:
                for sent in re.split(r"(?<=\.)\s+", text):
                    s = sent.lower()
                    if "flexible" in s and ("design life" in s or "design period" in s):
                        m = re.search(r"(\d{1,2})\s*years?", sent, re.I)
                        hit = page.search_for(m.group(0)) if m else []
                        if m and hit:
                            life = _fact(fi, pno, K("design_life_years"), "design_param", "design_life_years", m.group(1), hit[0],
                                         int(m.group(1)), "years", method=Method.regex)
                            break
            if p90_rep is None:
                m = re.search(r"90th\s+percentile\s+CBR[^%]{0,120}?\bis\s+(\d+(?:\.\d+)?)\s*%", text, re.I)
                hit = page.search_for(m.group(1) + "%") if m else []
                if m and hit:
                    p90_rep = _fact(fi, pno, K("p90_cbr_reported"), "design_param", "p90_cbr_reported", m.group(1), hit[-1],
                                    float(m.group(1)), "%", method=Method.regex)
            low = text.lower()
            if "cbr" not in low:
                continue
            for t in sorted(page.find_tables().tables, key=lambda t: t.bbox[1]):
                tab = _Tab(pno, t)
                head = " ".join(" ".join(c.split()) for c, _ in tab.header_cells).lower()
                if all(w in head for w in ("design", "cbr")) and ("thickness" in head or "traffic" in head):
                    # a crust table: main/service from its title, rigid when it has a PQC layer
                    title = page.get_text("text", clip=pymupdf.Rect(0, max(0, t.bbox[1] - 60), page.rect.width,
                                                                     t.bbox[1])).lower()
                    prefix = ("service_" if "service" in title else "") + ("rigid_" if "pqc" in head else "")
                    if prefix in crusts:
                        continue
                    texts = t.extract()
                    boxes = [r.cells for r in t.rows]
                    data = next((i for i, r in enumerate(texts) if r and re.match(r"^\d+\.?$", str(r[0] or "").strip())),
                                None)
                    if data is None:
                        continue
                    tab.header_cells = [(str(texts[i][j] or "").strip(), boxes[i][j]) for i in range(data)
                                        for j in range(len(texts[i])) if boxes[i][j] and str(texts[i][j] or "").strip()]
                    vals = {}
                    for j, c in enumerate(texts[data]):
                        b = boxes[data][j]
                        if b is None or _num(str(c or "")) is None:
                            continue
                        lab = _label(tab, b)
                        if "cbr" in lab or str(c).strip().endswith("%"):
                            vals["design_cbr_pct"] = (str(c).strip(), b)
                        elif "cvpd" in lab:
                            vals["design_cvpd"] = (str(c).strip(), b)
                        elif "traffic" in lab or "msa" in lab:
                            vals["design_traffic_msa"] = (str(c).strip(), b)
                        elif layer_field(lab):
                            vals[layer_field(lab)] = (str(c).strip(), b)
                    if any(k.startswith("layer_") for k in vals):
                        crusts[prefix] = (pno, vals)
                texts = t.extract()
                flat = " ".join(" ".join(str(c or "").split()) for r in texts[:6] for c in r).lower()
                if "cbr" in flat and "ascending" in flat:
                    # the test results are the first CBR column: rows that start with a chainage
                    boxes = [r.cells for r in t.rows]
                    for r, bx in zip(texts, boxes):
                        ch, val = str(r[0] or "").strip(), str(r[1] or "").strip() if len(r) > 1 else ""
                        if re.match(r"^\d{2,3}\+\d{3}$", ch) and _num(val) is not None and bx[0] and bx[1]:
                            n = len(cbr_tests) + 1
                            ck = f"{fi.doc_type.value}:CBR#{n}"
                            out.append(_fact(fi, pno, ck, "cbr_test", "cbr_pct", val, bx[1], _num(val), "%"))
                            out.append(_fact(fi, pno, ck, "cbr_test", "chainage", ch, bx[0], ch))
                            cbr_tests.append((ck, _num(val)))
    finally:
        doc.close()
    if life:
        out.append(life)
    crust = crusts.get("")
    for prefix, (pno, vals) in crusts.items():
        for fld, (raw, b) in vals.items():
            unit = {"design_cbr_pct": "%", "design_cvpd": "cvpd", "design_traffic_msa": "msa"}.get(fld, "mm")
            out.append(_fact(fi, pno, K(prefix + fld), "design_param", prefix + fld, raw, b, _num(raw), unit))
    if p90_rep:
        out.append(p90_rep)
    if len(cbr_tests) >= 2:
        p = _p90([v for _, v in cbr_tests])
        if p is not None:
            src = p90_rep.sources[0] if p90_rep else None
            out.append(Fact(record_type="design_param", record_key=K("p90_cbr_computed"), field="p90_cbr_computed",
                            value_raw=f"90th percentile of {len(cbr_tests)} test results", value_norm=round(p, 3),
                            unit="%", sources=[src] if src else [], method=Method.derived,
                            inputs=[f"{k}|cbr_pct" for k, _ in cbr_tests], extractor_ver=EXTRACTOR_VER))
            if p90_rep:
                out.append(Fact(record_type="design_param", record_key=K("p90_cbr_diff"), field="p90_cbr_diff",
                                value_raw=f"{p:.2f} computed vs {p90_rep.value_raw} reported",
                                value_norm=round(abs(p - p90_rep.value_norm), 6), unit="%", sources=[src],
                                method=Method.derived, inputs=[f"{K('p90_cbr_computed')}|p90_cbr_computed", f"{K('p90_cbr_reported')}|p90_cbr_reported"],
                                extractor_ver=EXTRACTOR_VER))
    # adopted design traffic against the cumulative MSA at the end of the design period (same report's table)
    if life and crust and "design_traffic_msa" in crust[1]:
        msa = parse_msa_tables(fi)
        opening = next((f for f in msa if f.field == "opening_year"), None)
        if opening:
            end = opening.value_norm + life.value_norm - 1
            row = next((f for f in msa if f.field == "cumulative" and f.record_key.endswith(f".{end}")), None)
            if row:
                adopted = _num(crust[1]["design_traffic_msa"][0])
                refs = [f"{row.record_key}|cumulative", f"{K('design_life_years')}|design_life_years", f"{opening.record_key}|opening_year"]
                out.append(_fact(fi, row.sources[0].page, K("required_msa"), "design_param", "required_msa",
                                 f"cumulative MSA in {end} (opening {opening.value_norm} + {life.value_norm} years − 1)",
                                 row.sources[0].bbox, row.value_norm, "msa", method=Method.derived, inputs=refs))
                out.append(_fact(fi, crust[0], K("msa_margin"), "design_param", "msa_margin", f"{adopted:g} − {row.value_norm:g}",
                                 crust[1]["design_traffic_msa"][1], round(adopted - row.value_norm, 6), "msa",
                                 method=Method.derived, inputs=[f"{K('design_traffic_msa')}|design_traffic_msa", f"{K('required_msa')}|required_msa"]))
    return out


# ---------------- Main Report: declared design values ----------------
SPEED = re.compile(r"design\s+speed\s*(?:of\s*)?(?:at\s+least\s*)?(\d{2,3})\s*(?:(?:-|–|to)\s*(\d{2,3}))?\s*"
                   r"(?:km/?h(?:r)?|kmph)\b", re.I)
LIFE = re.compile(r"(?:(\d{1,2})\s*years?\s+design\s+life|design\s+life\s+(?:of\s+)?(\d{1,2})\s*years?)", re.I)
MSA = re.compile(r"(?:designed\s+for|design\s+traffic\s+(?:of|is|as)?)\s*(\d+(?:\.\d+)?)\s*MSA", re.I)


def _hit(page, text: str):
    """Box of the first occurrence; a phrase that wraps onto the next line returns one box per line, joined here."""
    rs = page.search_for(text)
    if not rs:
        return None
    box = rs[0]
    for nxt in rs[1:]:
        prev_h = box.y1 - box.y0
        if 0 < nxt.y0 - box.y0 and nxt.y0 - box.y1 < max(prev_h, 1) * 1.2:
            box = box | nxt
        else:
            break
    return box


def parse_main_report_params(fi: FileInfo) -> list[Fact]:
    """Design values the report declares: design speed range, pavement design life and traffic, and the main
    carriageway layers. Each is cited to the words it was read from; the first clear statement wins."""
    out: list[Fact] = []
    K = lambda param: f"{fi.doc_type.value}:DP#{param}"
    speeds: list[tuple[int, int, object, str, str]] = []  # (page, value, rect, raw, which)
    life = msa = None
    layers: dict[str, tuple] = {}
    doc = pymupdf.open(fi.path)
    try:
        for pno, page in enumerate(doc, start=1):
            text = " ".join(page.get_text().split())
            for m in SPEED.finditer(text):
                for grp, which in ((1, "min"), (2, "max")):
                    if m.group(grp):
                        rect = _hit(page, m.group(grp) + ("-" if grp == 1 and m.group(2) else "")) or _hit(page, m.group(grp))
                        if rect:
                            speeds.append((pno, int(m.group(grp)), rect, m.group(grp), which))
                if not m.group(2):  # "at least 80 kmph": a minimum only
                    pass
            if life is None:
                for sent in re.split(r"(?<=\.)\s+", text):
                    m = LIFE.search(sent)
                    if m and "pavement" in sent.lower():
                        v = m.group(1) or m.group(2)
                        rect = _hit(page, m.group(0)) or _hit(page, f"{v} years")
                        if rect:
                            life = (pno, int(v), rect, v)
                            break
            if msa is None:
                m = MSA.search(text)
                rect = _hit(page, f"{m.group(1)} MSA") if m else None
                if m and rect:
                    msa = (pno, float(m.group(1)), rect, m.group(1))
            if not layers and "main carriageway" in text.lower():
                for t in page.find_tables().tables:
                    rows = t.extract()
                    head = " ".join(" ".join(str(c or "").split()) for c in rows[0]).lower() if rows else ""
                    if "main carriageway" not in head:
                        continue
                    boxes = [r.cells for r in t.rows]
                    for r, bx in zip(rows, boxes):
                        cells = [(" ".join(str(c or "").split()), b) for c, b in zip(r, bx) if b and str(c or "").strip()]
                        if not cells:
                            continue
                        fld = layer_field(cells[0][0])
                        mm = next(((c, b) for c, b in cells[1:] if re.fullmatch(r"\d+\s*mm", c)), None)
                        if fld and mm and fld not in layers:
                            layers[fld] = (pno, int(mm[0].split()[0]), mm[1], mm[0])
                    if layers:
                        break
    finally:
        doc.close()
    mins = [s for s in speeds if s[4] == "min"]
    maxs = [s for s in speeds if s[4] == "max"] or mins
    if mins:
        lo = min(mins, key=lambda s: s[1])
        out.append(_fact(fi, lo[0], K("design_speed_min_kmph"), "design_param", "design_speed_min_kmph", lo[3], lo[2],
                         lo[1], "km/h", method=Method.regex))
        hi = max(maxs, key=lambda s: s[1])
        out.append(_fact(fi, hi[0], K("design_speed_max_kmph"), "design_param", "design_speed_max_kmph", hi[3], hi[2],
                         hi[1], "km/h", method=Method.regex))
    if life:
        out.append(_fact(fi, life[0], K("design_life_years"), "design_param", "design_life_years", life[3], life[2],
                         life[1], "years", method=Method.regex))
    if msa:
        out.append(_fact(fi, msa[0], K("design_traffic_msa"), "design_param", "design_traffic_msa", msa[3], msa[2],
                         msa[1], "msa", method=Method.regex))
    for fld, (pno, v, b, raw) in layers.items():
        out.append(_fact(fi, pno, K(fld), "design_param", fld, raw, b, v, "mm"))
    return out


CITE = re.compile(r"\b(IRC|MoRTH|MORTH)\s*:?\s*(SP\s*:?\s*)?(\d{1,3})\s*[-:–]\s*((?:19|20)\d{2})\b")


def parse_code_citations(fi: FileInfo) -> list[Fact]:
    """Each code cited with an edition ('IRC:SP:84-2019') -> code 'IRC:SP:84', edition 2019. First mention per
    code and edition in the document; the citation text is the source."""
    out: list[Fact] = []
    seen: set[tuple[str, int]] = set()
    doc = pymupdf.open(fi.path)
    try:
        for pno, page in enumerate(doc, start=1):
            text = " ".join(page.get_text().split())
            for m in CITE.finditer(text):
                body = m.group(1).upper().replace("MORTH", "MoRTH")
                code = f"{body}:{'SP:' if m.group(2) else ''}{int(m.group(3))}"
                ed = int(m.group(4))
                if (code, ed) in seen:
                    continue
                rect = _hit(page, m.group(0))
                if rect is None:
                    continue
                seen.add((code, ed))
                key = f"{fi.doc_type.value}:CODE#{code}-{ed}"
                out.append(_fact(fi, pno, key, "code_citation", "code", m.group(0), rect, code, method=Method.regex))
                out.append(_fact(fi, pno, key, "code_citation", "edition", m.group(0), rect, ed, method=Method.regex))
    finally:
        doc.close()
    return out
