"""比较几组亮度补偿参数的逐项影响，并单独诊断真灰度图。

要求：选一组"改善明显 + 不伤害任何样本 + 覆盖多个样本"的参数。
"""
import os, sys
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
        Lf, Cf = L.ravel(), C.ravel()
        meanL = float(Lf.mean())
        if cand.get('bg') is not None and cand.get('bg_frac', 0) >= AREA \
                and cand['bg'][0] <= LBG and meanL <= ML:
            pick, role = cand['bg'], 'bg'
        elif float(np.hypot(cand['hue'][1], cand['hue'][2])) >= CH:
            pick, role = cand['hue'], 'hue'
        else:
            pick, role = cand['dark'], 'dark'
        out.append(dict(h=h, role=role, pick=np.array(pick, float),
                        tl=LB.rgb2lab(LB.hex2rgb(h)), meanL=meanL,
                        Lf=Lf, Cf=Cf, p95C=float(np.percentile(Cf, 95))))
    return out


def ev(data, alpha, pivot, grayC=None, grayPct=50):
    ds = []
    for d in data:
        c = d['pick'].copy()
        if d['role'] == 'hue':
            c[0] = max(0.0, c[0] - alpha * max(0.0, d['meanL'] - pivot))
            if grayC is not None and d['p95C'] < grayC:
                c = np.array([np.percentile(d['Lf'], grayPct), 0.0, 0.0])
        ds.append(LB.de00(c, d['tl']))
    return np.array(ds)


def main():
    data = build()

    print('=== 999999 的灰度诊断 ===')
    d = [x for x in data if x['h'] == '999999'][0]
    print(f"  p95C={d['p95C']:.2f} 目标L={d['tl'][0]:.1f} hueL={d['pick'][0]:.1f}")
    for p in (30, 40, 50, 60, 70):
        L = np.percentile(d['Lf'], p)
        print(f"  全图L_p{p}={L:5.1f}  ΔE(纯灰)={LB.de00(np.array([L,0,0]), d['tl']):5.2f}")

    print('\n=== 参数组合逐项对比 ===')
    combos = [(0.0, 0.0, None), (0.8, 65, None), (0.5, 60, None),
              (0.4, 55, None), (0.8, 65, 3.0), (0.5, 60, 3.0)]
    hdr = f"{'target':9s} {'meanL':>6s} {'p95C':>6s}"
    for a, p, g in combos:
        hdr += f" {('a%.1f/p%d' % (a, p)) + ('+g' if g else ''):>10s}"
    print(hdr)
    res = {}
    for a, p, g in combos:
        res[(a, p, g)] = ev(data, a, p, g)
    for i in np.argsort([-d['meanL'] for d in data]):
        d = data[i]
        line = f"{d['h']:9s} {d['meanL']:6.1f} {d['p95C']:6.1f}"
        for c in combos:
            line += f" {res[c][i]:10.2f}"
        print(line)

    print()
    for c in combos:
        v = res[c]
        a, p, g = c
        tag = f"alpha={a} pivot={p}" + (f" grayC={g}" if g else "")
        # 是否伤害任何样本
        base = res[(0.0, 0.0, None)]
        harm = int(((v - base) > 0.05).sum())
        gain = int(((base - v) > 0.05).sum())
        print(f"{tag:28s} mean={v.mean():5.2f} med={np.median(v):5.2f} "
              f"hit<5={int((v<5).sum()):2d} hit<3={int((v<3).sum()):2d} "
              f"max={v.max():5.2f} 改善{gain}张/伤害{harm}张")


if __name__ == '__main__':
    main()
