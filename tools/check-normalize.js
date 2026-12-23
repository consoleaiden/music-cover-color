const fs = require('fs');
const path = require('path');
const TC = require('../js/theme-color.js');

// 96×96 RGB → RGBA → normalize（居中裁方 96→96、缩 256、再缩 96）应当近似恒等
const d = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'bench', 'verify', '9354E8.json'), 'utf8'));
const px = d.px;
const rgba = new Uint8Array(96 * 96 * 4);
for (let i = 0; i < 96 * 96; i++) {
  rgba[i * 4] = px[i * 3];
  rgba[i * 4 + 1] = px[i * 3 + 1];
  rgba[i * 4 + 2] = px[i * 3 + 2];
  rgba[i * 4 + 3] = 255;
}
const out = TC.normalize(rgba, 96, 96);
let sum = 0, max = 0;
for (let i = 0; i < out.length; i++) {
  const diff = Math.abs(out[i] - px[i]);
  sum += diff;
  if (diff > max) max = diff;
}
console.log('normalize 恒等测试：平均偏差', (sum / out.length).toFixed(2), '最大', max.toFixed(1));

// 再验一次：把结果喂回 analyze，颜色应基本不变
const res = TC.analyze(out, { withMeta: false });
console.log('normalize 后取色', res.hex, '（原图取色 #915AE5）');
