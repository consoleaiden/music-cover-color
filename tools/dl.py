"""诊断：hue 候选的亮度偏差结构。

对每张样本算：
  - 目标色的 L*、C*、h
  - hue 候选（色相带均值）的 L*、C*、h
  - 色相带内 L 的 p10/p20/p30/p40/p50 分位
看 ΔL = 候选L - 目标L 是否系统性正偏，以及哪个分位最接近目标。
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, prep, SIZE

AREA, LBG, ML, CH = 0.30, 8.0, 18.0, 10.0


def hue_band(a):
    """复现 cand4 的色相带选择，返回 sel 掩码与 labs"""
    lab, L, C, sd = prep(a)
    flat = a.reshape(-1, 3)
    labs = lab.reshape(-1, 3)
    Lf, Cf = L.ravel(), C.ravel()
    deg = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    df = deg.ravel()
    ok = (Lf > 8) & (Cf > 6)
    hist = np.zeros(72)
    for i in np.nonzero(ok)[0]:
        hist[min(71, int(df[i] // 5))] += np.sqrt(Cf[i])
    if ok.sum() <= 20:
        return None, labs, flat, ok
    t = np.arange(-14, 15)
    ker = np.exp(-0.5 * (t / 5.0) ** 2)
    sm = np.array([sum(hist[(b + t2) % 72] * ker[t2 + 14] for t2 in range(-14, 15))
                   for b in range(72)])
    peak = int(np.argmax(sm)) * 5 + 2.5
    d = np.abs(((df - peak + 540) % 360) - 180)
    sel = ok & (d < 22)
    return sel, labs, flat, ok


def main():
    print(f"{'target':9s} {'tgtL':>5s} {'hueL':>5s} {'dL':>6s} | "
          f"{'p10':>5s} {'p20':>5s} {'p30':>5s} {'p40':>5s} {'p50':>5s} | "
          f"{'tgtC':>5s} {'hueC':>5s} {'dC':>6s} {'dH':>5s}")
    rows = []
    for h, a in load():
        sel, labs, flat, ok = hue_band(a)
        tl = LB.rgb2lab(LB.hex2rgb(h))
        if sel is None or not sel.any():
            continue
        band = labs[sel]
        hl = band.mean(0)
        Ls = np.sort(band[:, 0])
        qs = [float(np.percentile(Ls, p)) for p in (10, 20, 30, 40, 50)]
        tgtL, tgtC = tl[0], float(np.hypot(tl[1], tl[2]))
        tgtH = float(np.degrees(np.arctan2(tl[2], tl[1])) % 360)
        hueC = float(np.hypot(hl[1], hl[2]))
        hueH = float(np.degrees(np.arctan2(hl[2], hl[1])) % 360)
        dH = abs((tgtH - hueH + 540) % 360 - 180)
        rows.append((h, tgtL, hl[0], tgtC, hueC, qs, dH))
        print(f"{h:9s} {tgtL:5.1f} {hl[0]:5.1f} {hl[0]-tgtL:+6.1f} | "
              + " ".join(f"{q:5.1f}" for q in qs)
              + f" | {tgtC:5.1f} {hueC:5.1f} {hueC-tgtC:+6.1f} {dH:5.1f}")

    dLs = np.array([r[2] - r[1] for r in rows])
    dCs = np.array([r[4] - r[3] for r in rows])
    dHs = np.array([r[6] for r in rows])
    print(f"\nΔL: mean={dLs.mean():+.2f} sd={dLs.std():.2f} "
          f"正偏={int((dLs > 0).sum())}/{len(dLs)}")
    print(f"ΔC: mean={dCs.mean():+.2f} sd={dCs.std():.2f}")
    print(f"|Δh|: mean={dHs.mean():.1f}° max={dHs.max():.1f}°")

    # 哪个分位最接近目标 L
    print("\n各分位的 |ΔL| 均值：")
    for k, p in enumerate((10, 20, 30, 40, 50)):
        e = np.array([abs(r[5][k] - r[1]) for r in rows])
        print(f"  p{p}: {e.mean():5.2f}  (中位 {np.median(e):5.2f})")
    e = np.array([abs(r[2] - r[1]) for r in rows])
    print(f"  mean: {e.mean():5.2f}  (中位 {np.median(e):5.2f})")


if __name__ == '__main__':
    main()
