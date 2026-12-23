# -*- coding: utf-8 -*-
"""定版规则 v4 的逐项明细 + 参数敏感性（固定参数，不选参）。"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, candidates, prep

P = (0.30, 8.0, 18.0, 10.0, 'dark')  # area, L_bg, meanL, C_hue, fallback


def pick(r, area=0.30, lbg=8.0, ml=18.0, ch=10.0, fb='dark'):
    c = r['c']
    if c.get('bg') is not None and c.get('bg_frac', 0) >= area and c['bg'][0] <= lbg and r['meanL'] <= ml:
        return c['bg'], 'bg'
    if float(np.hypot(c['hue'][1], c['hue'][2])) >= ch:
        return c['hue'], 'hue'
    return c[fb], fb


def build():
    rows = []
    for h, a in load():
        cand, labs, flat = candidates(a)
        lab, L, C, sd = prep(a)
        rows.append({'hex': h, 'c': cand, 'tl': LB.rgb2lab(LB.hex2rgb(h)),
                     'meanL': float(L.mean())})
    return rows


def main():
    rows = build()
    ds = np.array([LB.de00(pick(r)[0], r['tl']) for r in rows])
    print(f"{'target':9s} {'ΔE':>6s} role   {'meanL':>6s} {'L_bg':>5s} {'bgFrac':>6s} {'C_hue':>5s}")
    for i, r in enumerate(rows):
        v, role = pick(r)
        print(f"{r['hex']:9s} {ds[i]:6.2f} {role:6s} {r['meanL']:6.1f} {r['c']['bg'][0]:5.1f} "
              f"{r['c'].get('bg_frac',0):6.2f} {np.hypot(r['c']['hue'][1], r['c']['hue'][2]):5.1f}")
    print(f'\nmean={ds.mean():.2f} med={np.median(ds):.2f} hit<5={int((ds<5).sum())}/19 '
          f'hit<3={int((ds<3).sum())}/19 max={ds.max():.2f}')

    print('\n参数敏感性（单参数扰动，其余固定）:')
    for name, k, vals in [('area', 0, (0.2, 0.25, 0.3, 0.35, 0.4, 0.5)),
                          ('L_bg', 1, (5, 6, 8, 10, 12, 14)),
                          ('meanL', 2, (12, 15, 18, 21, 25, 30)),
                          ('C_hue', 3, (6, 8, 10, 12, 14))]:
        line = []
        for v in vals:
            pp = list(P); pp[k] = v
            d = np.array([LB.de00(pick(r, *pp)[0], r['tl']) for r in rows])
            line.append(f'{v}:{d.mean():5.2f}')
        print(f'  {name:6s} ' + '  '.join(line))


if __name__ == '__main__':
    main()
