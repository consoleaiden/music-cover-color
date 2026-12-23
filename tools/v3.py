# -*- coding: utf-8 -*-
"""v3 定版算法原型（与 JS/Kotlin 逐行对应）+ 基准 + LOO。

管线：两级缩放 300->256->96（居中裁方）→ Lab → 六候选 → 级联选择 → snap 到真实像素
"""
import itertools, json
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
import lab as LB
from lab import de00, rgb2lab, lab2rgb, rgb2hex

S = LB.load_all()
N = len(S)


def resize(a, w, h):
    return np.asarray(Image.fromarray(a.astype(np.uint8)).resize((w, h), Image.BILINEAR), float)


def prep(s, SIZE=96):
    a = s['rgb']
    H, W, _ = a.shape
    # 居中裁方
    side = min(H, W)
    y0, x0 = (H - side) // 2, (W - side) // 2
    a = a[y0:y0 + side, x0:x0 + side]
    a = resize(a, 256, 256)
    a = resize(a, SIZE, SIZE)
    return a


def candidates(a, std_th=4.0, area_th=0.15):
    lab = rgb2lab(a)
    H, W, _ = lab.shape
    L = lab[..., 0]
    C = np.hypot(lab[..., 1], lab[..., 2])
    fl = lab.reshape(-1, 3)
    k = np.array([[1, 4, 7, 4, 1], [4, 16, 26, 16, 4], [7, 26, 41, 26, 7],
                  [4, 16, 26, 16, 4], [1, 4, 7, 4, 1]], float)
    k /= k.sum()
    mu = ndi.convolve(L, k, mode='nearest')
    sd = np.sqrt(np.maximum(ndi.convolve(L * L, k, mode='nearest') - mu * mu, 0))
    flatness = 1.0 / (1.0 + sd)

    out = {}
    # 背景：最大平整区
    mask = ndi.binary_opening(sd < std_th, np.ones((3, 3)))
    lb, n = ndi.label(mask)
    bf, bc = 0.0, None
    for i in range(1, n + 1):
        sel = lb == i
        f = sel.sum() / (H * W)
        if f > bf:
            bf, bc = f, lab[sel].mean(0)
    out['bg'] = (bc, bf) if bc is not None and bf >= area_th else (None, bf)

    # 主体：色相峰值
    ok = (L.ravel() > 8) & (C.ravel() > 6)
    if ok.sum() > 20:
        l2 = fl[ok]
        h = np.degrees(np.arctan2(l2[:, 2], l2[:, 1])) % 360
        hist, edges = np.histogram(h, bins=72, range=(0, 360), weights=C.ravel()[ok] ** 0.5)
        ker = np.exp(-0.5 * (np.arange(-14, 15) / 5.0) ** 2)
        sm = np.convolve(np.concatenate([hist[-14:], hist, hist[:14]]), ker, 'same')[14:-14]
        peak = (edges[int(sm.argmax())] + 2.5) % 360
        d = np.abs((h - peak + 180) % 360 - 180)
        out['hue'] = l2[d < 22].mean(0) if (d < 22).any() else fl.mean(0)
    out['med'] = np.median(fl, 0)
    o = np.argsort(L.ravel())
    q = max(1, int(len(o) * 0.2))
    out['dark'] = fl[o[:q]].mean(0)
    out['bright'] = fl[o[-q:]].mean(0)
    oc = np.argsort(C.ravel())
    qc = max(1, int(len(oc) * 0.15))
    out['chroma'] = fl[oc[-qc:]].mean(0)
    out['mean'] = fl.mean(0)

    # 每候选的 pop / flat（仅用于排序展示）
    meta = {}
    for n2, c in out.items():
        if c is None or isinstance(c, tuple):
            continue
        d = de00(fl, c)
        near = d < 8.0
        meta[n2] = {'pop': float(near.mean()),
                    'flat': float(flatness.ravel()[near].mean()) if near.any() else 0.0}
    return out, meta, bf, lab, a


def snap(c, lab, a):
    d = de00(lab.reshape(-1, 3), c)
    i = int(d.argmin())
    return a.reshape(-1, 3)[i]


def v3(s, std_th=4.0, area_th=0.15, fb='hue'):
    out, meta, bf, lab, a = candidates(prep(s), std_th, area_th)
    c = out['bg'][0] if out['bg'][0] is not None else out[fb]
    return snap(c, lab, a), meta


rows = []
CACHE = {}


def cand_cached(i, std_th, area_th):
    key = (i, std_th, area_th)
    if key not in CACHE:
        s = S[i]
        out, meta, bf, lab, a = candidates(prep(s), std_th, area_th)
        bg = out['bg'][0]
        snapped = {'bg': (snap(bg, lab, a) if bg is not None else None)}
        for k, v in out.items():
            if k == 'bg' or v is None:
                continue
            snapped[k] = snap(v, lab, a)
        CACHE[key] = snapped
    return CACHE[key]


STDS = (2.5, 3.0, 4.0, 5.0, 6.0)
AREAS = (0.0, 0.2, 0.3, 0.4, 0.5)
FBS = ('hue', 'med', 'mean', 'chroma')

for i, s in enumerate(S):
    c, meta = v3(s)
    rows.append((s['hex'], rgb2hex(c), float(de00(rgb2lab(c), s['tl']))))
print(f"{'target':9s} {'v3':9s} {'ΔE':>6s}")
for r in rows:
    print(f'{r[0]:9s} {r[1]:9s} {r[2]:6.2f}')
v = np.array([r[2] for r in rows])
print(f'v3(默认) mean={v.mean():.2f} med={np.median(v):.2f} hit<5={int((v<5).sum())}/{N} max={v.max():.2f}')

for std_th in STDS:
    for area_th in AREAS:
        for i in range(N):
            cand_cached(i, std_th, area_th)


def price(i, std_th, area_th, fb):
    d = cand_cached(i, std_th, area_th)
    c = d['bg'] if d['bg'] is not None else d[fb]
    return float(de00(rgb2lab(c), S[i]['tl']))


def sweep(idx):
    out = []
    for std_th, area_th, fb in itertools.product(STDS, AREAS, FBS):
        ds = np.array([price(i, std_th, area_th, fb) for i in idx])
        out.append((ds.mean(), int((ds < 5).sum()), std_th, area_th, fb, ds))
    out.sort(key=lambda r: r[0])
    return out


print('\n--- 参数扫描 ---')
best = sweep(list(range(N)))
for b in best[:10]:
    print(f'  mean={b[0]:6.2f} hit={b[1]:2d} std={b[2]} area={b[3]} fb={b[4]}')

m, h, std_th, area_th, fb, ds = best[0]
print('\n最优逐项:')
for i, s in enumerate(S):
    print(f'  {s["hex"]:9s} ΔE={ds[i]:6.2f}')

loo = []
for i in range(N):
    tr = [j for j in range(N) if j != i]
    b = sweep(tr)[0]
    loo.append(price(i, b[2], b[3], b[4]))
loo = np.array(loo)
print(f'\nLOO（含调参）mean={loo.mean():6.2f} med={np.median(loo):6.2f} '
      f'hit<5={int((loo<5).sum())}/{N} max={loo.max():.2f}')

print('\n--- 调色板（k 个候选中的最小 ΔE）---')
PAL = ['bg', 'hue', 'med', 'dark', 'chroma', 'mean']
for k_ in range(1, 7):
    bm, bsub, bds = 1e9, None, None
    for sub in itertools.combinations(PAL, k_):
        ds = []
        ok = True
        for i in range(N):
            d = cand_cached(i, std_th, area_th)
            vals = [d[n] for n in sub if d.get(n) is not None]
            if not vals:
                ok = False
                break
            ds.append(min(float(de00(rgb2lab(c), S[i]['tl'])) for c in vals))
        if ok and np.mean(ds) < bm:
            bm, bsub, bds = np.mean(ds), sub, ds
    print(f'  k={k_} {bsub} mean={bm:.2f} hit<5={int((np.array(bds)<5).sum())}/19')

json.dump({'v3': [[r[0], r[1], r[2]] for r in rows],
           'best_params': [std_th, area_th, fb]},
          open('bench3.json', 'w'), indent=1)
