# -*- coding: utf-8 -*-
"""候选色 + 3 参数打分器：先造 9 个候选，再用 pop/flat/L先验 打分选择。"""
import itertools
import numpy as np
from scipy import ndimage as ndi
import lab as LB
from lab import de00, rgb2lab, lab2rgb, rgb2hex

S = LB.load_all()
N = len(S)


def build(s):
    lab = s['lab']
    H, W, _ = lab.shape
    L = lab[..., 0]
    A, B = lab[..., 1], lab[..., 2]
    C = np.hypot(A, B)
    flat_lab = lab.reshape(-1, 3)

    k = np.ones((5, 5)) / 25.0
    mu = ndi.convolve(L, k, mode='nearest')
    sd = np.sqrt(np.maximum(ndi.convolve(L * L, k, mode='nearest') - mu * mu, 0))
    flatness = 1.0 / (1.0 + sd)                      # 越大越平

    yy, xx = np.mgrid[0:H, 0:W]
    bd = np.minimum.reduce([yy, xx, H - 1 - yy, W - 1 - xx]) / (min(H, W) * 0.5)
    ins = np.zeros((H, W), bool)
    ins[int(H * .35):int(H * .65), int(W * .35):int(W * .65)] = True
    bdm = bd < 0.12

    cands = {}

    # 1 最大平整区域
    mask = ndi.binary_opening(sd < 4.0, np.ones((3, 3)))
    lb, n = ndi.label(mask)
    best = None
    for i in range(1, n + 1):
        sel = lb == i
        a = int(sel.sum())
        if best is None or a > best[0]:
            best = (a, sel)
    if best and best[0] > 0.05 * H * W:
        cands['flat'] = lab[best[1]].mean(0)

    # 2 色相峰值
    v = L.ravel() > 8
    ok = v & (C.ravel() > 6)
    if ok.sum() > 50:
        l2 = flat_lab[ok]
        h = np.degrees(np.arctan2(l2[:, 2], l2[:, 1])) % 360
        w = C.ravel()[ok] ** 0.5
        hist, edges = np.histogram(h, bins=72, range=(0, 360), weights=w)
        ker = np.exp(-0.5 * (np.arange(-14, 15) / 5.0) ** 2)
        sm = np.convolve(np.concatenate([hist[-14:], hist, hist[:14]]), ker, 'same')[14:-14]
        peak = (edges[int(sm.argmax())] + 2.5) % 360
        d = np.abs((h - peak + 180) % 360 - 180)
        if (d < 22).any():
            cands['hue'] = l2[d < 22].mean(0)

    # 3 中位
    cands['med'] = np.median(flat_lab, 0)
    # 4/5 最暗/最亮 20%
    o = np.argsort(L.ravel())
    q = max(1, int(len(o) * 0.2))
    cands['dark'] = flat_lab[o[:q]].mean(0)
    cands['bright'] = flat_lab[o[-q:]].mean(0)
    # 6 最高彩度 15%
    oc = np.argsort(C.ravel())
    qc = max(1, int(len(oc) * 0.15))
    cands['chroma'] = flat_lab[oc[-qc:]].mean(0)
    # 7 边框带
    cands['border'] = lab[bdm].mean(0)
    # 8 中心
    cands['center'] = lab[ins].mean(0)
    # 9 主导 16^3 桶
    a8 = s['rgb']
    qq = np.clip((a8 / 16.0).astype(int), 0, 15)
    key = (qq[..., 0] * 16 + qq[..., 1]) * 16 + qq[..., 2]
    cnt = np.bincount(key.ravel(), minlength=4096)
    kb = int(cnt.argmax())
    cands['mode'] = lab[key == kb].mean(0)

    names = list(cands.keys())
    cabs = np.stack([cands[n] for n in names])
    Cmax = max(C.max(), 1e-6)

    rows = []
    for n, c in zip(names, cabs):
        d = de00(flat_lab, c)
        near = d < 8.0
        pop = near.mean()
        fl = float(flatness.ravel()[near].mean()) if near.any() else 0.0
        rows.append({
            'name': n, 'lab': c,
            'pop': pop, 'flat': fl,
            'L': c[0], 'C': np.hypot(c[1], c[2]) / Cmax,
        })
    return rows


CAND = [build(s) for s in S]
print('候选生成完成', [len(c) for c in CAND], flush=True)

NAMES = ['flat', 'hue', 'med', 'dark', 'bright', 'chroma', 'border', 'center', 'mode']


def evaluate(a, b, c, prior, idx):
    ds = []
    for i in idx:
        best, bd = None, -1e9
        for r in CAND[i]:
            sc = (a * np.log(r['pop'] + 1e-3) + b * r['flat']
                  + c * r['C'] - abs(r['L'] - prior) / 50.0)
            if sc > bd:
                bd, best = sc, r
        ds.append((float(de00(best['lab'], S[i]['tl'])), best['name']))
    return ds


grid = list(itertools.product((0.0, 0.5, 1.0, 2.0), (0.0, 0.3, 0.6, 1.0, 1.5),
                              (0.0, 0.5, 1.0), (35, 45, 55, 65)))
print('组合数', len(grid), flush=True)

results = []
for p in grid:
    ds = evaluate(*p, list(range(N)))
    v = np.array([d for d, _ in ds])
    results.append((v.mean(), int((v < 5).sum()), p, v, [d[1] for d in ds]))
results.sort(key=lambda r: r[0])
print(f"\n{'mean':>6s} {'hit<5':>5s}  params (a=logpop b=flat c=C priorL)")
for r in results[:12]:
    print(f'{r[0]:6.2f} {r[1]:5d}  {r[2]}')

m, h, p, v, picks = results[0]
print('\n最优逐项:')
for i, s in enumerate(S):
    print(f'  {s["hex"]:9s} ΔE={v[i]:6.2f}  选了 {picks[i]}')

# LOO：用训练集选参数，评估留出样本
loo = []
for i in range(N):
    tr = [j for j in range(N) if j != i]
    best_p, best_m = None, 1e9
    for pp in grid:
        ds = evaluate(*pp, tr)
        mm = np.mean([d for d, _ in ds])
        if mm < best_m:
            best_m, best_p = mm, pp
    ds = evaluate(*best_p, [i])
    loo.append(ds[0][0])
loo = np.array(loo)
print(f'\nLOO（参数也在训练集上选） mean={loo.mean():6.2f} med={np.median(loo):6.2f} '
      f'hit<5={int((loo<5).sum())}/{N} max={loo.max():.2f}')
