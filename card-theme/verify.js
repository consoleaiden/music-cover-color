/**
 * verify.js — 第一套算法（卡片主题色）6 张基准复验，Node 直接运行，无第三方依赖
 *
 *   node card-theme/verify.js
 *
 * 像素来源：bench.json 中 96×96 RGBA（PIL LANCZOS 两级缩放 256→96，与原标定一致）
 */
'use strict';
const fs = require('fs');
const path = require('path');
const TC = require('./theme-color.js');

const bench = JSON.parse(fs.readFileSync(path.join(__dirname, 'bench.json'), 'utf8'));
const hexToLab = (h) => TC.rgbToLab(
  parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)
);

let des = [], hues = [], pass = 0;
console.log('file             pred      target    dE00   dHue   H*      C*/Cmax     kept%');
for (const s of bench.samples) {
  const data = Uint8ClampedArray.from(Buffer.from(s.rgba_b64, 'base64'));
  const r = TC.extractFromPixels(data, 96, 96);
  const de = TC.deltaE00(hexToLab(s.target), r.lab);
  const tLab = hexToLab(s.target);
  const tHue = ((Math.atan2(tLab[2], tLab[1]) * 180) / Math.PI + 360) % 360;
  let dh = Math.abs(r.meta.hue - tHue);
  if (dh > 180) dh = 360 - dh;
  des.push(de); hues.push(dh);
  if (de <= 6) pass++;
  console.log(
    `${s.file.padEnd(16)} ${r.hex.padEnd(9)} ${s.target.padEnd(9)} ` +
    `${de.toFixed(2).padStart(5)} ${dh.toFixed(1).padStart(6)} ` +
    `${r.meta.hue.toFixed(1).padStart(6)}  ${r.meta.chroma.toFixed(1).padStart(5)}/${r.meta.maxChroma.toFixed(1).padStart(5)} ` +
    `${(r.meta.keptRatio * 100).toFixed(0).padStart(4)}`
  );
}
const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
console.log(`\nmean dE00 = ${mean(des).toFixed(2)}  max = ${Math.max(...des).toFixed(2)}`);
console.log(`mean dHue = ${mean(hues).toFixed(1)}°  max = ${Math.max(...hues).toFixed(1)}°`);
console.log(`pass(dE<=6) = ${pass}/${des.length}`);
if (pass !== des.length) process.exitCode = 1;
