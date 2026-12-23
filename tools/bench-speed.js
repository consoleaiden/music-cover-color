const fs = require('fs');
const TC = require('../js/theme-color.js');
const src = fs.readFileSync(require('path').join(__dirname,'..','demo','samples-data.js'), 'utf8');
const re = /hex:"([0-9A-F]{6})",px:"([^"]+)"/g;
const list = [];
let m;
while ((m = re.exec(src)) !== null) list.push({ hex: m[1], b64: m[2] });

function bytes(b64) {
  const bin = Buffer.from(b64, 'base64');
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin[i];
  return out;
}

const t0 = Date.now();
for (const s of list) {
  const res = TC.analyze(bytes(s.b64), { withMeta: false });
  res.palette = TC.paletteOf(res, {});
}
console.log('主 realm 纯算法', Date.now() - t0, 'ms /', list.length, '张');
