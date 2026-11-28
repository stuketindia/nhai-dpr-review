import glob, pymupdf
from dpr_ingest.inventory import inspect
from dpr_ingest.parsers import pdf_tables as P
from pathlib import Path
fi = inspect(Path(glob.glob("data/extracted/**/Schedule B*.pdf", recursive=True)[0]))
st = P._Doc(fi=fi, doc=pymupdf.open(fi.path))
for p in range(1, 38):
    for t in P.extract_tables(st, p):
        if p >= 33:
            print(p, t.table_id, "SECTION:", t.section[:70], "| type:", P.map_structure_type(t.section).value)
            if t.rows: print("   label of cells:", [(c.text, P.map_label(t.label_for(c))) for c in t.rows[0]][:10])
