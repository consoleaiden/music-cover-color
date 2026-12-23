# -*- coding: utf-8 -*-
"""候选电池 v4：扩一批候选（众数/调色板簇/边框/中心/分带），
全部 snap 回真实像素后逐个评估，找单规则最强项与最小级联。"""
import json, glob, os, sys, itertools
import numpy as np
from scipy import ndimage as ndi
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB

SIZE = 96
N = SIZE * SIZE
K5 = np.array([1, 4, 7, 4, 1, 4, 16, 26, 16, 4, 7, 26, 41, 26, 7,
               4, 16, 26, 16, 4, 1, 4, 7, 4, 1], float).reshape(5, 5)
K5 /= K5.sum()


def load():
    out = []
    for f in sorted(glob.glob(os.path.join(os.path.dirname(__file__), '..', 'bench', 'verify', '*.json'))):
        d = json.load(open(f))
        h = os.path.basename(f)[:-5]
        a = np.array(d['px'], float).reshape(SIZE, SIZE, 3)
        out.append((h, a))
    return out


def prep(a):
    lab = LB.rgb2lab(a)
    L = lab[..., 0]
    C = np.hypot(lab[..., 1], lab[..., 2])
    mu = ndi.convolve(L, K5, mode='nearest')
    mu2 = ndi.convolve(L * L, K5, mode='nearest')
    sd = np.sqrt(np.maximum(mu2 - mu * mu, 0))
    return lab, L, C, sd


def snap(labv, flat, labs):
    """把均值贴回最近的真实像素"""
    d = np.array([LB.de00(labs[i], labv) for i in range(len(labs))])
    k = int(np.argmin(d))
    return labs[k], flat[k], d[k]


def modal(flat, labs, bits=5, min_count=6):
    """量化众数：bits 位量化后取最大桶，返回桶内均值（未 snap）"""
    q = (flat // (256 // (1 << bits))).astype(int)
    key = q[:, 0] * 4096 + q[:, 1] * 64 + q[:, 2]
    vals, cnt = np.unique(key, return_counts=True)
    if len(vals) == 0:
        return flat.mean(0), 0
    k = int(np.argmax(cnt))
    m = key == vals[k]
    return flat[m].mean(0), cnt[k] / len(flat)


def kmeans(labs, k=8, iters=12, seed=0):
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(labs), k, replace=False)
    cen = labs[idx].copy()
    for _ in range(iters):
        d = ((labs[:, None, :] - cen[None]) ** 2).sum(2)
        asg = d.argmin(1)
        for j in range(k):
            m = asg == j
            if m.sum():
                cen[j] = labs[m].mean(0)
    cnt = np.array([(asg == j).sum() for j in range(k)])
    return cen, cnt, asg


def candidates(a):
    lab, L, C, sd = prep(a)
    flat = a.reshape(-1, 3)
    labs = lab.reshape(-1, 3)
    Lf = L.ravel(); Cf = C.ravel()
    out = {}

    out['mean'] = labs.mean(0)
    out['med'] = np.median(labs, axis=0)

    m5, f5 = modal(flat, labs, 5)
    out['mode5'] = m5
    m4, f4 = modal(flat, labs, 4)
    out['mode4'] = m4

    cen, cnt, asg = kmeans(labs)
    # 最大簇 & 最平整的大簇
    jmax = int(np.argmax(cnt))
    out['km'] = labs[asg == jmax].mean(0)
    # 按 (count * flatness) 排序取第一
    score = []
    for j in range(len(cnt)):
        m = asg == j
        if cnt[j] < N * 0.02:
            score.append(-1)
            continue
        score.append(cnt[j] * (1.0 / (1 + sd.ravel()[m].mean())))
    out['kmflat'] = labs[asg == int(np.argmax(score))].mean(0)

    # 平整区
    mask = (sd < 5.0).astype(np.uint8)
    mask = ndi.binary_erosion(mask, np.ones((3, 3)), border_value=0).astype(np.uint8)
    mask = ndi.binary_dilation(mask, np.ones((3, 3)), border_value=0).astype(np.uint8)
    st = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]])
    lb_, nb = ndi.label(mask, structure=st)
    sizes = ndi.sum(mask, lb_, range(1, nb + 1)) if nb else np.array([])
    if nb:
        k = int(np.argmax(sizes)) + 1
        m = lb_.ravel() == k
        out['bg'] = labs[m].mean(0)
        out['bg_frac'] = sizes[k - 1] / N
        # 最大彩色平整区
        best, bf = None, 0
        for j in range(1, nb + 1):
            mm = lb_.ravel() == j
            if sizes[j - 1] < N * 0.03:
                continue
            cc = labs[mm].mean(0)
            if np.hypot(cc[1], cc[2]) > 8 and sizes[j - 1] > bf:
                best, bf = cc, sizes[j - 1]
        out['bgc'] = best
        # 区域内的众数
        if m.sum():
            out['bgmode'] = modal(flat[m], labs[m], 5)[0]
    else:
        out['bg_frac'] = 0.0

    # 色相峰
    hist = np.zeros(72)
    ok = (Lf > 8) & (Cf > 6)
    deg = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360
    df = deg.ravel()
    for i in np.nonzero(ok)[0]:
        hist[min(71, int(df[i] // 5))] += np.sqrt(Cf[i])
    if ok.sum() > 20:
        t = np.arange(-14, 15)
        ker = np.exp(-0.5 * (t / 5.0) ** 2)
        sm = np.array([sum(hist[(b + t2) % 72] * ker[t2 + 14] for t2 in range(-14, 15)) for b in range(72)])
        peak = int(np.argmax(sm)) * 5 + 2.5
        d = np.abs(((df - peak + 540) % 360) - 180)
        sel = ok & (d < 22)
        out['hue'] = labs[sel].mean(0) if sel.any() else labs.mean(0)
    else:
        out['hue'] = labs.mean(0)

    order = np.argsort(Lf); corder = np.argsort(Cf)
    q20 = max(1, round(N * 0.2)); q15 = max(1, round(N * 0.15))
    out['dark'] = labs[order[:q20]].mean(0)
    out['bright'] = labs[order[N - q20:]].mean(0)
    out['chroma'] = labs[corder[N - q15:]].mean(0)

    # 空间区域
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    ring = (yy < 6) | (yy >= SIZE - 6) | (xx < 6) | (xx >= SIZE - 6)
    out['border'] = labs[ring.ravel()].mean(0)
    ctr = (np.abs(yy - SIZE / 2) < SIZE * 0.2) & (np.abs(xx - SIZE / 2) < SIZE * 0.2)
    out['center'] = labs[ctr.ravel()].mean(0)
    out['top'] = labs[(yy < SIZE // 3).ravel()].mean(0)
    out['bottom'] = labs[(yy >= SIZE * 2 // 3).ravel()].mean(0)
    out['p50_80'] = labs[order[int(N * 0.5):int(N * 0.8)]].mean(0)
    out['p70_90'] = labs[order[int(N * 0.7):int(N * 0.9)]].mean(0)

    return out, labs, flat


def main():
    data = load()
    names = None
    M = []
    meta = []
    for h, a in data:
        cand, labs, flat = candidates(a)
        tl = LB.rgb2lab(LB.hex2rgb(h))
        row = {}
        for k, v in cand.items():
            if k.endswith('_frac') or v is None:
                continue
            s, rgbv, _ = snap(v, flat, labs)
            row[k] = float(LB.de00(s, tl))
        if names is None:
            names = [k for k in cand if not k.endswith('_frac') and cand[k] is not None]
        M.append([row.get(k, 1e9) for k in names])
        meta.append({'hex': h, 'bg_frac': cand.get('bg_frac', 0.0), 'tl': tl})
    M = np.array(M)
    print('单候选（snap 后）:')
    stats = []
    for i, k in enumerate(names):
        v = M[:, i]
        stats.append((v.mean(), int((v < 5).sum()), k, np.median(v)))
    for s in sorted(stats):
        print(f'  {s[2]:8s} mean={s[0]:6.2f} med={s[3]:6.2f} hit<5={s[1]:2d}/19 max={M[:, names.index(s[2])].max():6.2f}')

    print('\n逐样本（前 6 强）:')
    top6 = [s[2] for s in sorted(stats)[:6]]
    print(f"{'target':9s} " + " ".join(f'{k:>7s}' for k in top6))
    for i, mt in enumerate(meta):
        print(f"{mt['hex']:9s} " + " ".join(f'{M[i, names.index(k)]:7.2f}' for k in top6))

    # 最佳单候选逐项
    bk = sorted(stats)[0][2]
    print(f"\n最佳单候选 {bk} 逐项:")
    for i, mt in enumerate(meta):
        print(f"  {mt['hex']:9s} ΔE={M[i, names.index(bk)]:6.2f} bgFrac={mt['bg_frac']:.2f}")


if __name__ == '__main__':
    main()
