"""v4 定版验证：

1. bootstrap 置信区间（均值 ΔE00 的 95% CI）
2. 按封面类型分层准确率
3. snap 开关对比（决定默认值）
4. 误差与封面统计量的相关性（找出算法在什么条件下会失灵）
"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lab as LB
from cand4 import load, prep, candidates

AREA, LBG, ML, CH = 0.30, 8.0, 18.0, 10.0
SNAP_CAP = 2.0
rng = np.random.default_rng(20261214)


def build():
    out = []
    for h, a in load():
        cand, labs, flat = candidates(a)
        lab, L, C, sd = prep(a)
        Lf, Cf = L.ravel(), C.ravel()
        meanL = float(Lf.mean())
        if cand.get('bg') is not None and cand.get('bg_frac', 0) >= AREA \
                and cand['bg'][0] <= LBG and meanL <= ML:
            pick, role = cand['bg'], 'bg'
        elif float(np.hypot(cand['hue'][1], cand['hue'][2])) >= CH:
            pick, role = cand['hue'], 'hue'
        else:
            pick, role = cand['dark'], 'dark'
        tl = LB.rgb2lab(LB.hex2rgb(h))
        # snap
        d = np.array([LB.de00(labs[i], pick) for i in range(len(labs))])
        k = int(np.argmin(d))
        snapped = labs[k] if d[k] <= SNAP_CAP else np.array(pick, float)
        out.append(dict(
            h=h, role=role, raw=np.array(pick, float), snap=snapped, tl=tl,
            meanL=meanL, meanC=float(Cf.mean()), p95C=float(np.percentile(Cf, 95)),
            stdL=float(Lf.std()), bgfrac=float(cand.get('bg_frac', 0)),
        ))
    return out


def main():
    data = build()
    raw = np.array([LB.de00(d['raw'], d['tl']) for d in data])
    snp = np.array([LB.de00(d['snap'], d['tl']) for d in data])

    print('=== 1. snap 开关对比 ===')
    for tag, v in (('不 snap', raw), ('snap cap=2', snp)):
        print(f'  {tag:12s} mean={v.mean():5.2f} med={np.median(v):5.2f} '
              f'hit<5={int((v<5).sum()):2d}/19 hit<3={int((v<3).sum()):2d}/19 max={v.max():5.2f}')
    changed = [(data[i]['h'], raw[i], snp[i]) for i in range(len(data))
               if abs(raw[i] - snp[i]) > 1e-6]
    print(f'  被 snap 改动的样本 {len(changed)} 张：')
    for h, a, b in changed:
        print(f'    {h:9s} {a:6.2f} -> {b:6.2f}  ({b-a:+.2f})')

    print('\n=== 2. bootstrap 95% CI（10000 次重采样，snap 版）===')
    means = np.array([rng.choice(snp, size=len(snp), replace=True).mean()
                      for _ in range(10000)])
    lo, hi = np.percentile(means, [2.5, 97.5])
    print(f'  mean={snp.mean():.2f}  95% CI = [{lo:.2f}, {hi:.2f}]')
    meds = np.array([np.median(rng.choice(snp, size=len(snp), replace=True))
                     for _ in range(10000)])
    mlo, mhi = np.percentile(meds, [2.5, 97.5])
    print(f'  median={np.median(snp):.2f}  95% CI = [{mlo:.2f}, {mhi:.2f}]')

    print('\n=== 3. 按封面类型分层 ===')
    groups = {
        '极暗 (meanL<=10)': [i for i, d in enumerate(data) if d['meanL'] <= 10],
        '偏暗 (10<meanL<=30)': [i for i, d in enumerate(data) if 10 < d['meanL'] <= 30],
        '中间调 (30<meanL<=60)': [i for i, d in enumerate(data) if 30 < d['meanL'] <= 60],
        '明亮 (meanL>60)': [i for i, d in enumerate(data) if d['meanL'] > 60],
    }
    for name, idx in groups.items():
        if not idx:
            continue
        v = snp[idx]
        print(f'  {name:24s} n={len(idx):2d} mean={v.mean():5.2f} '
              f'hit<5={int((v<5).sum()):2d}/{len(idx)}')

    print('\n=== 4. 误差与封面统计量的相关性 ===')
    for key, label in (('meanL', '全图平均L*'), ('meanC', '全图平均C*'),
                       ('p95C', '彩度p95'), ('stdL', '亮度标准差'),
                       ('bgfrac', '平整区占比')):
        x = np.array([d[key] for d in data])
        r = float(np.corrcoef(x, snp)[0, 1])
        print(f'  {label:12s} r = {r:+.3f}')

    print('\n=== 5. 逐项最终结果 ===')
    print(f"{'target':9s} {'v4':9s} {'ΔE':>6s} {'role':>5s} {'meanL':>6s} {'p95C':>6s}")
    order = np.argsort(-snp)
    for i in order:
        d = data[i]
        print(f"{d['h']:9s} {'#'+LB.rgb2hex(np.clip(LB.lab2rgb(d['snap']),0,255).astype(int)).lstrip('#'):9s} "
              f"{snp[i]:6.2f} {d['role']:>5s} {d['meanL']:6.1f} {d['p95C']:6.1f}")


if __name__ == '__main__':
    main()
