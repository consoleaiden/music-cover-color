"""生成 v5 基准：v4 门控 + 明亮封面亮度补偿 + snap。

LIFT_ALPHA=0.8, LIFT_PIVOT=65, SNAP_CAP=2.0
"""
import os, sys, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, prep, candidates

AREA, LBG, ML, CH = 0.30, 8.0, 18.0, 10.0
LIFT_ALPHA, LIFT_PIVOT = 0.8, 65.0
SNAP_CAP = 2.0


def main():
    rows = []
    for h, a in load():
        cand, labs, flat = candidates(a)
        lab, L, C, sd = prep(a)
        meanL = float(L.ravel().mean())
        if cand.get('bg') is not None and cand.get('bg_frac', 0) >= AREA \
                and cand['bg'][0] <= LBG and meanL <= ML:
            pick, role = np.array(cand['bg'], float), 'bg'
        elif float(np.hypot(cand['hue'][1], cand['hue'][2])) >= CH:
            pick, role = np.array(cand['hue'], float), 'hue'
        else:
            pick, role = np.array(cand['dark'], float), 'dark'

        lift = 0.0
        if role == 'hue' and meanL > LIFT_PIVOT:
            lift = LIFT_ALPHA * (meanL - LIFT_PIVOT)
            pick = pick.copy()
            pick[0] = max(0.0, pick[0] - lift)

        d = np.array([LB.de00(labs[i], pick) for i in range(len(labs))])
        k = int(np.argmin(d))
        out_lab = labs[k] if d[k] <= SNAP_CAP else pick
        rgb = np.clip(np.round(LB.lab2rgb(out_lab)), 0, 255).astype(int)
        tl = LB.rgb2lab(LB.hex2rgb(h))
        rows.append({'hex': '#' + h,
                     'v5': ['#' + LB.rgb2hex(rgb).lstrip('#'), float(LB.de00(LB.rgb2lab(rgb), tl))],
                     'role': role, 'meanL': round(meanL, 2), 'lift': round(lift, 2)})

    rows.sort(key=lambda r: -r['v5'][1])
    print(f"{'target':9s} {'v5':9s} {'dE':>6s} {'role':>5s} {'meanL':>6s} {'lift':>6s}")
    for r in rows:
        print(f"{r['hex']:9s} {r['v5'][0]:9s} {r['v5'][1]:6.2f} {r['role']:>5s} "
              f"{r['meanL']:6.1f} {r['lift']:6.1f}")
    v = np.array([r['v5'][1] for r in rows])
    print(f"\nv5 mean={v.mean():.2f} med={np.median(v):.2f} "
          f"hit<5={int((v<5).sum())}/19 hit<3={int((v<3).sum())}/19 max={v.max():.2f}")
    json.dump(rows, open(os.path.join(os.path.dirname(__file__), '..', 'bench', 'bench5.json'),
                         'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('written bench5.json')


if __name__ == '__main__':
    main()
