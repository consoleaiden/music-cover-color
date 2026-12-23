# -*- coding: utf-8 -*-
"""无参数共识合成（纯向量版，不做 snap，速度快）。
目标：找一条"不需要拟合参数"的稳健合成规则。"""
import os, sys, itertools
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, candidates

SETS = {
    'all': ['bg', 'hue', 'med', 'mean', 'dark', 'bright', 'chroma', 'bottom', 'border', 'center', 'km'],
    'core5': ['bg', 'hue', 'med', 'mean', 'bottom'],
    'core4': ['bg', 'hue', 'med', 'bottom'],
    'core3': ['bg', 'hue', 'med'],
    'huebg': ['bg', 'hue'],
    'huebottom': ['hue', 'bottom'],
    'huemed': ['hue', 'med'],
    'six': ['bg', 'hue', 'med', 'dark', 'bright', 'chroma'],
    'huebottommed': ['hue', 'bottom', 'med'],
    'hueborder': ['hue', 'border'],
}


def medoid(vecs):
    best, bd = None, 1e18
    for v in vecs:
        s = sum(LB.de00(v, w) for w in vecs)
        if s < bd:
            bd, best = s, v
    return best


def trimmed(vecs, frac=0.25):
    med = np.median(np.array(vecs), axis=0)
    d = sorted(range(len(vecs)), key=lambda i: LB.de00(vecs[i], med))
    keep = d[:max(1, int(round(len(vecs) * (1 - frac))))]
    return np.array([vecs[i] for i in keep]).mean(0)


def main():
    data = load()
    rows = []
    for h, a in data:
        cand, labs, flat = candidates(a)
        rows.append((h, cand, LB.rgb2lab(LB.hex2rgb(h))))

    res = []

    def report(name, vals):
        v = np.array(vals, float)
        res.append((v.mean(), name, v))
        print(f'{name:24s} mean={v.mean():6.2f} med={np.median(v):6.2f} '
              f'hit<5={int((v < 5).sum()):2d}/19 hit<3={int((v < 3).sum()):2d}/19 max={v.max():6.2f}')

    for sname, keys in SETS.items():
        vals = []
        for h, cand, tl in rows:
            vs = [cand[k] for k in keys if cand.get(k) is not None]
            vals.append(float(LB.de00(np.median(np.array(vs), axis=0), tl)) if vs else 1e9)
        report(f'median[{sname}]', vals)

    for sname, keys in SETS.items():
        vals = []
        for h, cand, tl in rows:
            vs = [cand[k] for k in keys if cand.get(k) is not None]
            vals.append(float(LB.de00(medoid(vs), tl)) if vs else 1e9)
        report(f'medoid[{sname}]', vals)

    for sname, keys in SETS.items():
        for frac in (0.2, 0.3):
            vals = []
            for h, cand, tl in rows:
                vs = [cand[k] for k in keys if cand.get(k) is not None]
                vals.append(float(LB.de00(trimmed(vs, frac), tl)) if len(vs) >= 3 else 1e9)
            report(f'trim{frac}[{sname}]', vals)

    vals = []
    for h, cand, tl in rows:
        if cand.get('bg') is not None and cand.get('bg_frac', 0) >= 0.35:
            p = cand['bg']
        elif np.hypot(cand['hue'][1], cand['hue'][2]) >= 10:
            p = cand['hue']
        else:
            p = cand['dark']
        vals.append(float(LB.de00(p, tl)))
    report('v3 cascade', vals)

    res.sort(key=lambda r: r[0])
    print('\n前 6：')
    for m, name, v in res[:6]:
        print(f'  {name:24s} mean={m:.2f} hit<5={int((v < 5).sum())}/19')


if __name__ == '__main__':
    main()
