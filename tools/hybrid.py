# -*- coding: utf-8 -*-
"""混合策略扫描：大平整色块优先 + 多种兜底，参数网格搜索（不 snap，加速）。"""
import itertools
import numpy as np
from scipy import ndimage as ndi
import lab as LB
from lab import de00, rgb2lab, lab2rgb, rgb2hex

S = LB.load_all()
N = len(S)
FLAT = [s['lab'].reshape(-1, 3) for s in S]


def regions(s, std_th):
    lab = s['lab']
    L = lab[..., 0]
    k = np.ones((5, 5)) / 25.0
    mu = ndi.convolve(L, k, mode='nearest')
    sd = np.sqrt(np.maximum(ndi.convolve(L * L, k, mode='nearest') - mu * mu, 0))
    mask = ndi.binary_opening(sd < std_th, np.ones((3, 3)))
    lb, n = ndi.label(mask)
    H, W = L.shape
    out = []
    for i in range(1, n + 1):
        sel = lb == i
        a = int(sel.sum()) / (H * W)
        if a < 0.01:
            continue
        out.append((a, lab[sel].mean(0)))
    out.sort(key=lambda t: -t[0])
    return out


CACHE = {}
for std_th in (1.6, 2.2, 3.0, 4.0, 5.0):
    CACHE[std_th] = [regions(s, std_th) for s in S]
print('regions cached', flush=True)


def f_mean_rgb(s): return rgb2lab(s['rgb'].reshape(-1, 3).mean(0))
def f_med_rgb(s): return rgb2lab(np.median(s['rgb'].reshape(-1, 3), 0))
def f_mean_lab(s): return s['lab'].reshape(-1, 3).mean(0)
def f_med_lab(s): return np.median(s['lab'].reshape(-1, 3), 0)


def f_hue_peak(s):
    lab = s['lab'].reshape(-1, 3)
    C = np.hypot(lab[:, 1], lab[:, 2])
    ok = (lab[:, 0] > 8) & (C > 6)
    if ok.sum() < 50:
        return lab.mean(0)
    l2 = lab[ok]
    h = np.degrees(np.arctan2(l2[:, 2], l2[:, 1])) % 360
    hist, edges = np.histogram(h, bins=72, range=(0, 360), weights=C[ok] ** 0.5)
    ker = np.exp(-0.5 * (np.arange(-14, 15) / 5.0) ** 2)
    sm = np.convolve(np.concatenate([hist[-14:], hist, hist[:14]]), ker, 'same')[14:-14]
    peak = (edges[int(sm.argmax())] + 2.5) % 360
    d = np.abs((h - peak + 180) % 360 - 180)
    return l2[d < 22].mean(0)


FALLBACK = {'mean_rgb': f_mean_rgb, 'med_rgb': f_med_rgb,
            'mean_lab': f_mean_lab, 'med_lab': f_med_lab, 'hue_peak': f_hue_peak}
FB = {k: [f(S[i]) for i in range(N)] for k, f in FALLBACK.items()}
print('fallback cached', flush=True)

rows = []
for std_th, th, fname, mode in itertools.product(
        (1.6, 2.2, 3.0, 4.0, 5.0), (0.0, 0.12, 0.18, 0.25, 0.35, 0.45, 0.6, 0.75),
        FALLBACK, ('r1', 'r2', 'r12')):
    ds = np.empty(N)
    for i, s in enumerate(S):
        regs = CACHE[std_th][i]
        if regs and regs[0][0] >= th:
            if mode == 'r1' or len(regs) == 1:
                c = regs[0][1]
            elif mode == 'r2':
                c = regs[1][1]
            else:
                w0, w1 = regs[0][0], regs[1][0]
                c = (regs[0][1] * w0 + regs[1][1] * w1) / (w0 + w1)
        else:
            c = FB[fname][i]
        ds[i] = float(de00(c, s['tl']))
    rows.append((ds.mean(), int((ds < 5).sum()), std_th, th, fname, mode, ds))

rows.sort(key=lambda r: r[0])
print(f"{'mean':>6s} {'hit<5':>5s} {'std':>4s} {'th':>5s} {'fallback':>9s} mode")
for b in rows[:18]:
    print(f'{b[0]:6.2f} {b[1]:5d} {b[2]:4.1f} {b[3]:5.2f} {b[4]:>9s} {b[5]}')

m, h, std_th, th, fname, mode, ds = rows[0]
print('\n最优逐项 (std=%.1f th=%.2f fb=%s mode=%s):' % (std_th, th, fname, mode))
for i, s in enumerate(S):
    print(f'  {s["hex"]:9s} ΔE={ds[i]:6.2f}')
print('mean %.2f median %.2f max %.2f hit<5 %d' % (ds.mean(), np.median(ds), ds.max(), (ds < 5).sum()))

# 基线对照
for k in ('mean_rgb', 'med_rgb', 'mean_lab', 'med_lab', 'hue_peak'):
    d = np.array([float(de00(FB[k][i], S[i]['tl'])) for i in range(N)])
    print(f'baseline {k:9s} mean={d.mean():6.2f} hit<5={int((d<5).sum())}')
