# -*- coding: utf-8 -*-
"""把 19 张样本的 96×96 预处理像素内嵌成 JS，保证网页基准与 Python/JS 校验数据完全同源。

输入：samples/s01_030707.png …（文件名里带 6 位色值）
输出：demo/samples-data.js（base64，RGB 顺序，27648 字节/张）
"""
import base64, glob, json, os, re
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.normpath(os.path.join(HERE, '..', 'samples'))
OUT = os.path.normpath(os.path.join(HERE, '..', 'demo', 'samples-data.js'))
SIZE = 96


def prep(path):
    """居中裁方 → 256 → 96（两级双线性，与 verify/*.json 的导出完全一致）。"""
    a = np.asarray(Image.open(path).convert('RGB'), dtype=np.uint8)
    H, W, _ = a.shape
    side = min(H, W)
    y0, x0 = (H - side) // 2, (W - side) // 2
    a = a[y0:y0 + side, x0:x0 + side]
    a = np.asarray(Image.fromarray(a).resize((256, 256), Image.BILINEAR), dtype=np.uint8)
    a = np.asarray(Image.fromarray(a).resize((SIZE, SIZE), Image.BILINEAR), dtype=np.uint8)
    return a


items = []
for p in sorted(glob.glob(os.path.join(SAMPLES, 's*_*.png'))):
    hexv = re.search(r'([0-9A-Fa-f]{6})', os.path.basename(p)).group(1).upper()
    a = prep(p)
    items.append({'hex': hexv, 'px': base64.b64encode(a.tobytes()).decode('ascii')})

with open(OUT, 'w', encoding='utf-8') as f:
    f.write('// 自动生成：19 张样本的 96x96 预处理像素（base64，RGB 顺序，27648 字节）\n')
    f.write('// 与 tools/gen_samples.py 的 prep() 完全一致，用于网页端离线基准\n')
    f.write('window.SAMPLES = [\n')
    for it in items:
        f.write('  {hex:"%s",px:"%s"},\n' % (it['hex'], it['px']))
    f.write('];\n')

print('写出', OUT, os.path.getsize(OUT) // 1024, 'KB', len(items), '条')
