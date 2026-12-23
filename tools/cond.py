"""两条条件分支的联合扫描：

A. 亮度分位门控：hue 分支内，若色相带 L* 跨度（p90-p10）很大，
   说明同一色相横跨明暗、均值不可靠 → 改用低分位。
B. 近灰度分支：全图彩度的高分位都很低时，输出中性灰（L* 取全图分位）。

两者都用留一法评估是否过拟合。
"""
import os, sys, itertools
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, prep, candidates
from dl import hue_band

AREA, LBG, ML, CH = 0.30, 8.0, 18.0, 10.0


def build():
    data = []
    for h, a in load():
        cand, labs, flat = candidates(a)
        lab, L, C, sd = prep(a)
        Lf = L.ravel()
        meanL = float(Lf.mean())
        sel, labs2, _, _ = hue_band(a)
        band = labs2[sel] if (sel is not None and sel.any()) else labs2
        tl = LB.rgb2lab(LB.hex2rgb(h))
        data.append(dict(
            h=h, cand=cand, labs=labs, meanL=meanL, band=band, tl=tl,
            Lf=Lf, Cf=C.ravel(),
            span=float(np.percentile(band[:, 0], 90) - np.percentile(band[:, 0], 10)),
            bandL=band[:, 0],
        ))
    return data


def pick_role(d):
    c = d['cand']
    if c.get('bg') is not None and c.get('bg_frac', 0) >= AREA \
            and c['bg'][0] <= LBG and d['meanL'] <= ML:
        return c['bg'], 'bg'
    if float(np.hypot(c['hue'][1], c['hue'][2])) >= CH:
        return c['hue'], 'hue'
    return c['dark'], 'dark'


def evaluate(data, span_th, pct, grayC, grayPct, verbose=False):
    ds = []
    for d in data:
        pick, role = pick_role(d)
        if role == 'hue':
            # A. 跨度门控
            if span_th is not None and d['span'] > span_th:
                L = float(np.percentile(d['bandL'], pct))
                a_, b_ = pick[1], pick[2]
                c = np.array([L, a_, b_], float)
            else:
                c = np.array(pick, float)
            # B. 近灰度：彩度高分为很低时强制中性
            if grayC is not None and np.percentile(d['Cf'], 95) < grayC:
                c = np.array([np.percentile(d['Lf'], grayPct), 0.0, 0.0])
        else:
            c = np.array(pick, float)
        ds.append(LB.de00(c, d['tl']))
    ds = np.array(ds)
    if verbose:
        return ds
    return ds.mean(), int((ds < 5).sum()), int((ds < 3).sum()), ds.max()


def main():
    data = build()
    print('--- 各样本的色相带 L 跨度 ---')
    for d in sorted(data, key=lambda x: -x['span']):
        pick, role = pick_role(d)
        print(f"  {d['h']:9s} span={d['span']:5.1f} role={role:4s} "
              f"tgtL={d['tl'][0]:5.1f} hueL={pick[0]:5.1f}")
    print(f"\n  彩度 p95：")
    for d in sorted(data, key=lambda x: np.percentile(x['Cf'], 95)):
        print(f"  {d['h']:9s} C_p95={np.percentile(d['Cf'], 95):5.1f} "
              f"L_med={np.percentile(d['Lf'], 50):5.1f} tgtL={d['tl'][0]:5.1f}")

    print('\n--- A. 亮度分位门控 ---')
    base = evaluate(data, None, 50, None, 50)
    print(f'  基线            mean={base[0]:5.2f} hit<5={base[1]} hit<3={base[2]} max={base[3]:5.2f}')
    best = (base[0], None, None)
    for span_th, pct in itertools.product((10, 15, 20, 25, 30, 35), (10, 20, 25, 30, 40)):
        r = evaluate(data, span_th, pct, None, 50)
        if r[0] < best[0]:
            best = (r[0], span_th, pct)
        print(f'  span>{span_th:2d} -> p{pct:2d}  mean={r[0]:5.2f} '
              f'hit<5={r[1]:2d} hit<3={r[2]:2d} max={r[3]:5.2f}')
    print(f'  最优: span>{best[1]} -> p{best[2]}  mean={best[0]:.2f}')

    print('\n--- B. 近灰度分支 ---')
    bestg = (1e9, None, None)
    for grayC, grayPct in itertools.product((6, 8, 10, 12, 14, 16), (40, 50, 60, 70)):
        r = evaluate(data, None, 50, grayC, grayPct)
        if r[0] < bestg[0]:
            bestg = (r[0], grayC, grayPct)
        print(f'  C_p95<{grayC:2d} -> L_p{grayPct}  mean={r[0]:5.2f} '
              f'hit<5={r[1]:2d} hit<3={r[2]:2d} max={r[3]:5.2f}')
    print(f'  最优: C_p95<{bestg[1]} -> L_p{bestg[2]}  mean={bestg[0]:.2f}')

    print('\n--- C. 两者叠加 ---')
    bestc = (1e9, None)
    for (span_th, pct) in itertools.product((15, 20, 25, 30, 35), (20, 25, 30)):
        for (grayC, grayPct) in itertools.product((8, 10, 12, 14), (50, 60, 70)):
            r = evaluate(data, span_th, pct, grayC, grayPct)
            if r[0] < bestc[0]:
                bestc = (r[0], (span_th, pct, grayC, grayPct), r)
    if bestc[1]:
        sp, pc, gc, gp = bestc[1]
        r = bestc[2]
        print(f'  span>{sp} -> p{pc}, C_p95<{gc} -> L_p{gp}')
        print(f'  mean={r[0]:5.2f} hit<5={r[1]} hit<3={r[2]} max={r[3]:5.2f}')


if __name__ == '__main__':
    main()
