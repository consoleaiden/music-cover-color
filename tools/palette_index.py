# -*- coding: utf-8 -*-
"""假设：目标色 = 调色板中的固定序号 swatch。测试多种调色板定义 + 排序方式。"""
import numpy as np
import lab as LB
from lab import de00, rgb2lab, lab2rgb, rgb2hex

S = LB.load_all()
N = len(S)


def palette(s, bits=5, min_frac=0.004):
    a = s['rgb'].reshape(-1, 3)
    lab = s['lab'].reshape(-1, 3)
    b = 1 << bits
    q = np.clip((a / (256.0 / b)).astype(int), 0, b - 1)
    key = (q[:, 0] * b + q[:, 1]) * b + q[:, 2]
    uniq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    sw = []
    for j in range(len(uniq)):
        sel = inv == j
        pop = cnt[j] / len(a)
        if pop < min_frac:
            continue
        c = lab[sel].mean(0)
        sw.append({'lab': c, 'pop': pop})
    return sw


ORDERS = {
    'pop': lambda sw: sorted(sw, key=lambda x: -x['pop']),
    'L_asc': lambda sw: sorted(sw, key=lambda x: x['lab'][0]),
    'L_desc': lambda sw: sorted(sw, key=lambda x: -x['lab'][0]),
    'C_desc': lambda sw: sorted(sw, key=lambda x: -np.hypot(x['lab'][1], x['lab'][2])),
    'C_asc': lambda sw: sorted(sw, key=lambda x: np.hypot(x['lab'][1], x['lab'][2])),
    'popC': lambda sw: sorted(sw, key=lambda x: -(x['pop'] * np.hypot(x['lab'][1], x['lab'][2]))),
}

KMAX = 8
for bits in (4, 5, 6):
    for mf in (0.002, 0.01):
        P = [ORDERS[o](palette(s, bits, mf)) for s in S for o in ['pop']]  # 占位
        P = {o: [ORDERS[o](palette(s, bits, mf)) for s in S] for o in ORDERS}
        for o in ORDERS:
            # 每个样本各序号处的 ΔE
            M = np.full((N, KMAX), np.nan)
            for i in range(N):
                for k, sw in enumerate(P[o][i][:KMAX]):
                    M[i, k] = de00(sw['lab'], S[i]['tl'])
            best_idx = np.nanargmin(M, 1)
            line = []
            for k in range(KMAX):
                col = M[:, k]
                ok = ~np.isnan(col)
                if ok.sum() >= N * 0.8:
                    line.append(f'k{k}:{np.nanmean(col):5.1f}/{(col[ok]<5).sum():2d}')
            hist = np.bincount(best_idx, minlength=KMAX)
            print(f'bits={bits} mf={mf} {o:7s} 最佳序号分布={list(hist)}')
            print('        ', ' '.join(line))
