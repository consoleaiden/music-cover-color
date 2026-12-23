# -*- coding: utf-8 -*-
"""规则×样本 ΔE 矩阵 + 内在特征，看是否存在可解释的路由信号。"""
import numpy as np
from scipy import ndimage as ndi
import lab as LB
from lab import de00, rgb2lab, lab2rgb, rgb2hex

S = LB.load_all()
N = len(S)


def rules(s):
    lab = s['lab']; H, W, _ = lab.shape
    L = lab[..., 0]; C = np.hypot(lab[..., 1], lab[..., 2])
    fl = lab.reshape(-1, 3)
    k = np.ones((5, 5)) / 25.0
    mu = ndi.convolve(L, k, mode='nearest')
    sd = np.sqrt(np.maximum(ndi.convolve(L * L, k, mode='nearest') - mu * mu, 0))
    mask = ndi.binary_opening(sd < 4.0, np.ones((3, 3)))
    lb, n = ndi.label(mask)
    flatfrac, flatcol = 0.0, None
    for i in range(1, n + 1):
        sel = lb == i
        f = sel.sum() / (H * W)
        if f > flatfrac:
            flatfrac, flatcol = f, lab[sel].mean(0)
    out = {'flat': flatcol, 'med': np.median(fl, 0), 'mean': fl.mean(0)}
    ok = (L.ravel() > 8) & (C.ravel() > 6)
    if ok.sum() > 50:
        l2 = fl[ok]
        h = np.degrees(np.arctan2(l2[:, 2], l2[:, 1])) % 360
        hist, edges = np.histogram(h, bins=72, range=(0, 360), weights=C.ravel()[ok] ** 0.5)
        ker = np.exp(-0.5 * (np.arange(-14, 15) / 5.0) ** 2)
        sm = np.convolve(np.concatenate([hist[-14:], hist, hist[:14]]), ker, 'same')[14:-14]
        peak = (edges[int(sm.argmax())] + 2.5) % 360
        d = np.abs((h - peak + 180) % 360 - 180)
        out['hue'] = l2[d < 22].mean(0)
    o = np.argsort(L.ravel()); q = int(len(o) * .2)
    out['dark'] = fl[o[:q]].mean(0)
    oc = np.argsort(C.ravel()); qc = int(len(oc) * .15)
    out['chroma'] = fl[oc[-qc:]].mean(0)
    intr = dict(meanL=float(L.mean()), stdL=float(L.std()),
                flatfrac=float(flatfrac), meanC=float(C.mean()),
                maxC=float(C.max()), flatL=float(flatcol[0]) if flatcol is not None else -1,
                p50L=float(np.median(L)))
    return out, intr


R = [rules(s) for s in S]
NAMES = list(R[0][0].keys())
print('rules', NAMES)
print(f"{'hex':9s} {'meanL':>5s} {'stdL':>5s} {'flat%':>6s} {'meanC':>5s} | " +
      ' '.join(f'{n:>6s}' for n in NAMES) + '   best')
rowmin = []
for i, s in enumerate(S):
    out, intr = R[i]
    ds = {n: float(de00(out[n], s['tl'])) for n in NAMES}
    b = min(ds, key=ds.get)
    rowmin.append(b)
    print(f"{s['hex']:9s} {intr['meanL']:5.1f} {intr['stdL']:5.1f} {intr['flatfrac']*100:6.1f} "
          f"{intr['meanC']:5.1f} | " + ' '.join(f'{ds[n]:6.1f}' for n in NAMES) + f'   {b}')

from collections import Counter
print('\n各规则夺冠次数', Counter(rowmin))
for n in NAMES:
    v = np.array([float(de00(R[i][0][n], S[i]['tl'])) for i in range(N)])
    print(f'  {n:7s} mean={v.mean():6.2f} hit<5={int((v<5).sum()):2d}')
