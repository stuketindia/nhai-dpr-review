"""Core data model: every value is a Fact, and every Fact points back to its Source(s)."""
from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class DocType(str, Enum):
    schedule_a = "schedule_a"
    schedule_b = "schedule_b"
    schedule_c = "schedule_c"
    schedule_d = "schedule_d"
    main_report = "main_report"
    pavement_report = "pavement_report"
    traffic_report = "traffic_report"
    drainage_report = "drainage_report"
    engineering_report = "engineering_report"
    geotech_report = "geotech_report"
    field_data_volume = "field_data_volume"
    tcs_drawing = "tcs_drawing"
    tcs_schedule = "tcs_schedule"
    plan_profile = "plan_profile"
    road_furniture = "road_furniture"
    curve_report = "curve_report"
    cost_estimate = "cost_estimate"
    presentation = "presentation"
    alignment = "alignment"
    unknown = "unknown"


class Method(str, Enum):
    text_layer = "text_layer"
    pdf_metadata = "pdf_metadata"  # PDF page dimensions, rechecked by the verifier
    file_metadata = "file_metadata"  # supplied filename, rechecked against the inventory path
    excel_cell = "excel_cell"
    excel_formula = "excel_formula"  # the cell's formula text (checked against the formula, not the value)
    table_parse = "table_parse"
    regex = "regex"
    llm_map = "llm_map"
    llm_claim = "llm_claim"
    llm_link = "llm_link"
    ocr = "ocr"
    vision = "vision"
    symbol = "symbol"  # a sign found on a rendered drawing by shape and colour; re-detected by the verifier
    derived = "derived"
    joined = "joined"


class Verification(str, Enum):
    verified = "verified"
    needs_check = "needs_check"
    failed = "failed"


class ChainageSystem(str, Enum):
    design = "design"
    existing = "existing"
    unknown = "unknown"


class StructureType(str, Enum):
    VOP = "VOP"
    VUP = "VUP"
    LVUP = "LVUP"
    SVUP = "SVUP"
    PUP = "PUP"
    FLYOVER = "FLYOVER"
    MJB = "MJB"
    MNB = "MNB"
    ROB = "ROB"
    BOX_CULVERT = "BOX_CULVERT"
    PIPE_CULVERT = "PIPE_CULVERT"
    SLAB_CULVERT = "SLAB_CULVERT"
    CULVERT = "CULVERT"  # culvert of unstated type: we do not guess box/pipe
    FOB = "FOB"  # foot over bridge
    OTHER = "OTHER"


class Source(BaseModel):
    file_id: str
    file_name: str
    doc_type: DocType
    page: int | None = None  # 1-based
    bbox: tuple[float, float, float, float] | None = None  # PDF points
    sheet: str | None = None
    cell: str | None = None
    slide: int | None = None
    section: str | None = None
    table_id: str | None = None
    row: int | None = None
    col: int | None = None
    text_snippet: str = ""


class Fact(BaseModel):
    record_type: str
    record_key: str
    field: str
    value_raw: str
    value_norm: Any = None
    unit: str | None = None
    sources: list[Source] = Field(min_length=1)
    method: Method
    verification: Verification = Verification.needs_check
    reason: str = ""
    confidence: float = 1.0
    chainage_system: ChainageSystem | None = None
    # references to other facts as "record_key|field" (ids don't exist until stored)
    inputs: list[str] = Field(default_factory=list)
    extractor_ver: str


class Chunk(BaseModel):
    """A block of page text for search (part 3)."""
    file_id: str
    page: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    section: str | None = None
    text: str
    chainages: list[float] = Field(default_factory=list)
    method: Method = Method.text_layer
    verification: Verification = Verification.verified
