package com.example.themecolor

import android.graphics.Bitmap
import android.graphics.Color
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cbrt
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * 封面取色算法 v5（Kotlin 版，与 theme-color.js 逐函数对应）
 *
 * 管线：
 *   1. 居中裁方 → 缩到 256 → 缩到 96（两级缩放，单级会丢彩色细节）
 *   2. sRGB → CIELAB，5×5 高斯局部标准差 sd（平整度）
 *   3. 六个候选：bg / hue / med / dark / bright / chroma
 *   4. 门控：bg 仅在"整张封面确实很暗"时采用
 *      （bg 面积 ≥ 30% 且 bg 自身 L* ≤ 8 且全图平均 L* ≤ 18）；
 *      否则色相带平均彩度 ≥ 10 → hue；再否则 → dark
 *   5. 明亮封面亮度补偿：hue 分支且全图平均 L* > 65 时，结果 L* 下压 0.8×(meanL-65)
 *   6. snap：图中存在 ΔE00 ≤ 2 的真实像素才贴回该像素，否则保留计算值
 *   7. palette：六候选去重（ΔE00 > 6）
 *
 * 19 张封面基准：单色平均 ΔE00 = 5.34（中位 2.61，12/19 < 5，11/19 < 3，最大 16.45）；
 * 留一交叉验证 5.51，无过拟合迹象。
 */
object ThemeColor {

    const val SIZE = 96
    private const val WORK = 256
    private const val SNAP_CAP = 2.0

    /** 明亮封面亮度补偿：全图平均 L* 超过 PIVOT 时，结果亮度下压 ALPHA×(meanL-PIVOT) */
    private const val LIFT_ALPHA = 0.8
    private const val LIFT_PIVOT = 65.0

    private val K5 = intArrayOf(
        1, 4, 7, 4, 1,
        4, 16, 26, 16, 4,
        7, 26, 41, 26, 7,
        4, 16, 26, 16, 4,
        1, 4, 7, 4, 1
    )
    private val K5SUM = K5.sum().toDouble()   // 273，必须用真实总和归一化

    data class Swatch(val role: String, val rgb: Int, val hex: String, val lab: DoubleArray) {
        override fun equals(other: Any?) = other is Swatch && other.hex == hex && other.role == role
        override fun hashCode() = hex.hashCode() * 31 + role.hashCode()
    }

    data class Result(
        val rgb: Int,
        val hex: String,
        val lab: DoubleArray,
        val role: String,
        val bgFraction: Double,
        val palette: List<Swatch>,
        val meanL: Double = 0.0,
        val lift: Double = 0.0
    )

    // ---------------- 色彩基础 ----------------

    fun rgbToLab(r: Int, g: Int, b: Int): DoubleArray {
        val rl = srgb2lin(r); val gl = srgb2lin(g); val bl = srgb2lin(b)
        val x = (0.4124564 * rl + 0.3575761 * gl + 0.1804375 * bl) / 0.95047
        val y = (0.2126729 * rl + 0.7151522 * gl + 0.0721750 * bl) / 1.0
        val z = (0.0193339 * rl + 0.1191920 * gl + 0.9503041 * bl) / 1.08883
        val fx = if (x > 0.008856451679) cbrt(x) else (903.2962962 * x + 16) / 116
        val fy = if (y > 0.008856451679) cbrt(y) else (903.2962962 * y + 16) / 116
        val fz = if (z > 0.008856451679) cbrt(z) else (903.2962962 * z + 16) / 116
        return doubleArrayOf(116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))
    }

    fun labToRgb(lab: DoubleArray): IntArray {
        val fy = (lab[0] + 16) / 116.0
        val fx = fy + lab[1] / 500.0
        val fz = fy - lab[2] / 200.0
        val x3 = fx * fx * fx; val y3 = fy * fy * fy; val z3 = fz * fz * fz
        val x = (if (x3 > 0.008856451679) x3 else (116 * fx - 16) / 903.2962962) * 0.95047
        val y = (if (y3 > 0.008856451679) y3 else (116 * fy - 16) / 903.2962962) * 1.0
        val z = (if (z3 > 0.008856451679) z3 else (116 * fz - 16) / 903.2962962) * 1.08883
        val rl = 3.2404542 * x - 1.5371385 * y - 0.4985314 * z
        val gl = -0.9692660 * x + 1.8760108 * y + 0.0415560 * z
        val bl = 0.0556434 * x - 0.2040259 * y + 1.0572252 * z
        return intArrayOf(lin2srgb(rl), lin2srgb(gl), lin2srgb(bl))
    }

    private fun srgb2lin(c: Int): Double {
        val v = c / 255.0
        return if (v <= 0.04045) v / 12.92 else ((v + 0.055) / 1.055).pow(2.4)
    }

    private fun lin2srgb(c0: Double): Int {
        val c = min(1.0, max(0.0, c0))
        val v = if (c <= 0.0031308) c * 12.92 else 1.055 * c.pow(1 / 2.4) - 0.055
        return min(255, max(0, Math.round(v * 255.0).toInt()))
    }

    /** CIEDE2000 */
    fun deltaE00(l1: DoubleArray, l2: DoubleArray): Double =
        deltaE00(l1[0], l1[1], l1[2], l2[0], l2[1], l2[2])

    fun deltaE00(L1: Double, a1: Double, b1: Double, L2: Double, a2: Double, b2: Double): Double {
        val C1 = hypot(a1, b1); val C2 = hypot(a2, b2)
        val Cb = (C1 + C2) / 2
        val G = 0.5 * (1 - sqrt(Cb.pow(7) / (Cb.pow(7) + 6103515625.0)))
        val a1p = (1 + G) * a1; val a2p = (1 + G) * a2
        val C1p = hypot(a1p, b1); val C2p = hypot(a2p, b2)
        var h1p = Math.toDegrees(atan2(b1, a1p)); if (h1p < 0) h1p += 360.0
        var h2p = Math.toDegrees(atan2(b2, a2p)); if (h2p < 0) h2p += 360.0
        val dLp = L2 - L1
        val dCp = C2p - C1p
        var dhp = 0.0
        if (C1p * C2p != 0.0) {
            dhp = h2p - h1p
            if (dhp > 180) dhp -= 360.0 else if (dhp < -180) dhp += 360.0
        }
        val dHp = 2 * sqrt(C1p * C2p) * sin(Math.toRadians(dhp) / 2)
        val Lbp = (L1 + L2) / 2; val Cbp = (C1p + C2p) / 2
        val hbp = when {
            abs(h1p - h2p) <= 180 -> (h1p + h2p) / 2
            h1p + h2p < 360 -> (h1p + h2p + 360) / 2
            else -> (h1p + h2p - 360) / 2
        }
        val T = 1 - 0.17 * cos(Math.toRadians(hbp - 30)) + 0.24 * cos(Math.toRadians(2 * hbp)) +
            0.32 * cos(Math.toRadians(3 * hbp + 6)) - 0.20 * cos(Math.toRadians(4 * hbp - 63))
        val dth = 30 * exp(-((hbp - 275) / 25).pow(2))
        val Rc = 2 * sqrt(Cbp.pow(7) / (Cbp.pow(7) + 6103515625.0))
        val Sl = 1 + (0.015 * (Lbp - 50).pow(2)) / sqrt(20 + (Lbp - 50).pow(2))
        val Sc = 1 + 0.045 * Cbp
        val Sh = 1 + 0.015 * Cbp * T
        val Rt = -sin(Math.toRadians(2 * dth)) * Rc
        return sqrt(
            (dLp / Sl).pow(2) + (dCp / Sc).pow(2) + (dHp / Sh).pow(2) +
                Rt * (dCp / Sc) * (dHp / Sh)
        )
    }

    fun toHex(rgb: Int): String = String.format("#%06X", rgb and 0xFFFFFF)

    // ---------------- 预处理 ----------------

    /** 居中裁方 → 256 → 96，返回 96×96 的 ARGB 数组 */
    fun normalize(bitmap: Bitmap): IntArray {
        val side = min(bitmap.width, bitmap.height)
        val x0 = (bitmap.width - side) / 2
        val y0 = (bitmap.height - side) / 2
        val square = Bitmap.createBitmap(bitmap, x0, y0, side, side)
        val mid = Bitmap.createScaledBitmap(square, WORK, WORK, true)
        val small = Bitmap.createScaledBitmap(mid, SIZE, SIZE, true)
        val px = IntArray(SIZE * SIZE)
        small.getPixels(px, 0, SIZE, 0, 0, SIZE, SIZE)
        if (square !== bitmap) square.recycle()
        if (mid !== small) mid.recycle()
        small.recycle()
        return px
    }

    // ---------------- 主分析 ----------------

    private fun gauss5(map: DoubleArray, w: Int, h: Int): DoubleArray {
        val out = DoubleArray(w * h)
        for (y in 0 until h) {
            for (x in 0 until w) {
                var s = 0.0
                var ki = 0
                for (ky in -2..2) {
                    val yy = min(h - 1, max(0, y + ky))
                    for (kx in -2..2) {
                        val xx = min(w - 1, max(0, x + kx))
                        s += map[yy * w + xx] * K5[ki]
                        ki++
                    }
                }
                out[y * w + x] = s / K5SUM
            }
        }
        return out
    }

    /**
     * @param pixels 96×96 ARGB（normalize 的输出）
     * @param stdTh  平整判定阈值（L* 局部标准差）
     * @param areaTh 背景候选的最小面积占比
     * @param bgLMax 背景候选自身亮度的上限（超过则不认为是"暗底"）
     * @param imgLMax 全图平均亮度的上限
     * @param hueChromaMin 走 hue 分支所需的最低彩度
     * @param liftAlpha 明亮封面的亮度补偿系数
     * @param liftPivot 亮度补偿的起始全图平均 L*
     */
    fun analyze(
        pixels: IntArray,
        stdTh: Double = 5.0,
        areaTh: Double = 0.30,
        bgLMax: Double = 8.0,
        imgLMax: Double = 18.0,
        hueChromaMin: Double = 10.0,
        liftAlpha: Double = LIFT_ALPHA,
        liftPivot: Double = LIFT_PIVOT
    ): Result {
        val w = SIZE; val h = SIZE; val n = w * h
        val L = DoubleArray(n); val A = DoubleArray(n); val B = DoubleArray(n)
        val C = DoubleArray(n)
        for (i in 0 until n) {
            val p = pixels[i]
            val lab = rgbToLab(Color.red(p), Color.green(p), Color.blue(p))
            L[i] = lab[0]; A[i] = lab[1]; B[i] = lab[2]
            C[i] = hypot(lab[1], lab[2])
        }
        val order = (0 until n).sortedBy { L[it] }
        val corder = (0 until n).sortedBy { C[it] }

        // 平整度
        val mu = gauss5(L, w, h)
        val sq = DoubleArray(n) { L[it] * L[it] }
        val mu2 = gauss5(sq, w, h)
        val sd = DoubleArray(n) { sqrt(max(0.0, mu2[it] - mu[it] * mu[it])) }

        var mask = BooleanArray(n) { sd[it] < stdTh }
        mask = morph(morph(mask, true, w, h), false, w, h)

        // 最大 4 连通区
        val seen = BooleanArray(n)
        val stack = IntArray(n)
        var bgFrac = 0.0
        var bgL = 0.0; var bgA = 0.0; var bgB = 0.0
        var bgFound = false
        for (s0 in 0 until n) {
            if (!mask[s0] || seen[s0]) continue
            var top = 0
            stack[top++] = s0; seen[s0] = true
            var count = 0
            var sl = 0.0; var sa = 0.0; var sb = 0.0
            while (top > 0) {
                val p = stack[--top]
                count++
                sl += L[p]; sa += A[p]; sb += B[p]
                val py = p / w; val px = p % w
                if (py > 0 && mask[p - w] && !seen[p - w]) { seen[p - w] = true; stack[top++] = p - w }
                if (py < h - 1 && mask[p + w] && !seen[p + w]) { seen[p + w] = true; stack[top++] = p + w }
                if (px > 0 && mask[p - 1] && !seen[p - 1]) { seen[p - 1] = true; stack[top++] = p - 1 }
                if (px < w - 1 && mask[p + 1] && !seen[p + 1]) { seen[p + 1] = true; stack[top++] = p + 1 }
            }
            val frac = count.toDouble() / n
            if (frac > bgFrac) {
                bgFrac = frac
                bgL = sl / count; bgA = sa / count; bgB = sb / count
                bgFound = true
            }
        }

        // 色相峰值簇
        val hist = DoubleArray(72)
        var nHue = 0
        for (i in 0 until n) {
            if (L[i] <= 8 || C[i] <= 6) continue
            var deg = Math.toDegrees(atan2(B[i], A[i]))
            if (deg < 0) deg += 360.0
            val bin = min(71, (deg / 5).toInt())
            hist[bin] += sqrt(C[i])
            nHue++
        }
        val hueLab: DoubleArray
        if (nHue > 20) {
            val ker = DoubleArray(29) { exp(-0.5 * ((it - 14) / 5.0).pow(2)) }
            val sm = DoubleArray(72)
            var peakBin = 0
            for (b in 0 until 72) {
                var acc = 0.0
                for (t in -14..14) acc += hist[((b + t) % 72 + 72) % 72] * ker[t + 14]
                sm[b] = acc
                if (acc > sm[peakBin]) peakBin = b
            }
            val huePeak = peakBin * 5 + 2.5
            var sl = 0.0; var sa = 0.0; var sb = 0.0; var cnt = 0
            for (i in 0 until n) {
                if (L[i] <= 8 || C[i] <= 6) continue
                var deg = Math.toDegrees(atan2(B[i], A[i]))
                if (deg < 0) deg += 360.0
                if (abs((deg - huePeak + 540) % 360 - 180) < 22) {
                    sl += L[i]; sa += A[i]; sb += B[i]; cnt++
                }
            }
            hueLab = if (cnt > 0) doubleArrayOf(sl / cnt, sa / cnt, sb / cnt) else meanOf(L, A, B, order)
        } else {
            hueLab = meanOf(L, A, B, order)
        }

        val q20 = max(1, Math.round(n * 0.2).toInt())
        val q15 = max(1, Math.round(n * 0.15).toInt())
        val cands = LinkedHashMap<String, DoubleArray>()
        if (bgFound && bgFrac >= areaTh) cands["bg"] = doubleArrayOf(bgL, bgA, bgB)
        cands["hue"] = hueLab
        cands["med"] = doubleArrayOf(
            median(L), median(A), median(B)
        )
        cands["dark"] = meanOf(L, A, B, order.subList(0, q20))
        cands["bright"] = meanOf(L, A, B, order.subList(n - q20, n))
        cands["chroma"] = meanOf(L, A, B, corder.subList(n - q15, n))

        // 全图平均亮度
        var meanL = 0.0
        for (i in 0 until n) meanL += L[i]
        meanL /= n

        // 门控
        var pick: DoubleArray
        val role: String
        val bgLab = cands["bg"]
        if (bgLab != null && bgFrac >= areaTh && bgLab[0] <= bgLMax && meanL <= imgLMax) {
            pick = bgLab; role = "bg"
        } else if (hypot(hueLab[1], hueLab[2]) >= hueChromaMin) {
            pick = hueLab; role = "hue"
        } else {
            pick = cands["dark"]!!; role = "dark"
        }

        // 明亮封面的亮度补偿：hue 均值在整体明亮的画面上会系统性偏亮，
        // 因为亮部像素既多又集中。按全图平均 L* 超出 pivot 的部分线性下压。
        var lift = 0.0
        if (role == "hue" && meanL > liftPivot) {
            lift = liftAlpha * (meanL - liftPivot)
            pick = doubleArrayOf(maxOf(0.0, pick[0] - lift), pick[1], pick[2])
        }

        val snapped = snap(pick, L, A, B, pixels)
        val palette = ArrayList<Swatch>()
        for ((r, lab) in cands) {
            val s = snap(lab, L, A, B, pixels)
            var dup = false
            for (p in palette) if (deltaE00(p.lab, s.lab) <= 6.0) { dup = true; break }
            if (!dup) palette.add(Swatch(r, s.rgb, toHex(s.rgb), s.lab))
        }

        return Result(snapped.rgb, toHex(snapped.rgb), snapped.lab, role, bgFrac, palette, meanL, lift)
    }

    fun extract(
        bitmap: Bitmap,
        stdTh: Double = 5.0,
        areaTh: Double = 0.30,
        bgLMax: Double = 8.0,
        imgLMax: Double = 18.0,
        hueChromaMin: Double = 10.0,
        liftAlpha: Double = LIFT_ALPHA,
        liftPivot: Double = LIFT_PIVOT
    ): Result = analyze(normalize(bitmap), stdTh, areaTh, bgLMax, imgLMax,
                        hueChromaMin, liftAlpha, liftPivot)

    // ---------------- 内部工具 ----------------

    private fun morph(src: BooleanArray, erode: Boolean, w: Int, h: Int): BooleanArray {
        val out = BooleanArray(w * h)
        for (y in 0 until h) {
            for (x in 0 until w) {
                var v = erode
                loop@ for (dy in -1..1) {
                    val yy = min(h - 1, max(0, y + dy))
                    for (dx in -1..1) {
                        val xx = min(w - 1, max(0, x + dx))
                        val s = src[yy * w + xx]
                        if (erode) { if (!s) { v = false; break@loop } } else if (s) { v = true; break@loop }
                    }
                }
                out[y * w + x] = v
            }
        }
        return out
    }

    private fun meanOf(L: DoubleArray, A: DoubleArray, B: DoubleArray, idx: List<Int>): DoubleArray {
        var l = 0.0; var a = 0.0; var b = 0.0
        for (i in idx) { l += L[i]; a += A[i]; b += B[i] }
        val c = if (idx.isEmpty()) 1 else idx.size
        return doubleArrayOf(l / c, a / c, b / c)
    }

    private fun median(arr: DoubleArray): Double {
        val c = arr.clone(); c.sort()
        val n = c.size
        return if (n % 2 == 1) c[(n - 1) / 2] else (c[n / 2 - 1] + c[n / 2]) / 2
    }

    /** 贴回真实像素：仅当存在 ΔE00 ≤ SNAP_CAP 的真实像素时才贴回 */
    private fun snap(target: DoubleArray, L: DoubleArray, A: DoubleArray, B: DoubleArray, pixels: IntArray): Swatch {
        var best = 0
        var bd = Double.MAX_VALUE
        for (i in L.indices) {
            val d = deltaE00(target[0], target[1], target[2], L[i], A[i], B[i])
            if (d < bd) { bd = d; best = i }
        }
        if (bd > SNAP_CAP) {
            // 未贴回时也要用取整后的 RGB 重算 Lab，
            // 否则 hex 与 lab 会对应两个不同的颜色（浮点 RGB 与它的取整值）
            val c = labToRgb(target)
            val rgb0 = (0xFF shl 24) or (c[0] shl 16) or (c[1] shl 8) or c[2]
            return Swatch("", rgb0, toHex(rgb0), rgbToLab(c[0], c[1], c[2]))
        }
        val rgb = pixels[best] and 0xFFFFFF
        return Swatch("", rgb, toHex(rgb), doubleArrayOf(L[best], A[best], B[best]))
    }
}
