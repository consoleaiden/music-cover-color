# -*- coding: utf-8 -*-
"""规则电池：逐条确定性规则在 19 样本上的 ΔE00 表现。"""
import numpy as np
import lab as LB
from lab import de00, rgb2lab, lab2rgb, rgb2hex

S = LB.load_all()
N = len(S)
print('samples', N)


def ev(name, fn, snap=True):
    ds = []
    outs = []
    for s in S:
        c = np.asarray(fn(s), dtype=np.float64)
        if snap:
            lab = rgb2lab(c)
            dd = de00(s['lab'].reshape(-1, 3), lab)
            i = int(dd.argmin())
            c = s['rgb'].reshape(-1, 3)[i]
        outs.append(rgb2hex(c))
        ds.append(float(de00(rgb2lab(c), s['tl'])))
    ds = np.array(ds)
    print(f"{name:26s} mean={ds.mean():6.2f} med={np.median(ds):6.2f} "
          f"max={ds.max():6.2f} hit<5={int((ds<5).sum()):2d}/{N} hit<3={int((ds<3).sum()):2d}/{N}")
    return ds, outs


def quant_mode(a, bins):
    q = np.clip((a / 256.0 * bins).astype(int), 0, bins - 1)
    key = (q[..., 0] * bins + q[..., 1]) * bins + q[..., 2]
    cnt = np.bincount(key.ravel(), minlength=bins ** 3)
    k = int(cnt.argmax())
    sel = key == k
    return a[sel].mean(axis=0)


def down(a, n):
    from PIL import Image
    im = Image.fromarray(a.astype(np.uint8)).resize((n, n), Image.BILINEAR)
    return np.asarray(im, dtype=np.float64)


print('\n=== 统计类 ===')
ev('mean_rgb', lambda s: s['rgb'].reshape(-1, 3).mean(0))
ev('median_rgb', lambda s: np.median(s['rgb'].reshape(-1, 3), 0))
ev('mean_lab', lambda s: lab2rgb(s['lab'].reshape(-1, 3).mean(0)))
ev('median_lab', lambda s: lab2rgb(np.median(s['lab'].reshape(-1, 3), 0)))
for t in (10, 20, 30, 40):
    def tri(s, t=t):
        v = s['rgb'].reshape(-1, 3)
        L = s['lab'].reshape(-1, 3)[:, 0]
        lo, hi = np.percentile(L, t), np.percentile(L, 100 - t)
        return v[(L >= lo) & (L <= hi)].mean(0)
    ev(f'trim_mean_L{t}', tri)


def band(a, k):
    H, W, _ = a.shape
    b = max(1, int(min(H, W) * k))
    parts = [a[:b].reshape(-1, 3), a[-b:].reshape(-1, 3),
             a[:, :b].reshape(-1, 3), a[:, -b:].reshape(-1, 3)]
    return np.concatenate(parts).mean(0)


for k in (0.03, 0.06, 0.10, 0.20):
    ev(f'border_mean_{int(k*100)}%', lambda s, k=k: band(s['rgb'], k))


def corners(a, k):
    H, W, _ = a.shape
    b = max(1, int(min(H, W) * k))
    ps = [a[:b, :b].reshape(-1, 3), a[:b, -b:].reshape(-1, 3),
          a[-b:, :b].reshape(-1, 3), a[-b:, -b:].reshape(-1, 3)]
    return np.concatenate(ps).mean(0)


for k in (0.10, 0.20, 0.30):
    ev(f'corner_mean_{int(k*100)}%', lambda s, k=k: corners(s['rgb'], k))


def center(a, k):
    H, W, _ = a.shape
    h = int(H * k); w = int(W * k)
    y0 = (H - h) // 2; x0 = (W - w) // 2
    return a[y0:y0 + h, x0:x0 + w].reshape(-1, 3).mean(0)


for k in (0.1, 0.2, 0.4):
    ev(f'center_mean_{int(k*100)}%', lambda s, k=k: center(s['rgb'], k))

ev('top_band_25%', lambda s: s['rgb'][:int(s['rgb'].shape[0] * .25)].reshape(-1, 3).mean(0))
ev('bottom_band_25%', lambda s: s['rgb'][-int(s['rgb'].shape[0] * .25):].reshape(-1, 3).mean(0))

print('\n=== 量化众数 ===')
for b in (4, 6, 8, 12, 16, 32):
    ev(f'quant_mode_{b}^3', lambda s, b=b: quant_mode(s['rgb'], b), snap=False)
    ev(f'quant_mode_{b}^3_snap', lambda s, b=b: quant_mode(s['rgb'], b), snap=True)
for n in (8, 16, 24, 32, 48, 64):
    ev(f'down{n}_mean', lambda s, n=n: down(s['rgb'], n).reshape(-1, 3).mean(0), snap=False)
    ev(f'down{n}_mode', lambda s, n=n: quant_mode(down(s['rgb'], n), 8), snap=True)

print('\n=== 色相加权 ===')
def hue_weighted(s):
    lab = s['lab'].reshape(-1, 3)
    C = np.hypot(lab[:, 1], lab[:, 2])
    ok = (lab[:, 0] > 8) & (C > 6)
    lab2 = lab[ok]
    h = np.degrees(np.arctan2(lab2[:, 2], lab2[:, 1])) % 360
    hist, edges = np.histogram(h, bins=72, range=(0, 360), weights=C[ok] ** 0.5)
    # 圆核平滑
    k = np.exp(-0.5 * (np.arange(-12, 13) / 4.0) ** 2)
    sm = np.convolve(np.concatenate([hist[-12:], hist, hist[:12]]), k, 'same')[12:-12]
    peak = (edges[int(sm.argmax())] + 2.5) % 360
    d = np.abs((h - peak + 180) % 360 - 180)
    sel = d < 22
    return lab2[sel].mean(0) if sel.any() else lab.mean(0)


ev('hue_peak_mean', lambda s: lab2rgb(hue_weighted(s)), snap=False)
ev('hue_peak_mean_snap', lambda s: lab2rgb(hue_weighted(s)), snap=True)


def kmeans_top(s, K=5, it=12):
    v = s['lab'].reshape(-1, 3)
    rng = np.random.default_rng(0)
    C = v[rng.choice(len(v), K, replace=False)]
    for _ in range(it):
        d = ((v[:, None, :] - C[None, :, :]) ** 2).sum(-1)
        a = d.argmin(1)
        for k in range(K):
            if (a == k).any():
                C[k] = v[a == k].mean(0)
    cnt = np.bincount(a, minlength=K)
    return lab2rgb(C[int(cnt.argmax())]), cnt, C


ev('kmeans5_top_lab', lambda s: kmeans_top(s)[0], snap=True)
ev('kmeans5_top_lab_nosnap', lambda s: kmeans_top(s)[0], snap=False)

print('\n=== 固定坐标扫描 ===')
step = 4
pos = []
for s in S:
    H, W, _ = s['rgb'].shape
    g = s['lab'][::step, ::step]
    ds = de00(g, s['tl'])
    pos.append(ds)
pos = np.stack(pos)  # 19 x h x w
mean_map = pos.mean(0)
flat = mean_map.ravel()
idx = np.argsort(flat)[:12]
print('最佳固定位置（平均ΔE00）:')
for i in idx:
    y, x = divmod(int(i), mean_map.shape[1])
    print(f'  ({x*step:3d},{y*step:3d}) rel=({x*step/(S[0]["rgb"].shape[1]-1):.2f},{y*step/(S[0]["rgb"].shape[0]-1):.2f}) mean={flat[i]:.2f}')
print('全景平均', mean_map.mean())
