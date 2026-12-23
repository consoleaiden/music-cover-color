# -*- coding: utf-8 -*-
"""生成 bench4.json：Python 参考实现（含 snap）的 v4 结果，供 verify.js 与 JS 交叉校验。"""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, candidates, prep

AREA, LBG, ML, CH = 0.30, 8.0, 18.0, 10.0


def main():
    out = []
    for h, a in load():
        cand, labs, flat = candidates(a)
        lab, L, C, sd = prep(a)
        meanL = float(L.mean())
        if cand.get('bg') is not None and cand.get('bg_frac', 0) >= AREA and cand['bg'][0] <= LBG and meanL <= ML:
            p, role = cand['bg'], 'bg'
        elif float(np.hypot(cand['hue'][1], cand['hue'][2])) >= CH:
            p, role = cand['hue'], 'hue'
        else:
            p, role = cand['dark'], 'dark'
        # snap：仅当图中存在 ΔE00 ≤ 2 的真实像素时才贴回
        d = np.array([LB.de00(labs[i], p) for i in range(len(labs))])
        k = int(np.argmin(d))
        if d[k] <= 2.0:
            rgb = flat[k]
        else:
            rgb = np.clip(LB.lab2rgb(p), 0, 255)
        tl = LB.rgb2lab(LB.hex2rgb(h))
        out.append({'hex': '#' + h, 'v4': ['#' + LB.rgb2hex(rgb).lstrip('#'),
                                           float(LB.de00(LB.rgb2lab(rgb), tl))],
                    'role': role})
    json.dump(out, open(os.path.join(os.path.dirname(__file__), '..', 'bench', 'bench4.json'), 'w'), indent=1)
    de = np.array([o['v4'][1] for o in out])
    print(f"mean={de.mean():.2f} med={np.median(de):.2f} hit<5={int((de<5).sum())}/19 "
          f"hit<3={int((de<3).sum())}/19 max={de.max():.2f}")
    for o in out:
        print(f"  {o['hex']} {o['v4'][0]} {o['v4'][1]:6.2f} {o['role']}")


if __name__ == '__main__':
    main()
