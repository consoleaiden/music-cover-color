/**
 * theme-color.js —— 从封面图反算「主题色」
 *
 * 本文件是算法的唯一真源（Single Source of Truth）。
 * 结构与 ThemeColor.kt 一一对应，函数名、常量、运算顺序完全一致，
 * 移植时请逐函数对照，不要改动常量。
 *
 * 设计要点（为什么不是「平均色 / 主色 k-means」）：
 *   1. 直接用像素均值，结果是被大面积浅色背景拉白的灰绿/灰紫，永远出不来 #62C875 这种饱和度。
 *   2. 用 k-means 取占比最大的簇，同上，只会拿到背景色。
 *   3. 真实产物（QQ音乐推荐卡片）的做法是：只从图里借「色相 H」，
 *      明度 L* 与彩度 C* 由算法重新赋值到「高饱和、中等明度」的区间。
 *      这就是为什么同一张图能算出比原图更「正」的颜色，
 *      也是为什么完全不同的图片可以得到同一个色号（色相落在同一刻度、其余被归一化）。
 *
 * 管线：
 *   降采样 → sRGB→Lab → 彩度加权色相直方图 → 圆核平滑找峰 → 峰邻域加权圆均值得到 H*
 *   → 固定 L* → 二分求该 (L*,H*) 在 sRGB 色域内的最大彩度 Cmax → C* = k·Cmax → Lab→sRGB
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ThemeColor = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  /* ------------------------------------------------------------------ *
   * 0. 可调参数（已用 6 张样本标定，改动前请重跑 verify）
   * ------------------------------------------------------------------ */
  const CONFIG = {
    SAMPLE_SIZE: 96,   // 降采样边长；实测 24~256 结果一致
    PRESCALE_SIZE: 256,// 中间尺寸：两级缩放，避免浏览器单级降采样丢失彩色细节
    L_MIN: 30.0,       // 参与统计的明度下界（排除暗部噪点/黑边）
    L_MAX: 90.0,       // 明度上界（排除纯白背景与高光，避免拉低彩度）
    C_MIN: 2.0,        // 彩度下界（排除接近无彩色的像素）
    C_EXP: 0.5,        // 直方图权重 = C*^C_EXP，弱化低彩度像素的投票
    HUE_BINS: 72,      // 色相直方图分箱数（每箱 5°）
    KERNEL_DEG: 45.0,  // 圆核半宽，raised-cosine
    PEAK_WIN_DEG: 22.0,// 峰邻域半径，用于精确求 H*
    TARGET_L: 74.0,    // 输出明度（固定值，这是「归一化」的关键）
    CHROMA_RATIO: 0.82 // 输出彩度 = k · 该色相下的色域上限
  };

  /* ------------------------------------------------------------------ *
   * 1. 色彩空间
   * ------------------------------------------------------------------ */

  /** sRGB 分量 [0,255] → 线性光 [0,1] */
  function srgbToLinear(c) {
    const v = c / 255;
    return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
  }

  /** 线性光 [0,1] → sRGB [0,255]（不裁剪） */
  function linearToSrgb(v) {
    const s = v <= 0.0031308 ? 12.92 * v : 1.055 * Math.pow(Math.abs(v), 1 / 2.4) * Math.sign(v) - 0.055;
    return s * 255;
  }

  const LAB_EPS = 216 / 24389;   // 0.008856
  const LAB_KAPPA = 24389 / 27;  // 903.296
  const WHITE = [0.95047, 1.0, 1.08883]; // D65 2°

  /**
   * sRGB(0-255) → CIELAB
   * 注意：Lab 的 L 是 0~100，与 HSL 的 L(0~1) 不是一回事。
   */
  function rgbToLab(r, g, b) {
    const rl = srgbToLinear(r), gl = srgbToLinear(g), bl = srgbToLinear(b);
    let X = (rl * 0.4124564 + gl * 0.3575761 + bl * 0.1804375) / WHITE[0];
    let Y = (rl * 0.2126729 + gl * 0.7151522 + bl * 0.0721750) / WHITE[1];
    let Z = (rl * 0.0193339 + gl * 0.1191920 + bl * 0.9503041) / WHITE[2];
    const f = (t) => (t > LAB_EPS ? Math.cbrt(t) : (LAB_KAPPA * t + 16) / 116);
    const fx = f(X), fy = f(Y), fz = f(Z);
    return [116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)];
  }

  /** CIELAB → sRGB(0-255)，返回是否越界（用于求色域边界） */
  function labToRgb(L, a, b) {
    const fy = (L + 16) / 116;
    const fx = fy + a / 500;
    const fz = fy - b / 200;
    const finv = (t) => {
      const t3 = t * t * t;
      return t3 > LAB_EPS ? t3 : (t - 16 / 116) / 7.787;
    };
    const X = WHITE[0] * finv(fx);
    const Y = WHITE[1] * finv(fy);
    const Z = WHITE[2] * finv(fz);

    const rl = 3.2404542 * X - 1.5371385 * Y - 0.4985314 * Z;
    const gl = -0.9692660 * X + 1.8760108 * Y + 0.0415560 * Z;
    const bl = 0.0556434 * X - 0.2040259 * Y + 1.0572252 * Z;

    const r = linearToSrgb(rl), g = linearToSrgb(gl), bb = linearToSrgb(bl);
    const outOfGamut = r < -0.5 || r > 255.5 || g < -0.5 || g > 255.5 || bb < -0.5 || bb > 255.5;
    return [[clamp(r, 0, 255), clamp(g, 0, 255), clamp(bb, 0, 255)], outOfGamut];
  }

  function clamp(v, lo, hi) { return v < lo ? lo : v > hi ? hi : v; }

  /** sRGB → HSL，仅用于展示与 CSS 输出（算法内部不用 HSL） */
  function rgbToHsl(r, g, b) {
    const rn = r / 255, gn = g / 255, bn = b / 255;
    const mx = Math.max(rn, gn, bn), mn = Math.min(rn, gn, bn);
    const l = (mx + mn) / 2;
    const d = mx - mn;
    if (d < 1e-9) return [0, 0, l];
    const s = l > 0.5 ? d / (2 - mx - mn) : d / (mx + mn);
    let h;
    if (mx === rn) h = ((gn - bn) / d) % 6;
    else if (mx === gn) h = (bn - rn) / d + 2;
    else h = (rn - gn) / d + 4;
    h *= 60;
    if (h < 0) h += 360;
    return [h, s, l];
  }

  /** HSV（给 Android 端做状态栏/图标判色更常用） */
  function rgbToHsv(r, g, b) {
    const rn = r / 255, gn = g / 255, bn = b / 255;
    const mx = Math.max(rn, gn, bn), mn = Math.min(rn, gn, bn);
    const d = mx - mn;
    if (d < 1e-9) return [0, 0, mx];
    let h;
    if (mx === rn) h = ((gn - bn) / d) % 6;
    else if (mx === gn) h = (bn - rn) / d + 2;
    else h = (rn - gn) / d + 4;
    h *= 60;
    if (h < 0) h += 360;
    return [h, mx === 0 ? 0 : d / mx, mx];
  }

  /* ------------------------------------------------------------------ *
   * 2. 色域边界：给定 (L*, H*)，求 sRGB 内可达到的最大彩度 Cmax
   *    这决定了输出颜色的「鲜艳程度」；主题色之所以看起来"正"，
   *    就是因为它位于色域边缘附近（C ≈ 0.8·Cmax），而不是图里的低彩度值。
   * ------------------------------------------------------------------ */
  function maxChroma(L, hueDeg) {
    const hr = (hueDeg * Math.PI) / 180;
    const cosH = Math.cos(hr), sinH = Math.sin(hr);
    let lo = 0, hi = 180;
    for (let i = 0; i < 34; i++) {
      const mid = (lo + hi) / 2;
      const [, oog] = labToRgb(L, mid * cosH, mid * sinH);
      if (oog) hi = mid; else lo = mid;
    }
    return lo;
  }

  /* ------------------------------------------------------------------ *
   * 3. 核心：从像素数组求主题色
   * ------------------------------------------------------------------ */

  /**
   * @param {Uint8ClampedArray} data RGBA 像素，长度 = w*h*4
   * @param {number} w
   * @param {number} h
   * @returns {object} 主题色结果
   */
  function extractFromPixels(data, w, h, cfgOverride) {
    const cfg = Object.assign({}, CONFIG, cfgOverride || {});
    const n = w * h;

    // --- 3.1 建 Lab 与权重 ---
    const hues = new Float64Array(n);
    const chrm = new Float64Array(n);
    const lums = new Float64Array(n);
    let kept = 0, totalOpaque = 0;

    for (let i = 0; i < n; i++) {
      const o = i * 4;
      if (data[o + 3] < 128) continue; // 透明像素不参与
      totalOpaque++;
      const lab = rgbToLab(data[o], data[o + 1], data[o + 2]);
      const L = lab[0], a = lab[1], b = lab[2];
      const C = Math.sqrt(a * a + b * b);
      let H = (Math.atan2(b, a) * 180) / Math.PI;
      if (H < 0) H += 360;
      hues[i] = H; chrm[i] = C; lums[i] = L;
      if (L > cfg.L_MIN && L < cfg.L_MAX && C > cfg.C_MIN) kept++;
    }
    if (kept < 20) return fallback(data, w, h, cfg);

    // --- 3.2 色相直方图（权重 C^0.5） ---
    const NB = cfg.HUE_BINS;
    const BIN = 360 / NB;
    const hist = new Float64Array(NB);
    for (let i = 0; i < n; i++) {
      if (data[i * 4 + 3] < 128) continue;
      if (!(lums[i] > cfg.L_MIN && lums[i] < cfg.L_MAX && chrm[i] > cfg.C_MIN)) continue;
      const bin = Math.floor(hues[i] / BIN) % NB;
      hist[bin] += Math.pow(chrm[i], cfg.C_EXP);
    }

    // --- 3.3 圆核平滑（raised-cosine，环状卷积） ---
    const R = Math.max(1, Math.round(cfg.KERNEL_DEG / BIN));
    const ker = new Float64Array(2 * R + 1);
    let ksum = 0;
    for (let j = -R; j <= R; j++) {
      const c = Math.cos(((j * BIN) * Math.PI) / 180);
      const v = c > 0 ? c * c : 0;
      ker[j + R] = v; ksum += v;
    }
    for (let j = 0; j < ker.length; j++) ker[j] /= ksum;

    const sm = new Float64Array(NB);
    for (let i = 0; i < NB; i++) {
      let s = 0;
      for (let j = -R; j <= R; j++) {
        const idx = ((i + j) % NB + NB) % NB;
        s += hist[idx] * ker[j + R];
      }
      sm[i] = s;
    }

    // --- 3.4 找峰 ---
    let peakBin = 0;
    for (let i = 1; i < NB; i++) if (sm[i] > sm[peakBin]) peakBin = i;
    const peakHue = (peakBin + 0.5) * BIN;

    // --- 3.5 峰邻域加权圆均值 → 精确 H* ---
    let sx = 0, sy = 0, sw = 0, inWin = 0;
    for (let i = 0; i < n; i++) {
      if (data[i * 4 + 3] < 128) continue;
      if (!(lums[i] > cfg.L_MIN && lums[i] < cfg.L_MAX && chrm[i] > cfg.C_MIN)) continue;
      let d = Math.abs(hues[i] - peakHue) % 360;
      if (d > 180) d = 360 - d;
      if (d > cfg.PEAK_WIN_DEG) continue;
      const wt = Math.pow(chrm[i], cfg.C_EXP);
      const rad = (hues[i] * Math.PI) / 180;
      sx += Math.cos(rad) * wt;
      sy += Math.sin(rad) * wt;
      sw += wt; inWin++;
    }
    let H = peakHue;
    if (inWin >= 5 && sw > 0) {
      H = (Math.atan2(sy, sx) * 180) / Math.PI;
      if (H < 0) H += 360;
    }

    // --- 3.6 归一化明度与彩度 ---
    const Cmax = maxChroma(cfg.TARGET_L, H);
    const C = cfg.CHROMA_RATIO * Cmax;
    const rad = (H * Math.PI) / 180;
    const [rgb] = labToRgb(cfg.TARGET_L, C * Math.cos(rad), C * Math.sin(rad));

    const R8 = Math.round(rgb[0]), G8 = Math.round(rgb[1]), B8 = Math.round(rgb[2]);
    return buildResult(R8, G8, B8, {
      hue: H, chroma: C, maxChroma: Cmax, peakHue, peakBin,
      targetL: cfg.TARGET_L, kept, totalOpaque,
      keptRatio: kept / Math.max(1, totalOpaque),
      usedFallback: false, cfg
    });
  }

  /** 彩度几乎为零（纯灰图/纯黑白图）时的兜底：取中位明度做无彩色 */
  function fallback(data, w, h, cfg) {
    const n = w * h;
    const ls = [];
    for (let i = 0; i < n; i++) {
      if (data[i * 4 + 3] < 128) continue;
      const lab = rgbToLab(data[i * 4], data[i * 4 + 1], data[i * 4 + 2]);
      ls.push(lab[0]);
    }
    ls.sort((a, b) => a - b);
    const L = ls.length ? ls[Math.floor(ls.length / 2)] : cfg.TARGET_L;
    const [rgb] = labToRgb(L, 0, 0);
    return buildResult(Math.round(rgb[0]), Math.round(rgb[1]), Math.round(rgb[2]), {
      hue: 0, chroma: 0, maxChroma: 0, peakHue: 0, peakBin: 0,
      targetL: L, kept: 0, totalOpaque: ls.length, keptRatio: 0,
      usedFallback: true, cfg
    });
  }

  function buildResult(r, g, b, meta) {
    const hex = toHex(r, g, b);
    const lab = rgbToLab(r, g, b);
    const hsl = rgbToHsl(r, g, b);
    const hsv = rgbToHsv(r, g, b);
    return {
      hex, r, g, b,
      lab,
      hsl: { h: hsl[0], s: hsl[1], l: hsl[2] },
      hsv: { h: hsv[0], s: hsv[1], v: hsv[2] },
      meta
    };
  }

  function toHex(r, g, b) {
    return '#' + [r, g, b].map((v) => clamp(Math.round(v), 0, 255).toString(16).padStart(2, '0')).join('').toUpperCase();
  }

  /* ------------------------------------------------------------------ *
   * 4. 浏览器适配层
   * ------------------------------------------------------------------ */

  /**
   * 把 <img>/<canvas>/<video> 居中裁方后降采样，返回 ImageData
   *
   * 两个必须注意的点（都踩过）：
   * 1) 必须用 naturalWidth/naturalHeight。一旦 <img> 进入 DOM，img.width/height
   *    返回的是 CSS 布局尺寸（如 168×120），与 drawImage 的源矩形像素坐标不是同一尺度，
   *    混用会裁到画面角落，取色整体偏色。
   * 2) 不要一步缩到 96。浏览器单次高质量的降采样对细节丰富的图（如浅底高频纹理）
   *    会丢失彩色像素占比，实测让 #62C875 那类图的 ΔE 从 4.9 涨到 6.4。
   *    先缩到中间尺寸 256 再缩到目标尺寸，相当于两级盒式滤波，结果稳定。
   */
  function sampleImage(source, size) {
    const S = size || CONFIG.SAMPLE_SIZE;
    const sw = source.naturalWidth || source.videoWidth || source.width;
    const sh = source.naturalHeight || source.videoHeight || source.height;
    const side = Math.min(sw, sh);
    const sx = (sw - side) / 2, sy = (sh - side) / 2;

    const MID = Math.max(S, CONFIG.PRESCALE_SIZE);
    const mid = document.createElement('canvas');
    mid.width = MID; mid.height = MID;
    const mc = mid.getContext('2d', { willReadFrequently: true });
    mc.imageSmoothingEnabled = true;
    mc.imageSmoothingQuality = 'high';
    mc.drawImage(source, sx, sy, side, side, 0, 0, MID, MID);

    if (MID === S) return mc.getImageData(0, 0, S, S);

    const cv = document.createElement('canvas');
    cv.width = S; cv.height = S;
    const ctx = cv.getContext('2d', { willReadFrequently: true });
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(mid, 0, 0, S, S);
    return ctx.getImageData(0, 0, S, S);
  }

  /** 一行调用：图片 → 主题色 */
  function extractFromImage(source, size) {
    const imgData = sampleImage(source, size);
    return extractFromPixels(imgData.data, imgData.width, imgData.height);
  }

  /* ------------------------------------------------------------------ *
   * 5. 派生色阶（Android 侧做容器/描边/暗色模式时直接用）
   *    在 Lab 空间按明度等比插值，保证色相不漂移。
   * ------------------------------------------------------------------ */
  function tonalPalette(result, steps) {
    const STEPS = steps || [95, 90, 80, 70, 60, 50, 40, 30, 20, 10];
    const { meta } = result;
    const rad = (meta.hue * Math.PI) / 180;
    return STEPS.map((L) => {
      const Cmax = maxChroma(L, meta.hue);
      const C = Cmax * CONFIG.CHROMA_RATIO;
      const [rgb] = labToRgb(L, C * Math.cos(rad), C * Math.sin(rad));
      const r = Math.round(rgb[0]), g = Math.round(rgb[1]), b = Math.round(rgb[2]);
      // 用 WCAG 相对亮度判断该放深色字还是浅色字（仅按 L* 阈值会误判中等明度色）
      return { tone: L, hex: toHex(r, g, b), r, g, b, onLight: prefersDarkText(r, g, b) };
    });
  }

  /** 该颜色上是否应放深色文字（WCAG 相对亮度 > 0.179） */
  function prefersDarkText(r, g, b) {
    const f = (v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    };
    const lum = 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
    return lum > 0.179;
  }

  /* ------------------------------------------------------------------ *
   * 6. 色差（CIEDE2000）——用于和已知色号对比验收
   * ------------------------------------------------------------------ */
  function deltaE00(lab1, lab2) {
    const [L1, a1, b1] = lab1, [L2, a2, b2] = lab2;
    const C1 = Math.hypot(a1, b1), C2 = Math.hypot(a2, b2);
    const Cbar7 = Math.pow((C1 + C2) / 2, 7);
    const G = 0.5 * (1 - Math.sqrt(Cbar7 / (Cbar7 + Math.pow(25, 7))));
    const a1p = (1 + G) * a1, a2p = (1 + G) * a2;
    const C1p = Math.hypot(a1p, b1), C2p = Math.hypot(a2p, b2);
    const h1p = deg(atan2deg(b1, a1p)), h2p = deg(atan2deg(b2, a2p));
    const dLp = L2 - L1, dCp = C2p - C1p;
    let dhp = 0;
    if (C1p * C2p !== 0) {
      dhp = h2p - h1p;
      if (dhp > 180) dhp -= 360; else if (dhp < -180) dhp += 360;
    }
    const dHp = 2 * Math.sqrt(C1p * C2p) * Math.sin((dhp * Math.PI) / 360);
    const Lbar = (L1 + L2) / 2, Cbarp = (C1p + C2p) / 2;
    let hbar;
    if (C1p * C2p === 0) hbar = h1p + h2p;
    else if (Math.abs(h1p - h2p) <= 180) hbar = (h1p + h2p) / 2;
    else if (h1p + h2p < 360) hbar = (h1p + h2p + 360) / 2;
    else hbar = (h1p + h2p - 360) / 2;
    const T = 1 - 0.17 * Math.cos(((hbar - 30) * Math.PI) / 180)
      + 0.24 * Math.cos((2 * hbar * Math.PI) / 180)
      + 0.32 * Math.cos((3 * hbar + 6) * Math.PI / 180)
      - 0.20 * Math.cos((4 * hbar - 63) * Math.PI / 180);
    const dTheta = 30 * Math.exp(-Math.pow((hbar - 275) / 25, 2));
    const Cbarp7 = Math.pow(Cbarp, 7);
    const Rc = 2 * Math.sqrt(Cbarp7 / (Cbarp7 + Math.pow(25, 7)));
    const Sl = 1 + (0.015 * Math.pow(Lbar - 50, 2)) / Math.sqrt(20 + Math.pow(Lbar - 50, 2));
    const Sc = 1 + 0.045 * Cbarp;
    const Sh = 1 + 0.015 * Cbarp * T;
    const Rt = -Math.sin((2 * dTheta * Math.PI) / 180) * Rc;
    return Math.sqrt(
      Math.pow(dLp / Sl, 2) + Math.pow(dCp / Sc, 2) + Math.pow(dHp / Sh, 2)
      + Rt * (dCp / Sc) * (dHp / Sh)
    );
  }
  function atan2deg(y, x) { return (Math.atan2(y, x) * 180) / Math.PI; }
  function deg(d) { return ((d % 360) + 360) % 360; }

  return {
    CONFIG,
    rgbToLab, labToRgb, rgbToHsl, rgbToHsv,
    maxChroma,
    extractFromPixels, extractFromImage, sampleImage,
    tonalPalette, deltaE00, toHex
  };
});
