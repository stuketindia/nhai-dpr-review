"""Copies of NH-753B files with sheets and headings renamed, standing in for a DPR that names things differently."""
import re
import shutil
import zipfile
from pathlib import Path


def rename_sheets(src: Path, dst: Path, renames: dict[str, str]) -> Path:
    """Rename workbook sheets by editing xl/workbook.xml only, so every cached cell value survives (re-saving with
    openpyxl would drop the cached results of formulas)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/workbook.xml":
                text = data.decode("utf-8")
                for old, new in renames.items():
                    text, n = re.subn(rf'name="\s*{re.escape(old)}\s*"', f'name="{new}"', text)
                    assert n == 1, f"sheet {old!r} not found in {src.name}"
                data = text.encode("utf-8")
            zout.writestr(item, data)
    return dst


def rename_deck_cells(src: Path, dst: Path, renames: dict[str, str]) -> Path:
    """Replace whole table-cell texts in a PowerPoint deck (exact text match, case and spaces ignored)."""
    from pptx import Presentation
    prs = Presentation(str(src))
    want = {" ".join(k.split()).lower(): v for k, v in renames.items()}
    done = 0
    for slide in prs.slides:
        for shape in slide.shapes:
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        new = want.get(" ".join(cell.text.split()).lower())
                        if new is not None:
                            cell.text = new
                            done += 1
    assert done, f"none of {list(renames)} found in {src.name}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(dst))
    return dst


def copy(src: Path, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, dst)
    return dst


def rename_workbook_labels(src: Path, dst: Path, renames: dict[str, str]) -> Path:
    """Change literal workbook labels without dropping cached formula results or formatting."""
    from xml.sax.saxutils import escape
    from html import unescape
    dst.parent.mkdir(parents=True, exist_ok=True)
    changed = set()
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == 'xl/sharedStrings.xml' or re.fullmatch(r'xl/worksheets/sheet\d+\.xml',item.filename):
                text = data.decode('utf-8')
                for old,new in renames.items():
                    def replace(m):
                        if unescape(m[1]).replace('\r\n','\n').replace('\r','\n') == old:
                            changed.add(old)
                            return '>'+escape(new)+'<'
                        return m[0]
                    text = re.sub(r'>([^<>]*)<',replace,text)
                data = text.encode('utf-8')
            zout.writestr(item,data)
    assert changed == set(renames), f'labels not found: {set(renames)-changed}'
    return dst


def rename_cell_texts(src: Path, dst: Path, renames: dict[str, str]) -> Path:
    """Change text cells (e.g. column headers) by editing xl/sharedStrings.xml only, so cached values survive."""
    import html
    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/sharedStrings.xml":
                text = data.decode("utf-8")
                for old, new in renames.items():
                    text, n = re.subn(rf'(<t(?: [^>]*)?>)\s*{re.escape(html.escape(old, quote=False))}\s*(</t>)',
                                      lambda m: m.group(1) + html.escape(new, quote=False) + m.group(2), text)
                    assert n >= 1, f"text {old!r} not found in {src.name}"
                data = text.encode("utf-8")
            zout.writestr(item, data)
    return dst
