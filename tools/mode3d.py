# -*- coding: utf-8 -*-
"""3D 密度峰（KDE on Lab histogram）作为主导色估计。
参数只有 bin 尺寸与平滑 sigma；扫一遍并做留一选择。"""
import os, sys, itertools
import numpy as np
from scipy import ndimage as ndi
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, prep


def kde_mode(lab, flat, binL=5.0, binAB=8.0, sigma=1.0, radius=10.0, agg='mean'):
    L = lab[..., 0].ravel()
    A = lab[..., 1].ravel()
    B = lab[..., 2].ravel()
    l0, l1 = 0.0, 100.0
    a0, a1 = -80.0, 80.0
    b0, b1 = -80.0, 80.0
    nl = int(np.ceil((l1 - l0) / binL))
    na = int(np.ceil((a1 - a0) / binAB))
    nb = int(np.ceil((b1 - b0) / binAB))
    il = np.clip(((L - l0) / binL).astype(int), 0, nl - 1)
    ia = np.clip(((A - a0) / binAB).astype(int), 0, na - 1)
    ib = np.clip(((B - b0) / binAB).astype(int), 0, nb - 1)
    H = np.zeros((nl, na, nb))
    np.add.at(H, (il, ia, ib), 1.0)
    Hs = ndi.gaussian_filter(H, sigma=sigma, mode='nearest')
    k = np.unravel_index(np.argmax(Hs), Hs.shape)
    cL = l0 + (k[0] + 0.5) * binL
    cA = a0 + (k[1] + 0.5) * binAB
    cB = b0 + (k[2] + 0.5) * binAB
    cen = np.array([cL, cA, cB])
    d = np.sqrt(((lab - cen) ** 2).sum(2)).ravel()
    m = d < radius
    if not m.any():
        return cen, 0.0
    if agg == 'mean':
        c = flat[m].mean(0)
    elif agg == 'median':
        c = np.median(flat[m], axis=0)
    else:  # 峰值像素本身的均值
        c = flat[np.argmin(d)]
    return LB.rgb2lab(c), m.mean()


def main():
    data = load()
    pre = []
    for h, a in data:
        lab, L, C, sd = prep(a)
        pre.append((h, a, lab, a.reshape(-1, 3), LB.rgb2lab(LB.hex2rgb(h))))

    grid = list(itertools.product((4.0, 5.0, 6.0, 8.0), (6.0, 8.0, 10.0), (0.8, 1.2, 1.8), (8.0, 10.0, 14.0), ('mean', 'median')))
    print(f'组合数 {len(grid)}')
    res = []
    for binL, binAB, sigma, radius, agg in grid:
        ds = []
        for h, a, lab, flat, tl in pre:
            c, _ = kde_mode(lab, flat, binL, binAB, sigma, radius, agg)
            ds.append(LB.de00(c, tl))
        ds = np.array(ds)
        res.append((ds.mean(), int((ds < 5).sum()), binL, binAB, sigma, radius, agg, ds))
    res.sort(key=lambda r: r[0])
    print('前 12：')
    for r in res[:12]:
        print(f'  mean={r[0]:6.2f} hit<5={r[1]:2d} max={r[7].max():6.2f} '
              f'binL={r[2]} binAB={r[3]} sigma={r[4]} r={r[5]} agg={r[6]}')

    # 留一：在 18 张上选参数
    best = res[0]
    bp = best[2:7]
    loo = []
    for i in range(len(pre)):
        bm, bpp = 1e9, None
        for binL, binAB, sigma, radius, agg in grid:
            s = 0
            for j in range(len(pre)):
                if j == i:
                    continue
                h, a, lab, flat, tl = pre[j]
                s += LB.de00(kde_mode(lab, flat, binL, binAB, sigma, radius, agg)[0], tl)
            if s < bm:
                bm, bpp = s, (binL, binAB, sigma, radius, agg)
        h, a, lab, flat, tl = pre[i]
        loo.append(LB.de00(kde_mode(lab, flat, *bpp)[0], tl))
    loo = np.array(loo)
    print(f'\nLOO（含选参）mean={loo.mean():.2f} med={np.median(loo):.2f} hit<5={int((loo<5).sum())}/19 max={loo.max():.2f}')

    print(f'\n最优参数 {bp} 逐项：')
    for i, (h, a, lab, flat, tl) in enumerate(pre):
        print(f'  {h:9s} ΔE={best[7][i]:6.2f}')


if __name__ == '__main__':
    main()
