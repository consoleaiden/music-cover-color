const fs = require('fs');
const path = require('path');
const TC = require('../js/theme-color.js');

// 端到端：原始 300×300 RGBA → JS normalize → 与 Python prep 的 96×96 结果对比
const cases = ['030707', '060A0D', '060D14'];
let worst = 0;
for (const h of cases) {
  const rgba = new Uint8Array(fs.readFileSync(path.join(__dirname, h + '.rgba')));
  const js = TC.normalize(rgba, 300, 300);
  const py = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'bench', 'verify', h + '.json'), 'utf8')).px;
  let sum = 0, max = 0;
  for (let i = 0; i < js.length; i++) {
    const d = Math.abs(js[i] - py[i]);
    sum += d;
    if (d > max) max = d;
  }
  const res = TC.analyze(js, { withMeta: false });
  const ref = TC.analyze(py, { withMeta: false });
  console.log(`${h}  平均偏差 ${(sum / js.length).toFixed(2)}  最大 ${max.toFixed(0)}  ` +
    `JS=${res.hex}  PY=${ref.hex}  ΔE=${TC.deltaE00(res.lab, ref.lab).toFixed(2)}`);
  worst = Math.max(worst, TC.deltaE00(res.lab, ref.lab));
}
console.log('最大取色偏差 ΔE00 =', worst.toFixed(2));
