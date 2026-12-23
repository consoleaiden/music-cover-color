# -*- coding: utf-8 -*-
"""诊断：目标色在各量化层级里的“名次/占比/极值身份”。"""
import numpy as np
import lab as LB
from lab import de00, rgb2lab, lab2rgb, rgb2hex

S = LB.load_all()
print(f"{'hex':9s} {'L*':>5s} {'C*':>5s} | " + " ".join(f"{b:>2d}^3 rk/sh" for b in (4, 6, 8, 12, 16, 24, 32)))
for s in S:
    a = s['rgb'].reshape(-1, 3)
    lab = s['lab'].reshape(-1, 3)
    tl = s['tl']
    # 目标最近的像素簇
    cells = []
    for b in (4, 6, 8, 12, 16, 24, 32):
        q = np.clip((a / 256.0 * b).astype(int), 0, b - 1)
        key = (q[:, 0] * b + q[:, 1]) * b + q[:, 2]
        cnt = np.bincount(key, minlength=b ** 3)
        # 目标色所在 bin
        tkey = (int(tl[0] * 0 + 0),)  # placeholder
        tq = np.clip((np.asarray(s['t']) / 256.0 * b).astype(int), 0, b - 1)
        tk = (tq[0] * b + tq[1]) * b + tq[2]
        order = np.argsort(-cnt)
        rank = int(np.where(order == tk)[0][0]) + 1
        share = cnt[tk] / len(a)
        cells.append(f"{rank:4d}/{share*100:4.1f}%")
    C = np.hypot(tl[1], tl[2])
    print(f"{s['hex']:9s} {tl[0]:5.1f} {C:5.1f} | " + " ".join(cells))

print('\n=== 分位身份 ===')
print(f"{'hex':9s} {'L%ile':>6s} {'C%ile':>6s} {'Cmax%':>7s} {'flat%':>6s}")
for s in S:
    lab = s['lab'].reshape(-1, 3)
    tl = s['tl']
    C = np.hypot(lab[:, 1], lab[:, 2])
    L = lab[:, 0]
    Lp = 100.0 * (L < tl[0]).mean()
    Cp = 100.0 * (C < np.hypot(tl[1], tl[2])).mean()
    print(f"{s['hex']:9s} {Lp:6.1f} {Cp:6.1f} {100.0*np.hypot(tl[1],tl[2])/max(C.max(),.1):7.1f}")
