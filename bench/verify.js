/**
 * verify.js — JS 与 Python 参考实现的逐色交叉校验
 * 输入：verify/<HEX>.json（Python 用同一 96×96 预处理结果导出的像素）
 *       bench5.json（Python v5 的结果：hex + ΔE00 + role）
 * 输出：逐条对比，要求 hex 完全一致、ΔE 偏差 < 0.05
 */
const fs = require('fs');
const path = require('path');
const TC = require('../js/theme-color.js');

const bench = JSON.parse(fs.readFileSync(path.join(__dirname, 'bench5.json'), 'utf8'));
const dir = path.join(__dirname, 'verify');
let maxDiff = 0, fails = 0, hexDiff = 0, total = 0;

console.log('target   py       js       ΔE(py)  ΔE(js)  diff   role');
for (const row of bench) {
  const hex = row.hex.replace('#', '');
  const f = path.join(dir, hex + '.json');
  if (!fs.existsSync(f)) { console.log('  缺少', f); continue; }
  const px = JSON.parse(fs.readFileSync(f, 'utf8')).px;

  const res = TC.analyze(px);
  // 亮度补偿后重新算 role（补偿不改变 role）
  const targetLab = TC.rgbToLab(TC.hexToRgb(row.hex));
  const jsDE = TC.deltaE00(TC.rgbToLab(res.rgb), targetLab);
  const pyDE = row.v5[1];
  const diff = Math.abs(jsDE - pyDE);
  maxDiff = Math.max(maxDiff, diff);
  total++;
  if (diff > 0.05) fails++;
  if (res.hex.toUpperCase() !== row.v5[0].toUpperCase()) hexDiff++;
  console.log(
    `${row.hex}  ${row.v5[0]}  ${res.hex}  ${pyDE.toFixed(2).padStart(6)}  ` +
    `${jsDE.toFixed(2).padStart(6)}  ${diff.toFixed(3).padStart(5)}  ${res.role}` +
    (diff > 0.05 || res.hex.toUpperCase() !== row.v5[0].toUpperCase() ? '  <<< 不一致' : '')
  );
}

console.log(`\n共 ${total} 条，最大偏差 ${maxDiff.toFixed(4)}，色值不一致 ${hexDiff} 条，ΔE 不一致 ${fails} 条`);
process.exit(fails || hexDiff ? 1 : 0);
