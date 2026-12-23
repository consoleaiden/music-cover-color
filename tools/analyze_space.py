# -*- coding: utf-8 -*-
"""空间定位分析：目标色在图中到底位于哪里、占多大、形状如何。"""
import os, re, json, glob, math
from PIL import Image
import numpy as np

DEMO = r"C:\Users\Administrator\Desktop\demo"
if not os.path.isdir(DEMO):
    DEMO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'samples'))
FILES = sorted(glob.glob(os.path.join(DEMO, '*.webp'))) or sorted(glob.glob(os.path.join(DEMO, 's*_*.png')))
HEX_RE = re.compile(r'([0-9A-Fa-f]{6})')


def hex2rgb(h):
    h = h.lstrip('#')
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.int16)


def load(p):
    im = Image.open(p)
    if im.mode != 'RGB':
        im = im.convert('RGB')
    return np.asarray(im, dtype=np.int16), im.size


rows = []
for p in FILES:/n    h = '#' + HEX_RE.search(os.path.basename(p)).group(1).upper()
    a, (W, H) = load(p)
    t = hex2rgb(h)
    d = np.abs(a - t).max(axis=2)
    for tol in (0, 2, 4, 8, 16):
        m = d <= tol
        if m.any():
            break
    n = int(m.sum())
    if n == 0:
        # 全图最近点
        d2 = d
        iy, ix = np.unravel_index(int(d2.argmin()), d2.shape)
        rows.append({'hex': h, 'W': W, 'H': H, 'tol': tol, 'n': 0, 'frac': 0.0,
                     'cx': -1, 'cy': -1, 'xmin': int(ix), 'xmax': int(ix),
                     'ymin': int(iy), 'ymax': int(iy), 'bbox_frac': 0.0,
                     'grid': [[0]*3 for _ in range(3)],
                     'edge_top': 0, 'edge_bot': 0, 'edge_left': 0, 'edge_right': 0,
                     'edge_area': 0, 'mind': int(d2.min())})
        print(f"{h} {W}x{H} NO MATCH within tol16, nearest d={int(d2.min())} at ({ix},{iy})", flush=True)
        continue
    ys, xs = np.nonzero(m)
    ys = ys.astype(float); xs = xs.astype(float)
    # 归一化质心
    cy = ys.mean() / (H - 1); cx = xs.mean() / (W - 1)
    row = {
        'hex': h, 'W': W, 'H': H, 'tol': tol, 'n': n,
        'frac': round(n / (W * H), 4),
        'cx': round(float(cx), 3), 'cy': round(float(cy), 3),
        'xmin': int(xs.min()), 'xmax': int(xs.max()),
        'ymin': int(ys.min()), 'ymax': int(ys.max()),
        'bbox_frac': round((xs.max() - xs.min() + 1) * (ys.max() - ys.min() + 1) / (W * H), 4),
    }
    # 区域统计：9宫格分布
    gy = np.clip((ys / H * 3).astype(int), 0, 2)
    gx = np.clip((xs / W * 3).astype(int), 0, 2)
    grid = [[0] * 3 for _ in range(3)]
    for i in range(n):
        grid[gy[i]][gx[i]] += 1
    row['grid'] = grid
    # 边界带命中率：四边各 5% 宽
    bw = max(1, int(min(W, H) * 0.05))
    row['edge_top'] = int(m[:bw].sum()); row['edge_bot'] = int(m[-bw:].sum())
    row['edge_left'] = int(m[:, :bw].sum()); row['edge_right'] = int(m[:, -bw:].sum())
    row['edge_area'] = int(bw * W * 2 + bw * H * 2)
    rows.append(row)

for r in rows:
    print(f"{r['hex']} {r['W']}x{r['H']} tol={r['tol']} n={r['n']} frac={r['frac']} "
          f"c=({r['cx']},{r['cy']}) bbox={r['bbox_frac']} "
          f"x[{r['xmin']},{r['xmax']}] y[{r['ymin']},{r['ymax']}]")
    print('   grid', r['grid'], 'edgeT/B/L/R', r['edge_top'], r['edge_bot'], r['edge_left'], r['edge_right'], '/area', r['edge_area'])

json.dump(rows, open(os.path.join(os.path.dirname(__file__), 'space.json'), 'w'), indent=1)
