# -*- coding: utf-8 -*-
"""定版评估：无参数/少参数规则对照 + 导出 JS 校验数据。"""
import itertools, json, os
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
import lab as LB
from lab import de00, rgb2lab, lab2rgb, rgb2hex

S = LB.load_all()
N = len(S)
SIZE = 96
STD_TH = 5.0
AREA_TH = 0.35


def prep(s):
    a = s['rgb']
    H, W, _ = a.shape
    side = min(H, W)
    y0, x0 = (H - side) // 2, (W - side) // 2
    a = a[y0:y0 + side, x0:x0 + side]
    a = np.asarray(Image.fromarray(a.astype(np.uint8)).resize((256, 256), Image.BILINEAR), float)
    a = np.asarray(Image.fromarray(a.astype(np.uint8)).resize((SIZE, SIZE), Image.BILINEAR), float)
    return a


K5 = np.array([[1, 4, 7, 4, 1], [4, 16, 26, 16, 4], [7, 26, 41, 26, 7],
               [4, 16, 26, 16, 4], [1, 4, 7, 4, 1]], float)
K5 /= K5.sum()


def analyze(a, std_th=STD_TH, area_th=AREA_TH):
    lab = rgb2lab(a)
    H, W, _ = lab.shape
    L = lab[..., 0]
    C = np.hypot(lab[..., 1], lab[..., 2])
    fl = lab.reshape(-1, 3)
    mu = ndi.convolve(L, K5, mode='nearest')
    sd = np.sqrt(np.maximum(ndi.convolve(L * L, K5, mode='nearest') - mu * mu, 0))
    flatness = 1.0 / (1.0 + sd)

    mask = ndi.binary_opening(sd < std_th, np.ones((3, 3)))
    lb, n = ndi.label(mask)
    bf, bc = 0.0, None
    for i in range(1, n + 1):
        sel = lb == i
        f = sel.sum() / (H * W)
        if f > bf:
            bf, bc = f, lab[sel].mean(0)

    cand = {}
    cand['bg'] = bc if (bc is not None and bf >= area_th) else None
    cand['bgfrac'] = bf

    ok = (L.ravel() > 8) & (C.ravel() > 6)
    if ok.sum() > 20:
        l2 = fl[ok]
        h = np.degrees(np.arctan2(l2[:, 2], l2[:, 1])) % 360
        hist, edges = np.histogram(h, bins=72, range=(0, 360), weights=C.ravel()[ok] ** 0.5)
        ker = np.exp(-0.5 * (np.arange(-14, 15) / 5.0) ** 2)
        sm = np.convolve(np.concatenate([hist[-14:], hist, hist[:14]]), ker, 'same')[14:-14]
        peak = (edges[int(sm.argmax())] + 2.5) % 360
        d = np.abs((h - peak + 180) % 360 - 180)
        cand['hue'] = l2[d < 22].mean(0) if (d < 22).any() else fl.mean(0)
    else:
        cand['hue'] = fl.mean(0)
    cand['med'] = np.median(fl, 0)
    o = np.argsort(L.ravel()); q = max(1, int(len(o) * 0.2))
    cand['dark'] = fl[o[:q]].mean(0)
    cand['bright'] = fl[o[-q:]].mean(0)
    oc = np.argsort(C.ravel()); qc = max(1, int(len(oc) * 0.15))
    cand['chroma'] = fl[oc[-qc:]].mean(0)
    cand['mean'] = fl.mean(0)

    meta = {}
    for k, c in cand.items():
        if c is None or k == 'bgfrac':
            continue
        d = de00(fl, c)
        near = d < 8.0
        meta[k] = {'pop': float(near.mean()),
                   'flat': float(flatness.ravel()[near].mean()) if near.any() else 0.0,
                   'L': float(c[0]), 'C': float(np.hypot(c[1], c[2]))}
    return lab, a, cand, meta


def snap(c, lab, a):
    d = de00(lab.reshape(-1, 3), c)
    return a.reshape(-1, 3)[int(d.argmin())]


# ---------- 规则 ----------
def r_cascade(lab, a, cand, meta):
    if cand['bg'] is not None:
        return cand['bg']
    return cand['hue'] if meta['hue']['C'] >= 10 else cand['dark']


def r_medoid(lab, a, cand, meta):
    keys = [k for k in ('bg', 'hue', 'med', 'dark', 'bright', 'chroma') if cand.get(k) is not None]
    best, bs = None, 1e9
    for k in keys:
        s = sum(float(de00(cand[k], cand[j])) for j in keys if j != k)
        if s < bs:
            bs, best = s, k
    return cand[best]


def r_pop(lab, a, cand, meta):
    k = max(meta, key=lambda k: meta[k]['pop'])
    return cand[k]


def r_popflat(lab, a, cand, meta):
    def sc(k):
        return np.log(meta[k]['pop'] + 1e-3) + 0.8 * meta[k]['flat'] - abs(meta[k]['L'] - 45) / 60
    k = max(meta, key=sc)
    return cand[k]


def r_chromapop(lab, a, cand, meta):
    def sc(k):
        return (np.log(meta[k]['pop'] + 1e-3) + 0.5 * meta[k]['flat']
                + 0.03 * meta[k]['C'] - abs(meta[k]['L'] - 50) / 60)
    k = max(meta, key=sc)
    return cand[k]


RULES = {'cascade': r_cascade, 'medoid': r_medoid, 'maxpop': r_pop,
         'pop+flat': r_popflat, 'pop+flat+C': r_chromapop}

print(f"{'hex':9s} | " + ' '.join(f'{k:>9s}' for k in RULES))
ALL = []
for s in S:
    a = prep(s)
    lab, a2, cand, meta = analyze(a)
    row = {'hex': s['hex']}
    line = []
    for k, f in RULES.items():
        c = snap(f(lab, a2, cand, meta), lab, a2)
        d = float(de00(rgb2lab(c), s['tl']))
        row[k] = [rgb2hex(c), d]
        line.append(f'{d:9.2f}')
    ALL.append(row)
    print(f"{s['hex']:9s} | " + ' '.join(line))

print()
for k in RULES:
    v = np.array([r[k][1] for r in ALL])
    print(f'{k:12s} mean={v.mean():6.2f} med={np.median(v):6.2f} '
          f'hit<5={int((v<5).sum()):2d}/{N} hit<3={int((v<3).sum()):2d}/{N} max={v.max():5.2f}')

# 调色板
PAL = ['bg', 'hue', 'med', 'dark', 'bright', 'chroma']
pal = []
for s in S:
    a = prep(s)
    lab, a2, cand, meta = analyze(a)
    cols = []
    for k in PAL:
        if cand.get(k) is None:
            continue
        c = snap(cand[k], lab, a2)
        if all(de00(c, x) > 6 for x in cols):
            cols.append(c)
    pal.append(cols)
for k_ in (1, 2, 3, 4, 5):
    ds = [min(float(de00(rgb2lab(c), S[i]['tl'])) for c in pal[i][:k_]) for i in range(N)]
    ds = np.array(ds)
    print(f'palette top{k_}: mean={ds.mean():6.2f} hit<5={int((ds<5).sum())}/19')

# 导出 JS 校验数据（96x96 RGB + 目标色）
out = os.path.join('..', 'bench', 'verify')
os.makedirs(out, exist_ok=True)
for s in S:
    a = prep(s)
    json.dump({'hex': s['hex'],
               'px': a.astype(int).ravel().tolist()},
              open(os.path.join(out, s['hex'].lstrip('#') + '.json'), 'w'))
json.dump(ALL, open(os.path.join('..', 'bench', 'bench3.json'), 'w'), indent=1)
print('导出完成', len(S))
