# -*- coding: utf-8 -*-
"""学习式选色：候选像素 + 13 维特征 + soft-min 损失（解析梯度）+ 留一交叉验证。"""
import numpy as np
from scipy import ndimage as ndi
from scipy.optimize import minimize
import lab as LB
from lab import de00, rgb2lab, lab2rgb, rgb2hex

S = LB.load_all()
STEP = 3
NAMES = ['L', 'C', 'share_log', 'flat', 'invgrad', 'radial', 'border',
         'Lpct', 'Cpct', 'dL_med', 'dC_mean', 'sinh', 'cosh']


def feats(s):
    lab, a = s['lab'], s['rgb']
    H, W, _ = lab.shape
    L, A, B = lab[..., 0], lab[..., 1], lab[..., 2]
    C = np.hypot(A, B)
    Hh = (np.degrees(np.arctan2(B, A)) + 360) % 360
    k = np.ones((5, 5)) / 25.0
    mu = ndi.convolve(L, k, mode='nearest')
    sd = np.sqrt(np.maximum(ndi.convolve(L * L, k, mode='nearest') - mu * mu, 0))
    gm = np.hypot(ndi.sobel(L, 1), ndi.sobel(L, 0))
    q = np.clip((a / 16.0).astype(int), 0, 15)
    key = (q[..., 0] * 16 + q[..., 1]) * 16 + q[..., 2]
    cnt = np.bincount(key.ravel(), minlength=4096).astype(float) / (H * W)
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.hypot((yy - (H - 1) / 2) / ((H - 1) / 2), (xx - (W - 1) / 2) / ((W - 1) / 2)) / 1.414
    bd = np.minimum.reduce([yy, xx, H - 1 - yy, W - 1 - xx]) / (min(H, W) * 0.5)
    Lp = (L.ravel().argsort().argsort() / (H * W - 1.0)).reshape(H, W)
    Cp = (C.ravel().argsort().argsort() / (H * W - 1.0)).reshape(H, W)
    fm = {
        'L': L / 100.0, 'C': C / 100.0,
        'share_log': np.log10(cnt[key] + 1e-4) / 4.0,
        'flat': 1.0 / (1.0 + sd), 'invgrad': 1.0 / (1.0 + gm / 10.0),
        'radial': r, 'border': np.clip(bd, 0, 1), 'Lpct': Lp, 'Cpct': Cp,
        'dL_med': np.abs(L - np.median(L)) / 100.0,
        'dC_mean': np.abs(C - C.mean()) / 100.0,
        'sinh': (np.sin(np.radians(Hh)) + 1) / 2,
        'cosh': (np.cos(np.radians(Hh)) + 1) / 2,
    }
    sl = (slice(None, None, STEP), slice(None, None, STEP))
    X = np.stack([fm[n][sl].ravel() for n in NAMES], 1)
    X = X + np.random.default_rng(0).normal(0, 1e-6, X.shape)  # 破对称
    return X, lab[sl].reshape(-1, 3)


DATA = []
for s in S:
    X, labs = feats(s)
    y = de00(labs, s['tl'])
    DATA.append((s['hex'], X, labs, y))
N = len(DATA)
F = len(NAMES)


def obj(w, idx, tau=1.5):
    tot, grad = 0.0, np.zeros(F)
    for i in idx:
        _, X, labs, y = DATA[i]
        sv = X @ w
        sv = sv - sv.max()
        e = np.exp(sv / tau)
        p = e / e.sum()
        ey = float((p * y).sum())
        tot += ey
        grad += (((p * y) @ X) - ey * (p @ X)) / tau
    m = len(idx)
    return tot / m, grad / m


def fit(idx, tau=1.5, maxiter=400):
    r = minimize(obj, np.zeros(F), args=(idx, tau), jac=True, method='L-BFGS-B',
                 options={'maxiter': maxiter, 'ftol': 1e-9, 'gtol': 1e-9})
    return r.x, r.fun


def predict(w, i):
    _, X, labs, y = DATA[i]
    j = int((X @ w).argmax())
    return j, y[j], labs[j]


def summarize(v, tag):
    v = np.array(v)
    print(f'{tag:12s} mean={v.mean():6.2f} med={np.median(v):6.2f} max={v.max():6.2f} '
          f'hit<5={int((v<5).sum()):2d}/{len(v)} hit<3={int((v<3).sum()):2d}/{len(v)}')


idx_all = list(range(N))
w_all, fl = fit(idx_all)
print('in-sample soft loss', round(fl, 4))
for n, v in zip(NAMES, w_all):
    print(f'   {n:10s} {v:+.3f}')

ins = [predict(w_all, i)[1] for i in range(N)]
summarize(ins, 'In-sample')

loo = []
print('\nLOO:')
for i in range(N):
    tr = [j for j in range(N) if j != i]
    w, _ = fit(tr)
    j, d, c = predict(w, i)
    loo.append(d)
    print(f'  {DATA[i][0]:9s} ΔE={d:6.2f}  pred={rgb2hex(c)}  true={DATA[i][0]}')
summarize(loo, 'LOO')

np.save('w_all.npy', w_all)
