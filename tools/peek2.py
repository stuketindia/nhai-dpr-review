import glob, re, openpyxl, pymupdf
R="data/extracted/"
def F(n): return glob.glob(R+"**/"+n, recursive=True)[0]
# headings in schedules / main report
for n in []:#["Schedule A (NH-753B).pdf","Schedule B (NH-753B).pdf","Schedule C (NH-753B).pdf","Schedule D (NH-753B).pdf","NH 753B Draft DPR (Main Report)-R1.pdf"]:
    d=pymupdf.open(F(n)); heads=[]
    for i,pg in enumerate(d):
        for l in pg.get_text().split("\n"):
            l=l.strip()
            if re.match(r"^\d+(\.\d+){0,2}\.?\s+[A-Z][A-Za-z ,()/&-]{4,70}$", l): heads.append(f"p{i+1} {l}")
    print("\n####", n, len(heads)); print("\n".join(heads[:45]))
def rows(x, sheet, r0, r1, c=14):
    ws=openpyxl.load_workbook(F(x), read_only=True, data_only=True)[sheet]
    print(f"\n#### {x} [{sheet}]")
    for row in ws.iter_rows(min_row=r0, max_row=r1, max_col=c, values_only=True):
        v=[str(c)[:18] for c in row if c not in (None,"")]
        if v: print("  ", " | ".join(v))
rows("Curve Reports NH-753B.xlsx","HCR Data ",1,8,20)
rows("Curve Reports NH-753B.xlsx","VCR DATA",1,6,16)
rows("Cost Estimate - Road works (R4) (15.09.2026).xlsx","RECAP (HAM)",1,22,10)
rows("Cost Estimate - Road works (R4) (15.09.2026).xlsx","Abs-MCW(Wid)",1,14,10)
rows("Cost Estimate - Road works (R4) (15.09.2026).xlsx","TCS Schedule",1,8,12)
