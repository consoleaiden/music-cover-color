# -*- coding: utf-8 -*-
"""把"与目标色 ΔE<4"的像素标出来，看目标色落在画面什么位置。"""
import os, sys, json, glob
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB

SIZE = 96
HERE = os.path.dirname(os.path.abspath(__file__))


def load():
    out = []
    for f in sorted(glob.glob(os.path.join(HERE, '..', 'bench', 'verify', '*.json'))):
        d = json.load(open(f))
        h = os.path.basename(f)[:-5]
        out.append((h, np.array(d['px'], float).reshape(SIZE, SIZE, 3)))
    return out


def main():
    data = load()
    cols, cell = 5, 196
    rows = (len(data) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * cell, rows * cell), (250, 250, 250))
    print(f"{'target':9s} {'覆盖%':>6s} {'质心x,y':>10s} {'L':>5s} {'C':>5s}")
    for i, (h, a) in enumerate(data):
        tl = LB.rgb2lab(LB.hex2rgb(h))
        lab = LB.rgb2lab(a)
        d = np.array([[LB.de00(lab[y, x], tl) for x in range(SIZE)] for y in range(SIZE)])
        m = d < 4
        cov = m.mean() * 100
        if m.any():
            ys, xs = np.nonzero(m)
            cx, cy = xs.mean(), ys.mean()
        else:
            cx = cy = float('nan')
        print(f'{h:9s} {cov:5.1f}% {cx:5.0f},{cy:5.0f} {tl[0]:5.1f} {np.hypot(tl[1],tl[2]):5.1f}')
        ov = a.copy()
        ov[m] = [255, 0, 0]
        ox, oy = (i % cols) * cell + 3, (i // cols) * cell + 3
        sheet.paste(Image.fromarray(a.astype(np.uint8)).resize((92, 92), Image.NEAREST), (ox, oy))
        sheet.paste(Image.fromarray(ov.astype(np.uint8)).resize((92, 92), Image.NEAREST), (ox + 94, oy))
    sheet.save(os.path.join(HERE, 'where.png'))
    print('saved where.png', sheet.size)


if __name__ == '__main__':
    main()
