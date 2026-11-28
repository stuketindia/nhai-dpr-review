import sys, glob, openpyxl, pymupdf
R="data/extracted/"
for x in glob.glob(R+"**/*.xlsx", recursive=True):
    wb = openpyxl.load_workbook(x, read_only=True, data_only=True)
    print("XLSX", x.split('/')[-1]); 
    for ws in wb.worksheets[:40]: print("   ", ws.title, ws.max_row, "x", ws.max_column)
def pg(f, i, n=900):
    d = pymupdf.open(glob.glob(R+"**/"+f, recursive=True)[0]); print(f"\n==== {f} p{i+1}\n", d[i].get_text()[:n])
pg("Schedule C (NH-753B).pdf", 3)
pg("Schedule B (NH-753B).pdf", 10)
pg("NH 753B - Plan & Profile.pdf", 5, 700)
pg("TCS Schedule NH-753B (02-09-2026).pdf", 0, 700)
