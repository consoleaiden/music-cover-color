# -*- coding: utf-8 -*-
"""细化门控：更细阈值 + 逐项输出 + 中性色兜底选择。"""
import os, sys, itertools
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, candidates


def build():
    rows = []
    for h, a in load():
        cand, labs, flat = candidates(a)
        rows.append({'hex': h, 'c': cand, 'tl': LB.rgb2lab(LB.hex2rgb(h))})
    return rows


def pick(r, t1, t2, t4, fb):
    c = r['c']
    if c.get('bg') is not None:
        Lb, Cb = c['bg'][0], float(np.hypot(c['bg'][1], c['bg'][2]))
        if c.get('bg_frac', 0) >= t1 and Lb <= t2:
            return c['bg'], 'bg'
    Lh, Ch = c['hue'][0], float(np.hypot(c['hue'][1], c['hue'][2]))
    if Ch >= t4:
        return c['hue'], 'hue'
    v = c.get(fb)
    return (v, fb) if v is not None else (c['med'], 'med')


def ev(rows, p, idx):
    return np.array([LB.de00(pick(rows[i], *p)[0], rows[i]['tl']) for i in idx])


def main():
    rows = build()
    T1 = (0.35, 0.40, 0.45, 0.50, 0.55, 0.60)
    T2 = (10, 12, 14, 16, 18, 20)
    T4 = (4, 6, 8, 10, 12)
    FBS = ('dark', 'border', 'bottom', 'med')
    grid = [(a, b, c, f) for a in T1 for b in T2 for c in T4 for f in FBS]
    best = None
    for p in grid:
        m = ev(rows, p, range(len(rows))).mean()
        if best is None or m < best[0]:
            best = (m, p)
    print(f'样本内最优 mean={best[0]:.2f} 参数={best[1]}')

    # 留一
    loo, chosen = [], []
    for i in range(len(rows)):
        tr = [j for j in range(len(rows)) if j != i]
        bm, bp = 1e9, None
        for p in grid:
            m = ev(rows, p, tr).mean()
            if m < bm:
                bm, bp = m, p
        loo.append(ev(rows, bp, [i])[0]); chosen.append(bp)
    loo = np.array(loo)
    print(f'LOO mean={loo.mean():.2f} med={np.median(loo):.2f} hit<5={int((loo<5).sum())}/19 max={loo.max():.2f}')

    p = best[1]
    ds = ev(rows, p, range(len(rows)))
    print(f'\n参数 {p} 逐项：')
    for i, r in enumerate(rows):
        v, role = pick(r, *p)
        print(f"  {r['hex']:9s} ΔE={ds[i]:6.2f} role={role:6s} "
              f"bgFrac={r['c'].get('bg_frac',0):.2f} L_bg={r['c']['bg'][0]:5.1f} "
              f"C_hue={np.hypot(r['c']['hue'][1], r['c']['hue'][2]):5.1f}")

    # 固定一组"看起来合理"的参数，检查鲁棒性
    for p2 in [(0.45, 14, 8, 'border'), (0.45, 16, 8, 'border'), (0.50, 15, 10, 'border'),
               (0.45, 14, 8, 'dark'), (0.45, 16, 10, 'med')]:
        d = ev(rows, p2, range(len(rows)))
        print(f'固定 {p2}: mean={d.mean():.2f} hit<5={int((d<5).sum())}/19 max={d.max():.2f}')


if __name__ == '__main__':
    main()
