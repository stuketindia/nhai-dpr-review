import pymupdf, glob, sys
for f in sorted(glob.glob('data/extracted/**/*.pdf', recursive=True)):
    if 'Plan & Profile' in f or 'Furniture' in f: continue
    d = pymupdf.open(f); out = []
    for i, p in enumerate(d, 1):
        t = p.get_text(); n = sum(1 for c in t if not c.isspace())
        area = abs(p.rect)
        cov = sum(abs(r & p.rect) for img in p.get_images() for r in p.get_image_rects(img[0])) / area
        if cov >= 0.3 and n < 400: out.append((i, n, round(cov, 2)))
    print(f.split('/')[-1][:40], out)
