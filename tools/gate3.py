# -*- coding: utf-8 -*-
"""门控 v3：比较"bg 自身暗" vs "整图暗" vs "两者都要"，并统一带留一。"""
import os, sys, itertools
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


def make(kind):
    def pick(r, t1, t2, t3, t4, fb):
        c = r['c']
        if c.get('bg') is not None:
            Lb = c['bg'][0]
            ok_area = c.get('bg_frac', 0) >= t1
            if kind == 'Lbg':
                ok = ok_area and Lb <= t2
            elif kind == 'meanL':
                ok = ok_area and r['meanL'] <= t2
            elif kind == 'both':
                ok = ok_area and Lb <= t2 and r['meanL'] <= t3
            elif kind == 'medL':
                ok = ok_area and r['medL'] <= t2
            if ok:
                return c['bg'], 'bg'
        Ch = float(np.hypot(c['hue'][1], c['hue'][2]))
        if Ch >= t4:
            return c['hue'], 'hue'
        v = c.get(fb)
        return (v, fb) if v is not None else (c['med'], 'med')
    return pick


def ev(rows, fn, p, idx):
    return np.array([LB.de00(fn(rows[i], *p)[0], rows[i]['tl']) for i in idx])


def run(rows, kind, grid, fbs):
    fn = make(kind)
    best = None
    for p in grid:
        m = ev(rows, fn, p, range(len(rows))).mean()
        if best is None or m < best[0]:
            best = (m, p)
    loo = []
    for i in range(len(rows)):
        tr = [j for j in range(len(rows)) if j != i]
        bm, bp = 1e9, None
        for p in grid:
            m = ev(rows, fn, p, tr).mean()
            if m < bm:
                bm, bp = m, p
        loo.append(ev(rows, fn, bp, [i])[0])
    loo = np.array(loo)
    print(f'{kind:6s} in={best[0]:6.2f} | LOO mean={loo.mean():6.2f} hit<5={int((loo<5).sum()):2d}/19 max={loo.max():6.1f} | {best[1]}')
    return loo, best


def main():
    rows = build()
    T1 = (0.30, 0.35, 0.40, 0.45, 0.50)
    T2 = (8, 10, 12, 14, 16, 18, 20)
    T3 = (10, 14, 18, 22, 26)
    T4 = (6, 8, 10, 12)
    FBS = ('bottom', 'dark', 'border', 'med')

    for kind in ('Lbg', 'meanL', 'medL', 'both'):
        for fb in FBS:
            if kind == 'both':
                grid = [(a, b, c, d, fb) for a in T1 for b in T2 for c in T3 for d in T4]
            else:
                grid = [(a, b, b, d, fb) for a in T1 for b in T2 for d in T4]
            run(rows, kind, grid, fb)


if __name__ == '__main__':
    main()
