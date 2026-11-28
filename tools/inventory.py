import sys, os, fitz, zipfile
root = sys.argv[1]
for dp, _, fs in os.walk(root):
    for f in sorted(fs):
        p = os.path.join(dp, f); rel = os.path.relpath(p, root); mb = os.path.getsize(p)/1e6
        ext = f.lower().rsplit('.',1)[-1]
        if ext == 'pdf':
            d = fitz.open(p); n = len(d)
            textp = sum(1 for pg in d if len(pg.get_text().strip()) > 50)
            sizes = {}
            for pg in d:
                r = pg.rect; k = f"{round(r.width/72*25.4)}x{round(r.height/72*25.4)}mm"; sizes[k] = sizes.get(k,0)+1
            top = sorted(sizes.items(), key=lambda x:-x[1])[:3]
            print(f"{mb:7.1f}MB  {rel}\n          pages={n} with_text={textp} sizes={top}")
        elif ext == 'kmz':
            z = zipfile.ZipFile(p); print(f"{mb:7.1f}MB  {rel}\n          kmz: {z.namelist()[:5]}")
        else:
            print(f"{mb:7.1f}MB  {rel}")
