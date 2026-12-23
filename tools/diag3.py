# -*- coding: utf-8 -*-
"""v3 诊断：目标色 vs 六个候选，判断是"选错"还是"候选里没有"。"""
import json, glob, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB

ROLES = ['bg', 'hue', 'med', 'dark', 'bright', 'chroma']

def load():
    out = []
    for f in sorted(glob.glob(os.path.join(os.path.dirname(__file__), '..', 'bench', 'verify', '*.json'))):
        d = json.load(open(f))
        h = os.path.basename(f)[:-5]
        a = np.array(d['px'], float).reshape(96, 96, 3)
        out.append((h, a))
    return out

def analyze(a):
    """复刻 JS analyze 的候选生成（无 snap）"""
    lab = LB.rgb2lab(a)
    L = lab[..., 0]; C = np.hypot(lab[..., 1], lab[..., 2])
    N = 96 * 96
    flat = lab.reshape(-1, 3)
    Lf = L.ravel(); Cf = C.ravel()

    # 平整度
    K = np.array([1, 4, 7, 4, 1, 4, 16, 26, 16, 4, 7, 26, 41, 26, 7,
                  4, 16, 26, 16, 4, 1, 4, 7, 4, 1], float).reshape(5, 5)
    K /= K.sum()
    from scipy import ndimage as ndi
    mu = ndi.convolve(L, K, mode='nearest')
    mu2 = ndi.convolve(L * L, K, mode='nearest')
    sd = np.sqrt(np.maximum(mu2 - mu * mu, 0))

    mask = (sd < 5.0).astype(np.uint8)
    mask = ndi.binary_erosion(mask, np.ones((3, 3)), border_value=0).astype(np.uint8)
    mask = ndi.binary_dilation(mask, np.ones((3, 3)), border_value=0).astype(np.uint8)

    lb, nb = ndi.label(mask, structure=np.array([[0,1,0],[1,1,1],[0,1,0]]))
    bgFrac, bg = 0.0, None
    if nb:
        sizes = ndi.sum(mask, lb, range(1, nb + 1))
        k = int(np.argmax(sizes)) + 1
        bgFrac = sizes[k - 1] / N
        if bgFrac >= 0.35:
            bg = flat[lb.ravel() == k].mean(0)

    # 色相峰值
    hist = np.zeros(72)
    ok = (Lf > 8) & (Cf > 6)
    deg = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    df = deg.ravel()
    for i in np.nonzero(ok)[0]:
        hist[min(71, int(df[i] // 5))] += np.sqrt(Cf[i])
    nHue = int(ok.sum())
    if nHue > 20:
        t = np.arange(-14, 15)
        ker = np.exp(-0.5 * (t / 5.0) ** 2)
        sm = np.array([sum(hist[(b + t2) % 72] * ker[t2 + 14] for t2 in range(-14, 15)) for b in range(72)])
        peak = int(np.argmax(sm)) * 5 + 2.5
        d = np.abs(((df - peak + 540) % 360) - 180)
        sel = ok & (d < 22)
        hue = flat[sel].mean(0)
    else:
        hue = flat.mean(0)

    order = np.argsort(Lf); corder = np.argsort(Cf)
    q20 = max(1, round(N * 0.2)); q15 = max(1, round(N * 0.15))
    cand = {
        'bg': bg, 'hue': hue,
        'med': np.median(flat, axis=0),
        'dark': flat[order[:q20]].mean(0),
        'bright': flat[order[N - q20:]].mean(0),
        'chroma': flat[corder[N - q15:]].mean(0),
    }
    return cand, bgFrac, flat, lab

def main():
    data = load()
    print(f"{'target':9s} {'tgt L/C/h':>18s}  " + "  ".join(f'{r:>7s}' for r in ROLES) + "   best   role")
    tot = {'cascade': [], 'oracle': []}
    for h, a in data:
        tl = LB.rgb2lab(LB.hex2rgb(h))
        cand, bgFrac, flat, lab = analyze(a)
        ds = []
        for r in ROLES:
            c = cand[r]
            ds.append(1e9 if c is None else float(LB.de00(c, tl)))
        pick = 'bg' if cand['bg'] is not None else ('hue' if np.hypot(cand['hue'][1], cand['hue'][2]) >= 10 else 'dark')
        i = ROLES.index(pick)
        tot['cascade'].append(ds[i]); tot['oracle'].append(min(ds))
        L_, C_ = tl[0], np.hypot(tl[1], tl[2])
        hh = np.degrees(np.arctan2(tl[2], tl[1])) % 360
        print(f"{h:9s} {L_:5.1f}/{C_:5.1f}/{hh:5.0f}  " + "  ".join(f'{v:7.2f}' if v < 1e8 else '      -' for v in ds)
              + f"  {min(ds):6.2f}  {pick}")
    for k, v in tot.items():
        v = np.array(v)
        print(f"{k:8s} mean={v.mean():6.2f} med={np.median(v):5.2f} hit<5={int((v<5).sum())}/{len(v)} max={v.max():6.2f}")

main()
