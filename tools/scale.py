# -*- coding: utf-8 -*-
"""假设 H：主题色 = 封面某主色 × 固定暗化系数（或与黑/白按固定比例混合）。
对每个样本、每个候选，拟合最优 alpha，看 alpha 是否跨样本一致。"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, candidates

CAND = ['mean', 'bg', 'hue', 'med', 'km', 'bottom', 'border', 'chroma']
ALPHAS = np.arange(0.20, 1.001, 0.02)


def srgb_mix(rgb, alpha, base=(0, 0, 0)):
    return np.array(base, float) * (1 - alpha) + np.asarray(rgb, float) * alpha


def main():
    data = load()
    print(f"{'target':9s} " + " ".join(f'{k:>12s}' for k in CAND))
    best_alpha = {k: [] for k in CAND}
    best_de = {k: [] for k in CAND}
    for h, a in data:
        cand, labs, flat = candidates(a)
        tl = LB.rgb2lab(LB.hex2rgb(h))
        cells = []
        for k in CAND:
            c = cand.get(k)
            if c is None:
                cells.append('           -')
                best_alpha[k].append(np.nan); best_de[k].append(np.nan)
                continue
            rgb = np.clip(LB.lab2rgb(c), 0, 255)
            ds = []
            for al in ALPHAS:
                ds.append(LB.de00(LB.rgb2lab(srgb_mix(rgb, al)), tl))
            j = int(np.argmin(ds))
            cells.append(f'{ALPHAS[j]:5.2f}/{ds[j]:5.1f}')
            best_alpha[k].append(ALPHAS[j]); best_de[k].append(ds[j])
        print(f'{h:9s} ' + " ".join(cells))

    print('\n各候选：最优 alpha 的中位数 / 均值 / 用全局中位 alpha 时的平均 ΔE')
    for k in CAND:
        al = np.array(best_alpha[k], float)
        de = np.array(best_de[k], float)
        med = np.nanmedian(al)
        # 用全局 alpha 重算
        ds2 = []
        for h, a in data:
            cand, labs, flat = candidates(a)
            c = cand.get(k)
            if c is None:
                continue
            rgb = np.clip(LB.lab2rgb(c), 0, 255)
            ds2.append(LB.de00(LB.rgb2lab(srgb_mix(rgb, med)), LB.rgb2lab(LB.hex2rgb(h))))
        ds2 = np.array(ds2)
        print(f'  {k:8s} alpha med={med:4.2f} mean={np.nanmean(al):4.2f} sd={np.nanstd(al):4.2f} '
              f'| 用med: ΔE mean={ds2.mean():5.2f} hit<5={int((ds2<5).sum()):2d}/{len(ds2)} max={ds2.max():5.1f}')


if __name__ == '__main__':
    main()
