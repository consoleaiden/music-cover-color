"""扫描：hue 候选的彩度重赋值方案。

保持 hue 候选的 L* 与色相不变，只替换 C*，比较 ΔE00。
候选方案：
  band_p50/p70/p80/p90  色相带内彩度的分位
  band_max              色相带内最大彩度
  gamut_0.6/0.7/0.8/0.9 同 (L,h) 色域上限 × 系数
  raw                   原样（基线）
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, prep, candidates
from dl import hue_band

AREA, LBG, ML, CH = 0.30, 8.0, 18.0, 10.0


def max_chroma(L, h_deg, lo=0.0, hi=160.0):
    """同 (L,h) 下 sRGB 色域内的最大彩度（二分）"""
    hr = np.radians(h_deg)
    for _ in range(24):
        mid = (lo + hi) / 2
        lab = np.array([L, mid * np.cos(hr), mid * np.sin(hr)])
        r, g, b = LB.lab2rgb(lab)
        if 0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255:
            lo = mid
        else:
            hi = mid
    return lo


def main():
    data = load()
    rows = []
    for h, a in data:
        cand, labs, flat = candidates(a)
        lab, L, C, sd = prep(a)
        meanL = float(L.mean())
        # 门控（与 v4 一致）
        if cand.get('bg') is not None and cand.get('bg_frac', 0) >= AREA \
                and cand['bg'][0] <= LBG and meanL <= ML:
            pick, role = cand['bg'], 'bg'
        elif float(np.hypot(cand['hue'][1], cand['hue'][2])) >= CH:
            pick, role = cand['hue'], 'hue'
        else:
            pick, role = cand['dark'], 'dark'

        sel, labs2, flat2, ok = hue_band(a)
        band = labs2[sel] if (sel is not None and sel.any()) else labs2
        Cs = np.hypot(band[:, 1], band[:, 2])
        tl = LB.rgb2lab(LB.hex2rgb(h))
        rows.append((h, role, pick, band, Cs, tl))

    def ev(fn, tag):
        ds, hits = [], 0
        for h, role, pick, band, Cs, tl in rows:
            if role == 'hue':
                c = fn(pick, band, Cs)
            else:
                c = pick
            d = LB.de00(np.array(c, float), tl)
            ds.append(d)
        ds = np.array(ds)
        print(f"{tag:22s} mean={ds.mean():5.2f} med={np.median(ds):5.2f} "
              f"hit<5={int((ds < 5).sum())}/19 hit<3={int((ds < 3).sum())}/19 "
              f"max={ds.max():5.2f}")
        return ds

    def with_C(pick, newC):
        L, a_, b_ = pick
        C0 = np.hypot(a_, b_)
        if C0 < 1e-6:
            return [L, 0.0, 0.0]
        return [L, a_ / C0 * newC, b_ / C0 * newC]

    base = ev(lambda p, b, C: p, 'raw (基线)')
    for p in (50, 70, 80, 90):
        ev(lambda pk, b, C, p=p: with_C(pk, np.percentile(C, p)), f'band p{p}')
    ev(lambda pk, b, C: with_C(pk, C.max()), 'band max')
    for k in (0.6, 0.7, 0.8, 0.9):
        def f(pk, b, C, k=k):
            hh = np.degrees(np.arctan2(pk[2], pk[1])) % 360
            return with_C(pk, k * max_chroma(pk[0], hh))
        ev(f, f'gamut x{k}')

    # 只看 hue 分支的 5 张，逐项对比
    print("\n--- hue 分支逐项（基线 vs 最优候选）---")
    print(f"{'target':9s} {'raw':>6s} {'p80':>6s} {'p90':>6s} {'g0.8':>6s} {'g0.9':>6s}")
    for h, role, pick, band, Cs, tl in rows:
        if role != 'hue':
            continue
        d0 = LB.de00(np.array(pick, float), tl)
        d1 = LB.de00(np.array(with_C(pick, np.percentile(Cs, 80)), float), tl)
        d2 = LB.de00(np.array(with_C(pick, np.percentile(Cs, 90)), float), tl)
        hh = np.degrees(np.arctan2(pick[2], pick[1])) % 360
        mc = max_chroma(pick[0], hh)
        d3 = LB.de00(np.array(with_C(pick, 0.8 * mc), float), tl)
        d4 = LB.de00(np.array(with_C(pick, 0.9 * mc), float), tl)
        print(f"{h:9s} {d0:6.2f} {d1:6.2f} {d2:6.2f} {d3:6.2f} {d4:6.2f}")


if __name__ == '__main__':
    main()
