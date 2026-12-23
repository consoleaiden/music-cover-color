# -*- coding: utf-8 -*-
"""门控规则搜索：候选已预计算，只搜"选择逻辑"的少量参数，全部带留一评估。"""
import os, sys, itertools
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, candidates


def build():
    data = load()
    rows = []
    for h, a in data:
        cand, labs, flat = candidates(a)
        tl = LB.rgb2lab(LB.hex2rgb(h))
        rows.append({'hex': h, 'c': cand, 'tl': tl})
    return rows


def LC(v):
    return v[0], float(np.hypot(v[1], v[2]))


def ruleA(r, t1, t2, t4, fb='dark'):
    c = r['c']
    Lb, Cb = LC(c['bg']) if c.get('bg') is not None else (99, 99)
    if c.get('bg') is not None and c.get('bg_frac', 0) >= t1 and Lb <= t2:
        return c['bg'], 'bg'
    Lh, Ch = LC(c['hue'])
    if Ch >= t4:
        return c['hue'], 'hue'
    return c[fb], fb


def ruleB(r, t1, t2, t3, t4, fb='dark'):
    c = r['c']
    Lb, Cb = LC(c['bg']) if c.get('bg') is not None else (99, 99)
    if c.get('bg') is not None and c.get('bg_frac', 0) >= t1 and (Lb <= t2 or Cb >= t3):
        return c['bg'], 'bg'
    Lh, Ch = LC(c['hue'])
    if Ch >= t4:
        return c['hue'], 'hue'
    return c[fb], fb


def ruleC(r, t4, t1, fb='dark'):
    """hue 优先，只有 hue 明显无色才用 bg"""
    c = r['c']
    Lh, Ch = LC(c['hue'])
    if Ch >= t4:
        return c['hue'], 'hue'
    if c.get('bg') is not None and c.get('bg_frac', 0) >= t1:
        return c['bg'], 'bg'
    return c[fb], fb


def evaluate(rows, fn, params, idx=None):
    idx = idx if idx is not None else range(len(rows))
    ds = []
    for i in idx:
        v, _ = fn(rows[i], *params)
        ds.append(float(LB.de00(v, rows[i]['tl'])))
    return np.array(ds)


def search(rows, fn, grid, name):
    best = None
    for p in grid:
        ds = evaluate(rows, fn, p)
        m = ds.mean()
        if best is None or m < best[0]:
            best = (m, p, ds)
    # 留一：在 18 张上选参
    loo = []
    for i in range(len(rows)):
        tr = [j for j in range(len(rows)) if j != i]
        bm, bp = 1e9, None
        for p in grid:
            m = evaluate(rows, fn, p, tr).mean()
            if m < bm:
                bm, bp = m, p
        loo.append(evaluate(rows, fn, bp, [i])[0])
    loo = np.array(loo)
    print(f'{name:34s} in-sample mean={best[0]:6.2f} hit<5={int((best[2]<5).sum()):2d}/19 max={best[2].max():6.1f} '
          f'| LOO mean={loo.mean():6.2f} hit<5={int((loo<5).sum()):2d}/19 max={loo.max():6.1f} | {best[1]}')
    return best, loo


def main():
    rows = build()
    T1 = (0.30, 0.40, 0.50, 0.60)
    T2 = (15, 20, 25, 30, 35)
    T3 = (8, 12, 16, 20)
    T4 = (6, 8, 10, 12, 16)

    for fb in ('dark', 'bottom', 'med', 'border'):
        search(rows, ruleA, list(itertools.product(T1, T2, T4)), f'A bg(dark gate)→hue→{fb}')

    for fb in ('dark', 'bottom'):
        search(rows, ruleB, list(itertools.product(T1, T2, T3, T4)), f'B bg(dark|chroma)→hue→{fb}')

    for fb in ('dark', 'bottom'):
        search(rows, ruleC, list(itertools.product(T4, T1)), f'C hue first→bg→{fb}')

    # 基线
    ds = []
    for r in rows:
        c = r['c']
        if c.get('bg') is not None and c.get('bg_frac', 0) >= 0.35:
            v = c['bg']
        elif np.hypot(c['hue'][1], c['hue'][2]) >= 10:
            v = c['hue']
        else:
            v = c['dark']
        ds.append(float(LB.de00(v, r['tl'])))
    ds = np.array(ds)
    print(f'{"v3 基线":34s} in-sample mean={ds.mean():6.2f} hit<5={int((ds<5).sum()):2d}/19 max={ds.max():6.1f}')


if __name__ == '__main__':
    main()
