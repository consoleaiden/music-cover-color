# -*- coding: utf-8 -*-
"""在 v4 上加"近灰度图 → 中性色"分支，看是否改善 #999999 这类。"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, candidates, prep


def build():
    rows = []
    for h, a in load():
        cand, labs, flat = candidates(a)
        lab, L, C, sd = prep(a)
        rows.append({'hex': h, 'c': cand, 'tl': LB.rgb2lab(LB.hex2rgb(h)),
                     'meanL': float(L.mean()), 'meanC': float(C.mean()),
                     'medL': float(np.median(L))})
    return rows


def pick(r, gray=0.0, grayL='med'):
    c = r['c']
    if c.get('bg') is not None and c.get('bg_frac', 0) >= 0.30 and c['bg'][0] <= 8 and r['meanL'] <= 18:
        return c['bg'], 'bg'
    if gray > 0 and r['meanC'] < gray:
        Lv = r['medL'] if grayL == 'med' else r['meanL']
        return np.array([Lv, 0.0, 0.0]), 'gray'
    if float(np.hypot(c['hue'][1], c['hue'][2])) >= 10:
        return c['hue'], 'hue'
    return c['dark'], 'dark'


def main():
    rows = build()
    print(f"{'target':9s} {'meanC':>6s} {'medL':>6s} {'ΔE(no gray)':>11s}")
    for r in rows:
        d = LB.de00(pick(r)[0], r['tl'])
        print(f"{r['hex']:9s} {r['meanC']:6.2f} {r['medL']:6.1f} {d:11.2f}")

    print()
    for gray in (0.0, 3.0, 4.0, 5.0, 6.0, 8.0):
        for gl in ('med', 'mean'):
            ds = np.array([LB.de00(pick(r, gray, gl)[0], r['tl']) for r in rows])
            roles = [pick(r, gray, gl)[1] for r in rows]
            print(f'gray<{gray} L={gl:4s}: mean={ds.mean():5.2f} med={np.median(ds):5.2f} '
                  f'hit<5={int((ds<5).sum())}/19 max={ds.max():5.1f}  gray数={roles.count("gray")}')


if __name__ == '__main__':
    main()
