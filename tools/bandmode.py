"""在色相带内处理亮度多峰的两种方法：

M1 一维密度峰：色相带内对 L* 做核密度估计，取密度最大的 L。
   能避开"亮部+暗部均值落在空档"的问题。
M2 带内 K-means：色相带内 Lab 聚 k 类，取最大簇均值。

对照：raw（带内均值）、以及带内按彩度加权的均值。
"""
import os, sys, itertools
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, prep, candidates
from dl import hue_band

AREA, LBG, ML, CH = 0.30, 8.0, 18.0, 10.0


def build():
    out = []
    for h, a in load():
        cand, labs, flat = candidates(a)
        lab, L, C, sd = prep(a)
        meanL = float(L.mean())
        sel, labs2, _, _ = hue_band(a)
        band = labs2[sel] if (sel is not None and sel.any()) else labs2
        out.append(dict(h=h, cand=cand, band=band, tl=LB.rgb2lab(LB.hex2rgb(h)),
                        meanL=meanL, Cf=C.ravel()))
    return out


def pick_role(d):
    c = d['cand']
    if c.get('bg') is not None and c.get('bg_frac', 0) >= AREA \
            and c['bg'][0] <= LBG and d['meanL'] <= ML:
        return c['bg'], 'bg'
    if float(np.hypot(c['hue'][1], c['hue'][2])) >= CH:
        return c['hue'], 'hue'
    return c['dark'], 'dark'


def kde_peak_L(band, bw, grid=181):
    """带内 L* 的一维核密度峰（高斯核，bw 为带宽）"""
    Ls = band[:, 0]
    xs = np.linspace(0, 100, grid)
    # 直方图加速
    hist, edges = np.histogram(Ls, bins=grid, range=(0, 100))
    centers = (edges[:-1] + edges[1:]) / 2
    t = np.arange(-3 * bw, 3 * bw + 1e-9, (edges[1] - edges[0]))
    ker = np.exp(-0.5 * (t / bw) ** 2)
    dens = np.convolve(hist, ker, mode='same')
    return float(centers[int(np.argmax(dens))])


def band_kmeans(band, k, iters=12):
    """带内 Lab 聚 k 类，返回最大簇均值"""
    X = band
    if len(X) < k * 3:
        return X.mean(0)
    # 用 L 分位初始化，保证覆盖明暗
    qs = np.linspace(0, 100, k + 2)[1:-1]
    C = np.array([X[np.argmin(np.abs(X[:, 0] - np.percentile(X[:, 0], q)))
                   ] for q in qs])
    for _ in range(iters):
        d = ((X[:, None, :] - C[None, :, :]) ** 2).sum(2)
        a = d.argmin(1)
        for j in range(k):
            m = a == j
            if m.any():
                C[j] = X[m].mean(0)
    cnt = np.bincount(a, minlength=k)
    return C[int(np.argmax(cnt))]


def main():
    data = build()

    def ev(fn, tag):
        ds = []
        for d in data:
            pick, role = pick_role(d)
            c = np.array(pick, float)
            if role == 'hue':
                c2 = fn(d, pick)
                if c2 is not None:
                    c = c2
            ds.append(LB.de00(c, d['tl']))
        ds = np.array(ds)
        print(f"{tag:26s} mean={ds.mean():5.2f} med={np.median(ds):5.2f} "
              f"hit<5={int((ds<5).sum()):2d}/19 hit<3={int((ds<3).sum()):2d}/19 "
              f"max={ds.max():5.2f}")
        return ds

    ev(lambda d, p: None, 'raw 基线')

    # M1：只换 L，保留 a/b
    for bw in (2, 3, 4, 5, 6, 8, 10):
        def f(d, p, bw=bw):
            L = kde_peak_L(d['band'], bw)
            return np.array([L, p[1], p[2]])
        ev(f, f'M1 KDE峰 bw={bw}')

    # M2：带内 kmeans
    for k in (2, 3, 4):
        def f(d, p, k=k):
            return band_kmeans(d['band'], k)
        ev(f, f'M2 带内kmeans k={k}')

    # 加权均值（按彩度加权）
    def fw(d, p):
        w = np.hypot(d['band'][:, 1], d['band'][:, 2])
        w = w / w.sum() if w.sum() > 0 else np.ones(len(w)) / len(w)
        return (d['band'] * w[:, None]).sum(0)
    ev(fw, '带内彩度加权均值')

    # 逐项：raw vs 最优
    print('\n--- 逐项（hue 分支）---')
    print(f"{'target':9s} {'raw':>6s} {'kde4':>6s} {'km3':>6s} {'tgtL':>5s} {'rawL':>5s} {'kdeL':>5s}")
    for d in data:
        pick, role = pick_role(d)
        if role != 'hue':
            continue
        d0 = LB.de00(np.array(pick, float), d['tl'])
        L4 = kde_peak_L(d['band'], 4)
        d1 = LB.de00(np.array([L4, pick[1], pick[2]]), d['tl'])
        c3 = band_kmeans(d['band'], 3)
        d2 = LB.de00(np.array(c3, float), d['tl'])
        print(f"{d['h']:9s} {d0:6.2f} {d1:6.2f} {d2:6.2f} "
              f"{d['tl'][0]:5.1f} {pick[0]:5.1f} {L4:5.1f}")


if __name__ == '__main__':
    main()
