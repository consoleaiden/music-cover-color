# -*- coding: utf-8 -*-
"""判断目标色是否真实存在于图中：计算最小 ΔE00、像素 ΔE00 分布分位。"""
import os, re, glob, math
import numpy as np
from PIL import Image

DEMO = r"C:\Users\Administrator\Desktop\demo"
if not os.path.isdir(DEMO):
    DEMO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'samples'))
FILES = sorted(glob.glob(os.path.join(DEMO, '*.webp'))) or sorted(glob.glob(os.path.join(DEMO, 's*_*.png')))
HEX_RE = re.compile(r'([0-9A-Fa-f]{6})')

M = np.array([[0.4124564, 0.3575761, 0.1804375],
              [0.2126729, 0.7151522, 0.0721750],
              [0.0193339, 0.1191920, 0.9503041]])
WP = np.array([0.95047, 1.0, 1.08883])


def srgb2lin(c):
    c = c / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def rgb2lab(rgb):  # rgb float (...,3) 0..255
    lin = srgb2lin(rgb.astype(np.float64))
    xyz = lin @ M.T / WP
    f = np.where(xyz > 0.008856451679, np.cbrt(xyz), (903.2962962 * xyz + 16) / 116.0)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], -1)


def de00(lab1, lab2):
    L1, a1, b1 = lab1[..., 0], lab1[..., 1], lab1[..., 2]
    L2, a2, b2 = lab2[..., 0], lab2[..., 1], lab2[..., 2]
    C1 = np.hypot(a1, b1); C2 = np.hypot(a2, b2)
    Cb = (C1 + C2) / 2
    G = 0.5 * (1 - np.sqrt(Cb**7 / (Cb**7 + 25.0**7)))
    a1p = (1 + G) * a1; a2p = (1 + G) * a2
    C1p = np.hypot(a1p, b1); C2p = np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360
    dLp = L2 - L1
    dCp = C2p - C1p
    dhp = h2p - h1p
    dhp = np.where(C1p * C2p == 0, 0, np.where(dhp > 180, dhp - 360, np.where(dhp < -180, dhp + 360, dhp)))
    dHp = 2 * np.sqrt(C1p * C2p) * np.sin(np.radians(dhp) / 2)
    Lbp = (L1 + L2) / 2
    Cbp = (C1p + C2p) / 2
    hsum = h1p + h2p
    hbp = np.where(np.abs(h1p - h2p) <= 180, hsum / 2,
                   np.where(hsum < 360, (hsum + 360) / 2, (hsum - 360) / 2))
    T = (1 - 0.17 * np.cos(np.radians(hbp - 30)) + 0.24 * np.cos(np.radians(2 * hbp))
         + 0.32 * np.cos(np.radians(3 * hbp + 6)) - 0.20 * np.cos(np.radians(4 * hbp - 63)))
    dth = 30 * np.exp(-(((hbp - 275) / 25) ** 2))
    Rc = 2 * np.sqrt(Cbp**7 / (Cbp**7 + 25.0**7))
    Sl = 1 + (0.015 * (Lbp - 50) ** 2) / np.sqrt(20 + (Lbp - 50) ** 2)
    Sc = 1 + 0.045 * Cbp
    Sh = 1 + 0.015 * Cbp * T
    Rt = -np.sin(np.radians(2 * dth)) * Rc
    return np.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2
                   + Rt * (dCp / Sc) * (dHp / Sh))


def hex2rgb(h):
    h = h.lstrip('#')
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], float)


print(f"{'hex':9s} {'minDE00':>8s} {'p1':>6s} {'p5':>6s} {'p50':>6s} {'L*':>6s} {'C*':>6s} {'h':>6s}")
for p in FILES:/n    h = '#' + HEX_RE.search(os.path.basename(p)).group(1).upper()
    im = Image.open(p).convert('RGB')
    a = np.asarray(im)
    lab = rgb2lab(a.reshape(-1, 3))
    tl = rgb2lab(hex2rgb(h))
    d = de00(lab, tl)
    L, aa, bb = tl
    print(f"{h:9s} {d.min():8.2f} {np.percentile(d,1):6.2f} {np.percentile(d,5):6.2f} "
          f"{np.median(d):6.2f} {L:6.1f} {math.hypot(aa,bb):6.1f} {math.degrees(math.atan2(bb,aa))%360:6.1f}")
