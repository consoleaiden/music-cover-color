/**
 * dom-smoke.js —— 用最小 DOM 桩在 node 里跑 index.html 的内联脚本，
 * 目的是抓运行时错误（拼写、空引用、逻辑分支），不验证视觉。
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const html = fs.readFileSync(path.join(__dirname, '..', 'demo', 'index.html'), 'utf8');
const m = html.match(/<script>\n([\s\S]*?)\n<\/script>/);
if (!m) throw new Error('没找到内联脚本');
const code = m[1];

function el(id) {
  const node = {
    id, style: {}, dataset: {}, classList: {
      add() {}, remove() {}, contains() { return false; }
    },
    children: [], value: '', textContent: '', innerHTML: '',
    appendChild(c) { this.children.push(c); return c; },
    append(...cs) { cs.forEach(c => this.children.push(c)); },
    addEventListener() {}, removeEventListener() {},
    getContext() {
      return {
        createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }),
        putImageData() {}, drawImage() {}, clearRect() {}
      };
    },
    onclick: null, onchange: null,
  };
  return node;
}

const nodes = {};
const document = {
  getElementById(id) { return nodes[id] || (nodes[id] = el(id)); },
  createElement(tag) { const n = el(tag); n.tagName = tag.toUpperCase(); return n; },
  addEventListener() {},
};

const ctx = {
  window: {}, document,
  performance: { now: () => Date.now() },
  atob: (s) => Buffer.from(s, 'base64').toString('binary'),
  navigator: { clipboard: { writeText() {} } },
  setTimeout, clearTimeout, console, Uint8Array, Uint8ClampedArray, Image: function () {},
  URL: { createObjectURL: () => 'blob:', revokeObjectURL() {} },
};
ctx.window = ctx;
ctx.self = ctx;

vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'demo', 'samples-data.js'), 'utf8'), ctx);
vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'js', 'theme-color.js'), 'utf8'), ctx);
vm.runInContext(code, ctx);

// 等 runBench 执行完（同步执行，setTimeout 只在滑块里用）
setTimeout(() => {
  const tbody = nodes['tbody'];
  console.log('表格行数', tbody.children.length);
  console.log('平均 ΔE00', nodes['kMean'].textContent);
  console.log('中位 ΔE00', nodes['kMed'].textContent);
  console.log('hit<5', nodes['kHit5'].innerHTML);
  console.log('hit<3', nodes['kHit3'].innerHTML);
  console.log('tip', nodes['benchTip'].textContent);
  if (tbody.children.length !== 19) { console.log('!! 行数不对'); process.exit(1); }
  process.exit(0);
}, 300);
