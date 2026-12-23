# -*- coding: utf-8 -*-
"""假设：主题色 = 图中“最大平整色块”的颜色。"""
import numpy as np
from scipy import ndimage as ndi
import lab as LB
from lab import de00, rgb2lab, rgb2hex

S = LB.load_all()


def flat_regions(s, std_th=2.2, min_frac=0.012):
    lab = s['lab']
    m = lab.mean(2)
    # 局部标准差（5x5）
    k = np.ones((5, 5)) / 25.0
    mu = ndi.convolve(m, k, mode='nearest')
    mu2 = ndi.convolve(m * m, k, mode='nearest')
    sd = np.sqrt(np.maximum(mu2 - mu * mu, 0))
    mask = sd < std_th
    mask = ndi.binary_opening(mask, np.ones((3, 3)))
    lab_l, n = ndi.label(mask)
    H, W = m.shape
    out = []
    for i in range(1, n + 1):
        sel = lab_l == i
        a = int(sel.sum())
        if a < H * W * min_frac:
            continue
        out.append((a, lab[sel].mean(0), sel))
    out.sort(key=lambda t: -t[0])
    return out


print(f"{'hex':9s} {'#reg':>4s} {'rk':>3s} {'area%':>6s} {'ΔE_best':>8s} {'ΔE_top1':>8s}")
res = []
for s in S:
    regs = flat_regions(s)
    if not regs:
        print(f"{s['hex']:9s} none")
        continue
    tl = s['tl']
    # 目标最近像素所属区域
    dd = de00(s['lab'].reshape(-1, 3), tl)
    i = int(dd.argmin())
    y, x = divmod(i, s['lab'].shape[1])
    rid = 0
    for j, (a, c, sel) in enumerate(regs):
        if sel[y, x]:
            rid = j + 1
            break
    des = [de00(c, tl) for a, c, sel in regs]
    best = int(np.argmin(des))
    print(f"{s['hex']:9s} {len(regs):4d} {rid:3d} {regs[0][0]/(300*300)*100:6.1f} "
          f"{des[best]:8.2f} {des[0]:8.2f}   top1color={rgb2hex(LB.lab2rgb(regs[0][1]))}")
    res.append((des[0], des[best]))
res = np.array(res)
print('top1 mean ΔE', res[:, 0].mean(), 'hit<5', (res[:, 0] < 5).sum(), '/', len(res))
