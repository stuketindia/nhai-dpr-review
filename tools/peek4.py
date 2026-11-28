import pymupdf, glob, re
def F(n): return glob.glob("data/extracted/**/"+n, recursive=True)[0]
d = pymupdf.open(F("Schedule B (NH-753B).pdf"))
for pno in [11, 12, 13, 33, 34, 35, 36, 37, 41]:
    p = d[pno-1]
    for t in p.find_tables().tables:
        ex = t.extract()
        print(f"p{pno} rows={len(ex)} cols={t.col_count} hdr0={[str(c)[:14] if c else c for c in ex[0]]}")
        for r in ex[1:5]: print("     ", [str(c)[:14] if c else c for c in r])
a = pymupdf.open(F("Schedule A (NH-753B).pdf"))
for pno in [6, 7, 8]:
    p = a[pno-1]
    for t in p.find_tables().tables:
        ex = t.extract(); print(f"A p{pno} rows={len(ex)} hdr={[str(c)[:14] if c else c for c in ex[0]]}"); print("     ", [str(c)[:14] if c else c for c in ex[min(3,len(ex)-1)]])
