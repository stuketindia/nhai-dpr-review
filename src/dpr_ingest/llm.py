"""The only place an AI model is used in part 1.

Two jobs: (1) turn prose sentences into design_param facts, (2) read pages that are pictures.
Every claim must be found verbatim on the page inside the chunk it came from, or it is rejected.
With no GEMINI_API_KEY set, get_llm() returns None and callers skip these steps."""
from __future__ import annotations

import difflib
import json
import os
import re
from typing import Protocol

import pymupdf

from .inventory import FileInfo
from .models import Chunk, Fact, Method, Source, Verification
from .normalize import parse_quantity
from .verify import exact_hits

EXTRACTOR_VER = "llm-0.1"
ALLOWED_FIELDS = {"design_speed_kmph", "lane_width_m", "carriageway_width_m", "paved_shoulder_m",
                  "median_width_m", "row_width_m", "total_project_cost_cr", "project_length_km"}
PROSE_SECTIONS = re.compile(r"design standards|design speed|carriageway|typical cross section|project cost", re.I)
OCR_AGREE = 0.98

CLAIM_PROMPT = """You extract design values from a highway Detailed Project Report.
Return a JSON list. Each item: {{"field": one of {fields}, "value_raw": the value EXACTLY as written in the
text (copy the characters, no unit conversion), "unit": unit as written or null,
"applies_from": chainage text or null, "applies_to": chainage text or null}}.
Only include values the text states explicitly. If none, return [].

TEXT:
{text}"""

OCR_PROMPT = ("Transcribe all text on this page exactly as printed, including table cells row by row "
              "separated by ' | '. Do not summarise, correct or add anything.")


class LLM(Protocol):
    def extract_claims(self, text: str, schema_hint: str) -> list[dict]: ...
    def ocr_page(self, png: bytes) -> str: ...
    def agent_step(self, prompt: str, history: list[dict]) -> dict: ...
    def ask_json(self, prompt: str) -> dict: ...


class GeminiLLM:
    def __init__(self, api_key: str, model: str):
        from google import genai
        self._genai = genai
        self.client = genai.Client(api_key=api_key)
        self.model = model

    def _cfg(self, json_mode: bool):
        from google.genai import types
        return types.GenerateContentConfig(temperature=0,
                                           response_mime_type="application/json" if json_mode else "text/plain")

    def extract_claims(self, text: str, schema_hint: str) -> list[dict]:
        prompt = CLAIM_PROMPT.format(fields=schema_hint, text=text)
        resp = self.client.models.generate_content(model=self.model, contents=prompt, config=self._cfg(True))
        try:
            data = json.loads(resp.text or "[]")
        except json.JSONDecodeError:
            return []
        return data if isinstance(data, list) else []

    def ocr_page(self, png: bytes) -> str:
        from google.genai import types
        resp = self.client.models.generate_content(
            model=self.model, config=self._cfg(False),
            contents=[types.Part.from_bytes(data=png, mime_type="image/png"), OCR_PROMPT])
        return resp.text or ""

    def ask_json(self, prompt: str) -> dict:
        """An AI check's question (ai_review.py): a JSON object, or {} when the reply is not one."""
        resp = self.client.models.generate_content(model=self.model, contents=prompt, config=self._cfg(True))
        try:
            data = json.loads(resp.text or "{}")
        except json.JSONDecodeError:
            return {}
        return data if isinstance(data, dict) else {}

    def agent_step(self, prompt: str, history: list[dict]) -> dict:
        """One decision for the exception agent, as JSON {tool, args, reason}. The runner enforces the rules."""
        resp = self.client.models.generate_content(model=self.model, contents=prompt, config=self._cfg(True))
        try:
            data = json.loads(resp.text or "{}")
        except json.JSONDecodeError:
            return {"tool": "give_up", "args": {}, "reason": "unparseable model reply"}
        return data if isinstance(data, dict) else {"tool": "give_up", "args": {}, "reason": "bad reply shape"}


def get_llm() -> LLM | None:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    return GeminiLLM(key, os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"))


def claims_to_facts(chunk: Chunk, claims: list[dict], fi: FileInfo) -> tuple[list[Fact], list[dict]]:
    """Keep a claim only if its exact text is on the page inside the chunk's box."""
    facts, rejected = [], []
    with pymupdf.open(fi.path) as doc:
        page = doc[chunk.page - 1]
        clip = pymupdf.Rect(chunk.bbox) + (-2, -2, 2, 2) if chunk.bbox else page.rect
        for n, c in enumerate(claims):
            if not isinstance(c, dict):
                rejected.append({"field": "", "value_raw": str(c)[:100], "page": chunk.page, "claim": str(c)[:200],
                                 "reason": "bad_claim_shape"}); continue
            fld, raw = str(c.get("field", "")), str(c.get("value_raw", "")).strip()
            base = {"field": fld, "value_raw": raw, "page": chunk.page, "claim": c}
            if fld not in ALLOWED_FIELDS:
                rejected.append({**base, "reason": "field_not_allowed"}); continue
            hits = exact_hits(page, raw, clip) if raw else []
            if not hits:
                rejected.append({**base, "reason": "claim_not_in_source"}); continue
            num, unit = parse_quantity(raw)
            facts.append(Fact(
                record_type="design_param", record_key=f"{fi.doc_type.value}:{fld}@p{chunk.page}#{n}",
                field=fld, value_raw=raw, value_norm=num if num is not None else raw, unit=c.get("unit") or unit,
                sources=[Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, page=chunk.page,
                                bbox=tuple(round(v, 2) for v in hits[0]), section=chunk.section,
                                text_snippet=_snippet(chunk.text, raw))],
                method=Method.llm_claim, extractor_ver=EXTRACTOR_VER,
                reason=json.dumps({k: c.get(k) for k in ("applies_from", "applies_to") if c.get(k)})))
    return facts, rejected


def _snippet(text: str, raw: str, width: int = 90) -> str:
    i = text.find(raw)
    return text[max(0, i - width): i + len(raw) + width] if i >= 0 else text[:200]


def _norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def render_png(fi: FileInfo, page_no: int, clip=None, dpi: int = 200) -> bytes:
    with pymupdf.open(fi.path) as doc:
        return doc[page_no - 1].get_pixmap(dpi=dpi, clip=clip).tobytes("png")


def ocr_scanned_page(fi: FileInfo, page_no: int, llm: LLM) -> Chunk:
    """Read a picture page twice; agree -> verified, disagree -> needs_check (first read kept)."""
    png = render_png(fi, page_no)
    a, b = llm.ocr_page(png), llm.ocr_page(png)
    ratio = difflib.SequenceMatcher(None, _norm_text(a), _norm_text(b)).ratio()
    with pymupdf.open(fi.path) as doc:
        rect = tuple(doc[page_no - 1].rect)
    from .parsers.pdf_text import find_chainages
    return Chunk(file_id=fi.file_id, page=page_no, bbox=rect, section=f"[read from image, agreement {ratio:.2f}]",
                 text=a, chainages=find_chainages(a), method=Method.vision,
                 verification=Verification.verified if ratio >= OCR_AGREE else Verification.needs_check)


if __name__ == "__main__":  # live smoke test: GEMINI_API_KEY=... uv run python -m dpr_ingest.llm --smoke
    import sys
    from pathlib import Path
    from .inventory import inspect
    from .parsers.pdf_text import chunks
    llm = get_llm()
    if llm is None or "--smoke" not in sys.argv:
        sys.exit("set GEMINI_API_KEY and pass --smoke")
    fi = inspect(next(Path("data/extracted").rglob("*Main Report*.pdf")))
    for ch in chunks(fi):
        if ch.section and PROSE_SECTIONS.search(ch.section):
            facts, rej = claims_to_facts(ch, llm.extract_claims(ch.text, ", ".join(sorted(ALLOWED_FIELDS))), fi)
            for f in facts:
                print("KEPT    ", f.field, repr(f.value_raw), "p", f.sources[0].page)
            for r in rej:
                print("REJECTED", r["field"], repr(r["value_raw"]), r["reason"])
