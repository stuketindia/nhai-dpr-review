import glob, openpyxl, pymupdf
R="data/extracted/"
def F(n): return glob.glob(R+"**/"+n, recursive=True)[0]
def cells(x, sheet, r0, r1, c1=20):
    ws=openpyxl.load_workbook(F(x), data_only=True)[sheet]
    print(f"\n#### [{sheet}] dims={ws.dimensions}")
    for row in ws.iter_rows(min_row=r0, max_row=r1, max_col=c1):
        v=[f"{c.coordinate}={str(c.value)[:22]!r}" for c in row if c.value not in (None,"")]
        if v: print("  ", " ".join(v))
CE="Cost Estimate - Road works (R4) (15.09.2026).xlsx"; CR="Curve Reports NH-753B.xlsx"
cells(CR,"HCR Data ",1,3,24)
cells(CR,"VCR DATA",1,3,18)
cells(CE,"TCS Schedule",3,7,10)
cells(CE,"Abs-MCW(Wid)",4,9,10)
cells(CE,"RECAP (HAM)",4,6,6)
cells(CE,"RECAP (HAM)",20,26,6)
# Schedule B VUP table words
d=pymupdf.open(F("Schedule B (NH-753B).pdf")); p=d[10]
t=p.find_tables(); print("\nSchedB p11 find_tables:", len(t.tables))
for tb in t.tables[:3]: print(tb.bbox, tb.extract()[:4])
w=[x for x in p.get_text("words") if x[4] in ("130+250","1","x","20")][:6]; print(w)
d=pymupdf.open(F("TCS Schedule NH-753B (02-09-2026).pdf")); t=d[0].find_tables(); print("\nTCS find_tables:", len(t.tables)); 
for tb in t.tables[:1]: print(tb.extract()[:3], len(tb.extract()))
d=pymupdf.open(F("NH 753B - Plan & Profile.pdf")); import re
for i in [5]:
    tx=d[i].get_text(); print("\nP&P p6 labels:", re.findall(r"(HIP CH\. [\d+.]+ KM|R = [\d.]+ m|Design Speed \(V\) = \d+ km/h|e\(%\) =[\d.]+)", tx))
