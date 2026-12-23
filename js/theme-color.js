/**
 * theme-color.js — 封面取色算法 v5（真源实现，浏览器 / Node 通用）
 *
 * v2 是 12 种互相独立的算法（均值/中位数/量化众数/kmeans…），v3 起收敛成一条管线：
 *
 *   1. 居中裁方，两级缩放 300→256→96（单级直接缩到 96 会丢彩色细节）
 *   2. sRGB → CIELAB，算 5×5 高斯局部标准差 sd（平整度）
 *   3. 生成 6 个候选：
 *        bg     最大平整连通区（面积占比 ≥ areaTh）的均值 —— 封面底色
 *        hue    色相直方图峰值簇（C* 加权 + 圆核平滑）—— 彩色主体
 *        med    Lab 逐通道中位数
 *        dark   最暗 20% 像素均值
 *        bright 最亮 20% 像素均值
 *        chroma 最高彩度 15% 像素均值
 *   4. 门控选择：
 *        bg 只在"整张封面确实是暗的"时采用 —— bg 面积 ≥ 30% 且 bg 自身 L* ≤ 8 且全图平均 L* ≤ 18
 *        （这条门控来自 19 张样本：纯黑封面主题色=黑，但"黑底+亮主体"的封面不能用黑）
 *        否则色相带平均彩度 ≥ 10 → hue；再否则 → dark
 *   5. 明亮封面亮度补偿（v5 新增）：
 *        hue 分支且全图平均 L* > 65 时，结果 L* 下压 0.8 × (meanL - 65)
 *        原因：亮部像素在色相带内既多又集中，均值系统性偏亮；人工挑色偏向视觉平衡的中间调
 *   6. snap：图中存在 ΔE00 ≤ 2 的真实像素才贴回该像素，否则保留计算值
 *   7. palette：六候选按 [bg, hue, med, dark, bright, chroma] 排序去重（ΔE00 > 6）
 *
 * 19 张 QQ 音乐封面基准（bench5.json）：
 *   单色   平均 ΔE00 = 5.34，中位 2.61，12/19 < 5，11/19 < 3，最大 16.45
 *   （v4 为 5.75，v3 为 9.67；留一交叉验证 5.51，参数无过拟合迹象）
 *   4 色板 min ΔE00 = 5.34，12/19 < 5
 *
 * 已知边界：
 *   - 明亮封面（meanL > 65）仍是弱项，5 张里只有 2 张 < 5
 *   - 目标色不在画面内的封面无法还原（如 #C0B153，C* 超出图中最大彩度 1.9 倍）
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ThemeColor = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // ---------- 色彩基础 ----------
  var M = [
    [0.4124564, 0.3575761, 0.1804375],
    [0.2126729, 0.7151522, 0.0721750],
    [0.0193339, 0.1191920, 0.9503041]
  ];
  var MI = [
    [3.2404542, -1.5371385, -0.4985314],
    [-0.9692660, 1.8760108, 0.0415560],
    [0.0556434, -0.2040259, 1.0572252]
  ];
  var WP = [0.95047, 1.0, 1.08883];

  function srgb2lin(c) {
    c /= 255;
    return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
  }
  function lin2srgb(c) {
    c = Math.min(1, Math.max(0, c));
    var v = c <= 0.0031308 ? c * 12.92 : 1.055 * Math.pow(c, 1 / 2.4) - 0.055;
    return Math.min(255, Math.max(0, v * 255));
  }

  /** sRGB(0..255) → [L*, a*, b*] */
  function rgbToLab(r, g, b) {
    var rl = srgb2lin(r), gl = srgb2lin(g), bl = srgb2lin(b);
    var X = (M[0][0] * rl + M[0][1] * gl + M[0][2] * bl) / WP[0];
    var Y = (M[1][0] * rl + M[1][1] * gl + M[1][2] * bl) / WP[1];
    var Z = (M[2][0] * rl + M[2][1] * gl + M[2][2] * bl) / WP[2];
    var fx = X > 0.008856451679 ? Math.cbrt(X) : (903.2962962 * X + 16) / 116;
    var fy = Y > 0.008856451679 ? Math.cbrt(Y) : (903.2962962 * Y + 16) / 116;
    var fz = Z > 0.008856451679 ? Math.cbrt(Z) : (903.2962962 * Z + 16) / 116;
    return [116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)];
  }

  /** [L*, a*, b*] → [r, g, b]（0..255，裁到 sRGB 域） */
  function labToRgb(lab) {
    var fy = (lab[0] + 16) / 116, fx = fy + lab[1] / 500, fz = fy - lab[2] / 200;
    var x3 = fx * fx * fx, y3 = fy * fy * fy, z3 = fz * fz * fz;
    var X = (x3 > 0.008856451679 ? x3 : (116 * fx - 16) / 903.2962962) * WP[0];
    var Y = (y3 > 0.008856451679 ? y3 : (116 * fy - 16) / 903.2962962) * WP[1];
    var Z = (z3 > 0.008856451679 ? z3 : (116 * fz - 16) / 903.2962962) * WP[2];
    var rl = MI[0][0] * X + MI[0][1] * Y + MI[0][2] * Z;
    var gl = MI[1][0] * X + MI[1][1] * Y + MI[1][2] * Z;
    var bl = MI[2][0] * X + MI[2][1] * Y + MI[2][2] * Z;
    return [lin2srgb(rl), lin2srgb(gl), lin2srgb(bl)];
  }

  /** CIEDE2000 色差 */
  function deltaE00(l1, l2) {
    var L1 = l1[0], a1 = l1[1], b1 = l1[2];
    var L2 = l2[0], a2 = l2[1], b2 = l2[2];
    var C1 = Math.hypot(a1, b1), C2 = Math.hypot(a2, b2);
    var Cb = (C1 + C2) / 2;
    var G = 0.5 * (1 - Math.sqrt(Math.pow(Cb, 7) / (Math.pow(Cb, 7) + 6103515625)));
    var a1p = (1 + G) * a1, a2p = (1 + G) * a2;
    var C1p = Math.hypot(a1p, b1), C2p = Math.hypot(a2p, b2);
    var h1p = Math.atan2(b1, a1p) * 180 / Math.PI; if (h1p < 0) h1p += 360;
    var h2p = Math.atan2(b2, a2p) * 180 / Math.PI; if (h2p < 0) h2p += 360;
    var dLp = L2 - L1, dCp = C2p - C1p, dhp;
    if (C1p * C2p === 0) dhp = 0;
    else {
      dhp = h2p - h1p;
      if (dhp > 180) dhp -= 360; else if (dhp < -180) dhp += 360;
    }
    var dHp = 2 * Math.sqrt(C1p * C2p) * Math.sin(dhp * Math.PI / 360);
    var Lbp = (L1 + L2) / 2, Cbp = (C1p + C2p) / 2, hbp;
    if (Math.abs(h1p - h2p) <= 180) hbp = (h1p + h2p) / 2;
    else if (h1p + h2p < 360) hbp = (h1p + h2p + 360) / 2;
    else hbp = (h1p + h2p - 360) / 2;
    var T = 1 - 0.17 * Math.cos((hbp - 30) * Math.PI / 180)
      + 0.24 * Math.cos(2 * hbp * Math.PI / 180)
      + 0.32 * Math.cos((3 * hbp + 6) * Math.PI / 180)
      - 0.20 * Math.cos((4 * hbp - 63) * Math.PI / 180);
    var dth = 30 * Math.exp(-Math.pow((hbp - 275) / 25, 2));
    var Rc = 2 * Math.sqrt(Math.pow(Cbp, 7) / (Math.pow(Cbp, 7) + 6103515625));
    var Sl = 1 + (0.015 * Math.pow(Lbp - 50, 2)) / Math.sqrt(20 + Math.pow(Lbp - 50, 2));
    var Sc = 1 + 0.045 * Cbp;
    var Sh = 1 + 0.015 * Cbp * T;
    var Rt = -Math.sin(2 * dth * Math.PI / 180) * Rc;
    return Math.sqrt(Math.pow(dLp / Sl, 2) + Math.pow(dCp / Sc, 2) + Math.pow(dHp / Sh, 2)
      + Rt * (dCp / Sc) * (dHp / Sh));
  }

  function toHex(c) {
    function h(v) {
      var s = Math.round(Math.min(255, Math.max(0, v))).toString(16).toUpperCase();
      return s.length < 2 ? '0' + s : s;
    }
    return '#' + h(c[0]) + h(c[1]) + h(c[2]);
  }
  function hexToRgb(hex) {
    hex = hex.replace('#', '');
    return [parseInt(hex.slice(0, 2), 16), parseInt(hex.slice(2, 4), 16), parseInt(hex.slice(4, 6), 16)];
  }

  // ---------- 预处理 ----------
  var SIZE = 96;

  function bilinearResize(src, w, h, size) {
    var out = new Float32Array(size * size * 3);
    var sx = w / size, sy = h / size;
    for (var y = 0; y < size; y++) {
      var fy = (y + 0.5) * sy - 0.5;
      if (fy < 0) fy = 0;
      var y0 = Math.floor(fy), y1 = Math.min(h - 1, y0 + 1), wy = fy - y0;
      for (var x = 0; x < size; x++) {
        var fx = (x + 0.5) * sx - 0.5;
        if (fx < 0) fx = 0;
        var x0 = Math.floor(fx), x1 = Math.min(w - 1, x0 + 1), wx = fx - x0;
        var i00 = (y0 * w + x0) * 4, i01 = (y0 * w + x1) * 4;
        var i10 = (y1 * w + x0) * 4, i11 = (y1 * w + x1) * 4;
        var o = (y * size + x) * 3;
        for (var c = 0; c < 3; c++) {
          out[o + c] = src[i00 + c] * (1 - wx) * (1 - wy) + src[i01 + c] * wx * (1 - wy)
            + src[i10 + c] * (1 - wx) * wy + src[i11 + c] * wx * wy;
        }
      }
    }
    return out;
  }

  /** 任意 RGBA 像素数组 → 96×96 RGB（居中裁方 → 256 → 96） */
  function normalize(data, w, h) {
    var side = Math.min(w, h);
    var ox = Math.floor((w - side) / 2), oy = Math.floor((h - side) / 2);
    var crop = new Float32Array(side * side * 4);
    for (var y = 0; y < side; y++) {
      for (var x = 0; x < side; x++) {
        var si = ((y + oy) * w + (x + ox)) * 4, di = (y * side + x) * 4;
        crop[di] = data[si]; crop[di + 1] = data[si + 1];
        crop[di + 2] = data[si + 2]; crop[di + 3] = 255;
      }
    }
    var mid = bilinearResize(crop, side, side, 256);
    var mid4 = new Float32Array(256 * 256 * 4);
    for (var i = 0, n = 256 * 256; i < n; i++) {
      mid4[i * 4] = mid[i * 3]; mid4[i * 4 + 1] = mid[i * 3 + 1]; mid4[i * 4 + 2] = mid[i * 3 + 2];
      mid4[i * 4 + 3] = 255;
    }
    return bilinearResize(mid4, 256, 256, SIZE);
  }

  // ---------- 主分析 ----------
  // snap 上限：只有图中存在 ΔE00 ≤ 2 的真实像素时才把结果贴回该像素
  var SNAP_CAP = 2.0;

  // 明亮封面亮度补偿：全图平均 L* 超过 PIVOT 时，结果亮度下压 ALPHA×(meanL-PIVOT)
  var LIFT_ALPHA = 0.8;
  var LIFT_PIVOT = 65.0;
  // 5×5 高斯核（与 Python 参考实现一致）。权重和必须按真实总和归一化：
  // 若错写成 /256，mu 与 mu² 的缩放比例不一致，方差恒等式会被破坏。
  var K5 = [
    1, 4, 7, 4, 1,
    4, 16, 26, 16, 4,
    7, 26, 41, 26, 7,
    4, 16, 26, 16, 4,
    1, 4, 7, 4, 1
  ];
  var K5SUM = 0;
  for (var ki0 = 0; ki0 < 25; ki0++) K5SUM += K5[ki0];

  function gauss5(map, w, h) {
    var out = new Float32Array(w * h);
    for (var y = 0; y < h; y++) {
      for (var x = 0; x < w; x++) {
        var s = 0, ki = 0;
        for (var ky = -2; ky <= 2; ky++) {
          var yy = y + ky;
          if (yy < 0) yy = 0; else if (yy > h - 1) yy = h - 1;
          for (var kx = -2; kx <= 2; kx++, ki++) {
            var xx = x + kx;
            if (xx < 0) xx = 0; else if (xx > w - 1) xx = w - 1;
            s += map[yy * w + xx] * K5[ki];
          }
        }
        out[y * w + x] = s / K5SUM;
      }
    }
    return out;
  }

  function meanLab(labs, idx) {
    var L = 0, A = 0, B = 0;
    for (var i = 0; i < idx.length; i++) {
      var p = labs[idx[i]];
      L += p[0]; A += p[1]; B += p[2];
    }
    var n = idx.length || 1;
    return [L / n, A / n, B / n];
  }

  function medianLab(labs) {
    var ch = [[], [], []];
    for (var i = 0; i < labs.length; i++) { ch[0].push(labs[i][0]); ch[1].push(labs[i][1]); ch[2].push(labs[i][2]); }
    var out = [];
    for (var c = 0; c < 3; c++) {
      ch[c].sort(function (a, b) { return a - b; });
      var n = ch[c].length;
      out.push(n % 2 ? ch[c][(n - 1) / 2] : (ch[c][n / 2 - 1] + ch[c][n / 2]) / 2);
    }
    return out;
  }

  /**
   * 贴回真实像素：图中与 lab 最近、且 ΔE00 ≤ cap 的像素。
   * 没有足够近的真实像素时保留计算值（避免为了"真实"把颜色拉偏）。
   * 注意：未 snap 时也要把 RGB 取整、并用取整后的 RGB 重算 Lab，
   * 否则 hex 与 lab 会对应两个不同的颜色（浮点 RGB 与它的取整值）。
   */
  function snap(lab, labs, px, cap) {
    var best = 0, bd = Infinity;
    for (var i = 0; i < labs.length; i++) {
      var d = deltaE00(labs[i], lab);
      if (d < bd) { bd = d; best = i; }
    }
    if (cap != null && bd > cap) {
      var q = labToRgb(lab);
      var r8 = Math.round(q[0]), g8 = Math.round(q[1]), b8 = Math.round(q[2]);
      return { rgb: [r8, g8, b8], lab: rgbToLab(r8, g8, b8), deltaE: 0, snapped: false };
    }
    return { rgb: [px[best * 3], px[best * 3 + 1], px[best * 3 + 2]], lab: labs[best], deltaE: bd, snapped: true };
  }

  /**
   * @param {ArrayLike<number>} px 96×96 RGB
   * @param {object} opt {stdTh, areaTh, bgLMax, imgLMax, hueChromaMin, liftAlpha, liftPivot}
   */
  function analyze(px, opt) {
    opt = opt || {};
    var stdTh = opt.stdTh != null ? opt.stdTh : 5.0;
    var areaTh = opt.areaTh != null ? opt.areaTh : 0.30;
    var bgLMax = opt.bgLMax != null ? opt.bgLMax : 8.0;
    var imgLMax = opt.imgLMax != null ? opt.imgLMax : 18.0;
    var hueCmin = opt.hueChromaMin != null ? opt.hueChromaMin : 10;
    var liftAlpha = opt.liftAlpha != null ? opt.liftAlpha : LIFT_ALPHA;
    var liftPivot = opt.liftPivot != null ? opt.liftPivot : LIFT_PIVOT;
    var W = SIZE, H = SIZE, N = W * H;

    var labs = new Array(N), L = new Float32Array(N), C = new Float32Array(N);
    for (var i = 0; i < N; i++) {
      var lb = rgbToLab(px[i * 3], px[i * 3 + 1], px[i * 3 + 2]);
      labs[i] = lb; L[i] = lb[0]; C[i] = Math.hypot(lb[1], lb[2]);
    }
    var order = new Array(N), corder = new Array(N);
    for (var o = 0; o < N; o++) { order[o] = o; corder[o] = o; }
    order.sort(function (a, b) { return L[a] - L[b]; });
    corder.sort(function (a, b) { return C[a] - C[b]; });

    // 平整度
    var mu = gauss5(L, W, H);
    var sq = new Float32Array(N);
    for (var k = 0; k < N; k++) sq[k] = L[k] * L[k];
    var mu2 = gauss5(sq, W, H);
    var sd = new Float32Array(N);
    for (var k2 = 0; k2 < N; k2++) sd[k2] = Math.sqrt(Math.max(0, mu2[k2] - mu[k2] * mu[k2]));

    var mask = new Uint8Array(N);
    for (var m = 0; m < N; m++) mask[m] = sd[m] < stdTh ? 1 : 0;
    function morph(src, erode) {
      var out = new Uint8Array(N);
      for (var y = 0; y < H; y++) {
        for (var x = 0; x < W; x++) {
          var v = erode ? 1 : 0;
          for (var dy = -1; dy <= 1 && (erode ? v : !v); dy++) {
            for (var dx = -1; dx <= 1; dx++) {
              var yy = Math.min(H - 1, Math.max(0, y + dy));
              var xx = Math.min(W - 1, Math.max(0, x + dx));
              var s = src[yy * W + xx];
              if (erode) { if (!s) { v = 0; break; } }
              else if (s) { v = 1; break; }
            }
          }
          out[y * W + x] = v;
        }
      }
      return out;
    }
    mask = morph(morph(mask, true), false);

    // 最大 4 连通区
    var seen = new Uint8Array(N), stack = new Int32Array(N);
    var bgFrac = 0, bgColor = null;
    for (var s0 = 0; s0 < N; s0++) {
      if (!mask[s0] || seen[s0]) continue;
      var top = 0; stack[top++] = s0; seen[s0] = 1;
      var members = [];
      while (top > 0) {
        var p = stack[--top];
        members.push(p);
        var py = (p / W) | 0, pxx = p % W;
        if (py > 0 && mask[p - W] && !seen[p - W]) { seen[p - W] = 1; stack[top++] = p - W; }
        if (py < H - 1 && mask[p + W] && !seen[p + W]) { seen[p + W] = 1; stack[top++] = p + W; }
        if (pxx > 0 && mask[p - 1] && !seen[p - 1]) { seen[p - 1] = 1; stack[top++] = p - 1; }
        if (pxx < W - 1 && mask[p + 1] && !seen[p + 1]) { seen[p + 1] = 1; stack[top++] = p + 1; }
      }
      var frac = members.length / N;
      if (frac > bgFrac) { bgFrac = frac; bgColor = meanLab(labs, members); }
    }

    // 色相峰值簇
    var hist = new Float64Array(72), nHue = 0;
    for (var h1 = 0; h1 < N; h1++) {
      if (L[h1] <= 8 || C[h1] <= 6) continue;
      var deg = Math.atan2(labs[h1][2], labs[h1][1]) * 180 / Math.PI;
      if (deg < 0) deg += 360;
      var bin = Math.min(71, Math.floor(deg / 5));
      hist[bin] += Math.sqrt(C[h1]);
      nHue++;
    }
    var hueColor;
    if (nHue > 20) {
      var ker = [];
      for (var t = -14; t <= 14; t++) ker.push(Math.exp(-0.5 * Math.pow(t / 5, 2)));
      var sm = new Float64Array(72), peakBin = 0;
      for (var b2 = 0; b2 < 72; b2++) {
        var acc = 0;
        for (var t2 = -14; t2 <= 14; t2++) acc += hist[((b2 + t2) % 72 + 72) % 72] * ker[t2 + 14];
        sm[b2] = acc;
        if (acc > sm[peakBin]) peakBin = b2;
      }
      var huePeak = peakBin * 5 + 2.5;
      var sel = [];
      for (var h2 = 0; h2 < N; h2++) {
        if (L[h2] <= 8 || C[h2] <= 6) continue;
        var d2 = Math.atan2(labs[h2][2], labs[h2][1]) * 180 / Math.PI;
        if (d2 < 0) d2 += 360;
        if (Math.abs(((d2 - huePeak + 540) % 360) - 180) < 22) sel.push(h2);
      }
      hueColor = sel.length ? meanLab(labs, sel) : meanLab(labs, order);
    } else {
      hueColor = meanLab(labs, order);
    }

    var q20 = Math.max(1, Math.round(N * 0.2)), q15 = Math.max(1, Math.round(N * 0.15));
    var cand = {
      bg: (bgColor && bgFrac >= areaTh) ? bgColor : null,
      hue: hueColor,
      med: medianLab(labs),
      dark: meanLab(labs, order.slice(0, q20)),
      bright: meanLab(labs, order.slice(N - q20)),
      chroma: meanLab(labs, corder.slice(N - q15))
    };

    var meta = {};
    if (opt.withMeta !== false) {
      for (var key in cand) {
        var c0 = cand[key];
        if (!c0) continue;
        var pop = 0, flat = 0;
        for (var p2 = 0; p2 < N; p2++) {
          if (deltaE00(labs[p2], c0) < 8) { pop++; flat += 1 / (1 + sd[p2]); }
        }
        meta[key] = { pop: pop / N, flat: pop ? flat / pop : 0, L: c0[0], C: Math.hypot(c0[1], c0[2]) };
      }
    }

    var pick, role;
    var meanL = 0;
    for (var k4 = 0; k4 < N; k4++) meanL += L[k4];
    meanL /= N;
    var bgOk = !!cand.bg && bgFrac >= areaTh && cand.bg[0] <= bgLMax && meanL <= imgLMax;
    if (bgOk) { pick = cand.bg; role = 'bg'; }
    else if (Math.hypot(cand.hue[1], cand.hue[2]) >= hueCmin) { pick = cand.hue; role = 'hue'; }
    else { pick = cand.dark; role = 'dark'; }

    var sn = snap(pick, labs, px, SNAP_CAP);

    // 明亮封面的亮度补偿：hue 均值在整体明亮的画面上会系统性偏亮，
    // 因为亮部像素既多又集中。按全图平均 L* 超出 pivot 的部分线性下压。
    var lift = 0;
    if (role === 'hue' && meanL > liftPivot) {
      lift = liftAlpha * (meanL - liftPivot);
      pick = [Math.max(0, pick[0] - lift), pick[1], pick[2]];
      sn = snap(pick, labs, px, SNAP_CAP);
    }

    return {
      lab: sn.lab, rgb: sn.rgb, hex: toHex(sn.rgb), role: role,
      bgFrac: bgFrac, meanL: meanL, lift: lift,
      candidates: cand, meta: meta, labs: labs, px: px
    };
  }

  /** 六候选 → 去重调色板 */
  function paletteOf(res, opt) {
    var th = (opt && opt.dedupeDE) || 6;
    var roles = ['bg', 'hue', 'med', 'dark', 'bright', 'chroma'];
    var out = [];
    for (var i = 0; i < roles.length; i++) {
      var c = res.candidates[roles[i]];
      if (!c) continue;
      var s = snap(c, res.labs, res.px, SNAP_CAP);
      var dup = false;
      for (var j = 0; j < out.length; j++) if (deltaE00(out[j].lab, s.lab) <= th) { dup = true; break; }
      if (!dup) out.push({ role: roles[i], hex: toHex(s.rgb), rgb: s.rgb, lab: s.lab });
    }
    return out;
  }

  // ---------- 对外 API ----------
  function extractFromPixels(data, w, h, opt) {
    var res = analyze(normalize(data, w, h), opt);
    res.palette = paletteOf(res, opt);
    delete res.labs; delete res.px;
    return res;
  }

  function extract(imageLike, opt) {
    var w = imageLike.naturalWidth || imageLike.videoWidth || imageLike.width;
    var h = imageLike.naturalHeight || imageLike.videoHeight || imageLike.height;
    if (!w || !h) throw new Error('图片尺寸为 0，可能还没加载完成');
    var cv = document.createElement('canvas');
    cv.width = w; cv.height = h;
    var ctx = cv.getContext('2d');
    ctx.drawImage(imageLike, 0, 0, w, h);
    var d = ctx.getImageData(0, 0, w, h).data;
    return extractFromPixels(d, w, h, opt);
  }

  return {
    SIZE: SIZE,
    rgbToLab: function (c) { return rgbToLab(c[0], c[1], c[2]); },
    labToRgb: labToRgb,
    deltaE00: deltaE00,
    toHex: toHex,
    hexToRgb: hexToRgb,
    normalize: normalize,
    analyze: analyze,
    paletteOf: paletteOf,
    extractFromPixels: extractFromPixels,
    extract: extract
  };
});
