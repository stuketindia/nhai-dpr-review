"""Re-reading tools. Each returns Candidates: values found in the source, each with where it was found.
The agent can only ever pick one of these; it has no way to type in a value of its own."""
from __future__ import annotations

from dataclasses import dataclass, field

import pymupdf
from openpyxl.utils import column_index_from_string, get_column_letter

from ..models import Method, Source
from ..verify import VerifyContext, exact_hits
from .tickets import Ticket


@dataclass
class Candidate:
    cand_id: str
    value_raw: str
    source: Source
    method: Method
    evidence: str = ""

    def brief(self) -> dict:
        s = self.source
        where = f"{s.sheet}!{s.cell}" if s.sheet else f"p{s.page} {tuple(round(v) for v in s.bbox or ())}"
        return {"cand_id": self.cand_id, "value": self.value_raw, "where": where, "evidence": self.evidence}


@dataclass
class Toolbox:
    ticket: Ticket
    ctx: VerifyContext
    llm: object | None = None
    found: dict[str, Candidate] = field(default_factory=dict)

    @property
    def src(self) -> Source:
        return self.ticket.fact.sources[0]

    def _add(self, value: str, source: Source, method: Method, evidence: str) -> Candidate:
        c = Candidate(f"c{len(self.found) + 1}", value, source, method, evidence)
        self.found[c.cand_id] = c
        return c

    def _src(self, **kw) -> Source:
        return self.src.model_copy(update=kw)

    # ---- PDF tools ----
    def reread_bbox(self, pad: float = 8) -> list[Candidate]:
        s = self.src
        if not (s.page and s.bbox):
            return []
        page = self.ctx.pdf(s.file_id)[s.page - 1]
        area = pymupdf.Rect(s.bbox) + (-pad, -pad, pad, pad)
        hits = exact_hits(page, self.ticket.fact.value_raw, area)
        if hits:
            return [self._add(self.ticket.fact.value_raw, self._src(bbox=tuple(round(v, 2) for v in h)),
                              Method.text_layer, f"exact text found within {pad} pt") for h in hits]
        words = page.get_text("words", clip=area)
        return [self._add(w[4], self._src(bbox=tuple(round(v, 2) for v in w[:4])), Method.text_layer,
                          f"word near the original box (+{pad} pt)") for w in words[:12]]

    def reparse_table(self, strategy: str = "text") -> list[Candidate]:
        s = self.src
        if not (s.page and s.bbox):
            return []
        page = self.ctx.pdf(s.file_id)[s.page - 1]
        cx, cy = (s.bbox[0] + s.bbox[2]) / 2, (s.bbox[1] + s.bbox[3]) / 2
        out = []
        for t in page.find_tables(strategy=strategy).tables:
            for row in t.rows:
                for cell in row.cells:
                    if cell and cell[0] <= cx <= cell[2] and cell[1] <= cy <= cell[3]:
                        text = " ".join(page.get_text("text", clip=pymupdf.Rect(cell)).split())
                        if text:
                            out.append(self._add(text, self._src(bbox=tuple(round(v, 2) for v in cell)),
                                                 Method.table_parse, f"cell re-parsed with strategy={strategy}"))
        return out

    def neighbour_pages(self) -> list[Candidate]:
        s = self.src
        if not s.page:
            return []
        doc = self.ctx.pdf(s.file_id)
        out = []
        for p in (s.page - 1, s.page + 1):
            if 1 <= p <= len(doc):
                for h in exact_hits(doc[p - 1], self.ticket.fact.value_raw)[:3]:
                    out.append(self._add(self.ticket.fact.value_raw,
                                         self._src(page=p, bbox=tuple(round(v, 2) for v in h)),
                                         Method.text_layer, f"same text on neighbouring page {p}"))
        return out

    def crop_vision(self) -> list[Candidate]:
        s = self.src
        if not (self.llm and s.page and s.bbox):
            return []
        page = self.ctx.pdf(s.file_id)[s.page - 1]
        clip = pymupdf.Rect(s.bbox) + (-20, -20, 20, 20)
        png = page.get_pixmap(dpi=300, clip=clip).tobytes("png")
        a, b = " ".join(self.llm.ocr_page(png).split()), " ".join(self.llm.ocr_page(png).split())
        if a and a == b:
            return [self._add(a, self._src(bbox=tuple(round(v, 2) for v in clip)), Method.vision,
                              "two image reads agree (double_read)")]
        return []

    # ---- Excel tool ----
    def excel_neighbours(self) -> list[Candidate]:
        s = self.src
        if not (s.sheet and s.cell):
            return []
        wb = self.ctx.xlsx(s.file_id)
        names = {n.strip().lower(): n for n in wb.sheetnames}
        ws = wb[names[s.sheet.strip().lower()]]
        col = column_index_from_string("".join(ch for ch in s.cell if ch.isalpha()))
        row = int("".join(ch for ch in s.cell if ch.isdigit()))
        out = []
        for dr in (0, -1, 1):
            for dc in (0, -1, 1):
                r, c = row + dr, col + dc
                if r < 1 or c < 1:
                    continue
                v = ws.cell(r, c).value
                if v is None:
                    continue
                raw = str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)
                out.append(self._add(raw.strip(), self._src(cell=f"{get_column_letter(c)}{r}", row=r, col=c),
                                     Method.excel_cell, "same cell" if (dr, dc) == (0, 0) else "neighbouring cell"))
        return out

    TOOLS = {
        "reread_bbox": "Look again inside the original box, widened by `pad` points (8 or 20).",
        "reparse_table": "Re-parse the table on this page with strategy 'lines' or 'text'; returns the cell at the same place.",
        "neighbour_pages": "Look for the same text on the previous/next page (tables that continue).",
        "crop_vision": "Read the region as an image, twice; only returns a value if both reads agree.",
        "excel_neighbours": "Show the Excel cell and its 8 neighbours (catches column shifts).",
        "choose": "Finish: pick one candidate by cand_id. Only ids returned by tools are accepted.",
        "give_up": "Finish without a choice; the officer will look at it.",
    }

    def call(self, name: str, args: dict) -> list[Candidate]:
        if name == "reread_bbox":
            return self.reread_bbox(float(args.get("pad", 8)))
        if name == "reparse_table":
            return self.reparse_table(args.get("strategy", "text") if args.get("strategy") in ("lines", "text") else "text")
        if name in ("neighbour_pages", "crop_vision", "excel_neighbours"):
            return getattr(self, name)()
        raise ValueError(f"unknown tool {name}")
