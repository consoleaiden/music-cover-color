"""亮度补偿：明亮封面的 hue 均值系统性偏亮，按全图亮度做连续下压。

L_out = L_hue - alpha * max(0, meanL - pivot)

alpha=0 即基线。扫 alpha 与 pivot，并用留一法判断是否过拟合。
"""
import os, sys, itertools
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, prep, candidates

AREA, LBG, ML, CH = 0.30, 8.0, 18.0, 10.0


def build():
    out = []
    for h, a in load():
        cand, labs, flat = candidates(a)
        lab, L, C, sd = prep(a)
        meanL = float(L.mean())
        if cand.get('bg') is not None and cand.get('bg_frac', 0) >= AREA \
                and cand['bg'][0] <= LBG and meanL <= ML:
            pick, role = cand['bg'], 'bg'
        elif float(np.hypot(cand['hue'][1], cand['hue'][2])) >= CH:
            pick, role = cand['hue'], 'hue'
        else:
            pick, role = cand['dark'], 'dark'
        out.append(dict(h=h, role=role, pick=np.array(pick, float),
                        tl=LB.rgb2lab(LB.hex2rgb(h)), meanL=meanL))
    return out


def ev(data, alpha, pivot):
    ds = []
    for d in data:
        c = d['pick'].copy()
        if d['role'] == 'hue':
            c[0] = max(0.0, c[0] - alpha * max(0.0, d['meanL'] - pivot))
        ds.append(LB.de00(c, d['tl']))
    return np.array(ds)


def main():
    data = build()
    base = ev(data, 0.0, 0.0)
    print(f'基线 alpha=0        mean={base.mean():5.2f} med={np.median(base):5.2f} '
          f'hit<5={int((base<5).sum()):2d} hit<3={int((base<3).sum()):2d} max={base.max():5.2f}')

    print('\n--- 网格 ---')
    best = (base.mean(), 0.0, 0.0)
    rows = []
    for alpha, pivot in itertools.product((0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8),
                                          (40, 45, 50, 55, 60, 65)):
        v = ev(data, alpha, pivot)
        rows.append((v.mean(), alpha, pivot, int((v<5).sum()), int((v<3).sum()), v.max()))
        if v.mean() < best[0]:
            best = (v.mean(), alpha, pivot)
    rows.sort()
    for r in rows[:12]:
        print(f'  alpha={r[1]:.1f} pivot={r[2]:2d}  mean={r[0]:5.2f} '
              f'hit<5={r[3]:2d} hit<3={r[4]:2d} max={r[5]:5.2f}')
    print(f'最优: alpha={best[1]} pivot={best[2]} mean={best[0]:.2f}')

    a, p = best[1], best[2]
    print(f'\n--- 最优参数逐项（alpha={a}, pivot={p}）---')
    print(f"{'target':9s} {'base':>6s} {'tuned':>6s} {'meanL':>6s} {'role':>5s}")
    vb, vt = ev(data, 0, 0), ev(data, a, p)
    for i in np.argsort(-vb):
        d = data[i]
        print(f"{d['h']:9s} {vb[i]:6.2f} {vt[i]:6.2f} {d['meanL']:6.1f} {d['role']:>5s}")

    print('\n--- 留一验证（每折在 18 张上重选 alpha/pivot）---')
    n = len(data)
    loo = []
    picks = []
    grid = [(al, pv) for al, pv in itertools.product(
        (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8), (40, 45, 50, 55, 60, 65))]
    for i in range(n):
        tr = [d for j, d in enumerate(data) if j != i]
        bm, bp = 1e9, (0.0, 0.0)
        for al, pv in grid:
            m = ev(tr, al, pv).mean()
            if m < bm:
                bm, bp = m, (al, pv)
        picks.append(bp)
        loo.append(ev([data[i]], *bp)[0])
    loo = np.array(loo)
    print(f'  LOO mean={loo.mean():5.2f} med={np.median(loo):5.2f} '
          f'hit<5={int((loo<5).sum()):2d} hit<3={int((loo<3).sum()):2d} max={loo.max():5.2f}')
    from collections import Counter
    print('  各折选中的参数：', Counter(picks).most_common())


if __name__ == '__main__':
    main()
