const fs = require('fs');
const src = fs.readFileSync(require('path').join(__dirname, '..', 'demo', 'samples-data.js'), 'utf8');
const re = /hex:"([0-9A-F]{6})",px:"([^"]+)"/g;
let m, n = 0, bad = 0;
while ((m = re.exec(src)) !== null) {
  n++;
  const buf = Buffer.from(m[2], 'base64');
  const py = JSON.parse(fs.readFileSync(require('path').join(__dirname, '..', 'bench', 'verify', m[1] + '.json'), 'utf8')).px;
  if (buf.length !== py.length) { console.log(m[1], '长度不符', buf.length, py.length); bad++; continue; }
  let diff = 0;
  for (let i = 0; i < buf.length; i++) if (buf[i] !== py[i]) diff++;
  if (diff) { console.log(m[1], '不一致字节', diff); bad++; }
}
console.log('条数', n, '异常', bad);
