import glob, pymupdf, re
d = pymupdf.open(glob.glob("data/extracted/**/NH 753B - Plan & Profile.pdf", recursive=True)[0])
p = d[5]
lines = []
for b in p.get_text("dict")["blocks"]:
    for ln in b.get("lines", []):
        t = "".join(s["text"] for s in ln["spans"]).strip()
        if re.search(r"HIP|R =|Lc|Ls|Design Speed|e\(%\)|Δ|^N =|^E =", t):
            lines.append((round(ln["bbox"][0]), round(ln["bbox"][1]), round(ln["bbox"][2]), t, ln["dir"]))
for l in lines: print(l)
print(p.rect, d.page_count)
