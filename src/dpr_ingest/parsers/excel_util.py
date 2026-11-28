"""Small helpers shared by the Excel parsers."""
from __future__ import annotations

from collections.abc import Iterator

import openpyxl
from openpyxl.utils import get_column_letter

from ..inventory import FileInfo
from ..models import ChainageSystem, Fact, Method, Source

MAX_ROWS = 5000
EXTRACTOR_VER = "excel-0.1"


def open_wb(fi: FileInfo):
    return openpyxl.load_workbook(fi.path, read_only=True, data_only=True)


def get_sheet(wb, name: str):
    """Find a sheet ignoring case and stray spaces ('HCR Data ' == 'HCR Data')."""
    want = name.strip().lower()
    for n in wb.sheetnames:
        if n.strip().lower() == want:
            return wb[n]
    raise KeyError(name)


def sheets_starting(wb, *prefixes: str) -> list:
    p = tuple(x.lower() for x in prefixes)
    return [wb[n] for n in wb.sheetnames if n.strip().lower().startswith(p)]


class XCell:
    """A cell value with its address (read-only cells don't always carry one)."""
    __slots__ = ("value", "row", "col")

    def __init__(self, value, row: int, col: int):
        self.value, self.row, self.col = value, row, col

    @property
    def coordinate(self) -> str:
        return f"{get_column_letter(self.col)}{self.row}"

    @property
    def empty(self) -> bool:
        return self.value is None or (isinstance(self.value, str) and not self.value.strip())


def grid(ws, min_row: int = 1, max_col: int = 60) -> Iterator[list[XCell]]:
    """Rows as XCell lists. Stops after 20 consecutive empty rows or MAX_ROWS (junk-dimension sheets)."""
    empty_run = 0
    for r_idx, row in enumerate(ws.iter_rows(min_row=min_row, max_row=min_row + MAX_ROWS, max_col=max_col,
                                             values_only=True), start=min_row):
        cells = [XCell(v, r_idx, c) for c, v in enumerate(row, start=1)]
        if all(c.empty for c in cells):
            empty_run += 1
            if empty_run >= 20:
                return
            continue
        empty_run = 0
        yield cells


def rows(ws, header_row: int, stop_col: str = "A") -> Iterator[tuple[int, dict[str, XCell]]]:
    """Data rows under a one-line header, keyed by header text (stripped)."""
    it = grid(ws, min_row=header_row)
    header = next(it, None)
    if header is None:
        return
    names = [str(c.value).strip() if not c.empty else f"col_{c.col}" for c in header]
    stop_idx = openpyxl.utils.column_index_from_string(stop_col) - 1
    seen = False
    for cells in it:
        if cells[stop_idx].empty:
            if seen:
                return
            continue
        seen = True
        yield cells[0].row, {names[i]: c for i, c in enumerate(cells) if i < len(names)}


def cell_fact(fi: FileInfo, ws, cell: XCell, *, record_type: str, record_key: str, field: str,
              value_norm, unit: str | None = None, header: str | None = None,
              chainage_system: ChainageSystem | None = None) -> Fact:
    raw = cell.value if isinstance(cell.value, str) else repr(cell.value) if isinstance(cell.value, float) else str(cell.value)
    if isinstance(cell.value, float) and cell.value.is_integer():
        raw = str(int(cell.value)) if abs(cell.value) < 1e15 else raw
    return Fact(record_type=record_type, record_key=record_key, field=field, value_raw=str(raw).strip(),
                value_norm=value_norm, unit=unit,
                sources=[Source(file_id=fi.file_id, file_name=fi.name, doc_type=fi.doc_type, sheet=ws.title,
                                cell=cell.coordinate, row=cell.row, col=cell.col, section=header,
                                text_snippet=str(cell.value)[:200])],
                method=Method.excel_cell, chainage_system=chainage_system, extractor_ver=EXTRACTOR_VER)
