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
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.math.sign

/**
 * ThemeColor —— 从封面图反算主题色（Android / Kotlin 版）
 *
 * 与 theme-color.js 一一对应：常量、运算顺序、边界处理完全一致，
 * 改动任一侧请同步另一侧，并用 samples/ 里的 6 张图回归。
 *
 * ## 为什么不能用 Palette API
 * androidx.palette 的取色逻辑是「从图里挑一个已存在的颜色」——
 * 取均值会被浅色背景拉成灰绿/灰紫，取最大占比簇只会拿到背景。
 * 本算法只从图中借「色相 H」，明度 L* 与彩度 C* 由算法重新赋值，
 * 所以输出会比原图更"正"，也能让不同图片落到同一色号。
 *
 * ## 调用
 * ```kotlin
 * val r = ThemeColor.extract(bitmap)          // 耗时约 3~8ms（96px 采样）
 * view.setBackgroundColor(r.colorInt)
 * statusBarColor = r.darken(0.15f)
 * ```
 *
 * ## 线程
 * 纯 CPU 计算，无共享状态，可在任意线程调用；建议放到
 * Dispatchers.Default，避免在主线程对大图降采样。
 */
object ThemeColor {

    // ---------------- 可调参数（已用 6 张样本标定） ----------------

    /** 采样边长。实测 24~256 结果一致 */
    var sampleSize: Int = 96

    /** 中间尺寸：两级缩放，避免 Android/浏览器单级降采样丢失彩色细节 */
    var prescaleSize: Int = 256

    /** 参与统计的明度下界（排除暗部噪点/黑边） */
    var lMin: Float = 30f

    /** 明度上界（排除纯白背景与高光，避免拉低彩度） */
    var lMax: Float = 90f

    /** 彩度下界（排除接近无彩色的像素） */
    var cMin: Float = 2f

    /** 直方图权重 = C*^cExp，弱化低彩度像素的投票 */
    var cExp: Float = 0.5f

    /** 色相直方图分箱数（每箱 5°） */
    var hueBins: Int = 72

    /** 圆核半宽（度），raised-cosine */
    var kernelDeg: Float = 45f

    /** 峰邻域半径（度），用于精确求 H* */
    var peakWinDeg: Float = 22f

    /** 输出明度（固定值，归一化的关键） */
    var targetL: Float = 74f

    /** 输出彩度 = k × 该色相下的色域上限 */
    var chromaRatio: Float = 0.82f

    // ---------------- 色彩空间常量 ----------------

    private const val LAB_EPS = 216f / 24389f      // 0.008856
    private const val LAB_KAPPA = 24389f / 27f     // 903.296
    private val WHITE = floatArrayOf(0.95047f, 1.0f, 1.08883f) // D65

    // ---------------- 结果 ----------------

    /**
     * @param hex       "#RRGGBB"
     * @param colorInt  可直接用于 setBackgroundColor / setTextColor
     * @param hue       输出色相 H*（0~360，Lab 系）
     * @param chroma    输出彩度 C*
     * @param maxChroma 该 (L*,H*) 在 sRGB 内的最大彩度
     * @param targetL   输出明度 L*
     * @param sourceHue 直方图峰值原始色相（未做邻域修正，调试用）
     */
    data class Result(
        val hex: String,
        val colorInt: Int,
        val hue: Float,
        val chroma: Float,
        val maxChroma: Float,
        val targetL: Float,
        val sourceHue: Float,
        val keptPixels: Int,
        val totalPixels: Int,
        val usedFallback: Boolean
    ) {
        val r: Int get() = (colorInt shr 16) and 0xFF
        val g: Int get() = (colorInt shr 8) and 0xFF
        val b: Int get() = colorInt and 0xFF
    }

    // ---------------- 主入口 ----------------

    /**
     * 从 Bitmap 提取主题色。
     *
     * @param bitmap 任意尺寸。内部会居中裁方后降采样，长图/宽图取中心。
     * @return 主题色结果；空图返回中性灰兜底结果（不返回 null，避免调用方判空）
     */
    fun extract(bitmap: Bitmap): Result {
        if (bitmap.width <= 0 || bitmap.height <= 0) return fallbackGray()

        val side = min(bitmap.width, bitmap.height)
        val sx = (bitmap.width - side) / 2
        val sy = (bitmap.height - side) / 2

        // 两级缩放：先到 prescaleSize，再到 sampleSize
        val prescale = Bitmap.createBitmap(bitmap, sx, sy, side, side)
            .let { if (it === bitmap) bitmap.copy(Bitmap.Config.ARGB_8888, false) else it }
            .let { bmp ->
                val mid = Bitmap.createScaledBitmap(bmp, prescaleSize, prescaleSize, true)
                if (mid !== bmp && bmp !== bitmap) bmp.recycle()
                mid
            }

        val small = if (prescaleSize == sampleSize) prescale
        else Bitmap.createScaledBitmap(prescale, sampleSize, sampleSize, true).also {
            if (it !== prescale) prescale.recycle()
        }

        val w = small.width
        val h = small.height
        val px = IntArray(w * h)
        small.getPixels(px, 0, w, 0, 0, w, h)
        if (small !== bitmap) small.recycle()

        return extractFromPixels(px, w, h)
    }

    /**
     * 从已解码的 ARGB 像素数组提取主题色（便于单元测试与 JVM 侧复用）。
     *
     * @param pixels 长度 = width*height 的 ARGB_8888 数组
     */
    fun extractFromPixels(pixels: IntArray, width: Int, height: Int): Result {
        val n = width * height
        if (n <= 0) return fallbackGray()

        val hues = FloatArray(n)
        val chrms = FloatArray(n)
        val lums = FloatArray(n)

        var totalOpaque = 0
        var kept = 0

        // 3.1 逐像素转 Lab
        for (i in 0 until n) {
            val c = pixels[i]
            if ((c ushr 24) and 0xFF < 128) continue  // 透明像素跳过
            totalOpaque++

            val r = (c shr 16) and 0xFF
            val g = (c shr 8) and 0xFF
            val b = c and 0xFF

            val lab = rgbToLab(r, g, b)
            val L = lab[0]
            val aa = lab[1]
            val bb = lab[2]
            val C = hypot(aa, bb)

            var H = Math.toDegrees(atan2(bb, aa).toDouble()).toFloat()
            if (H < 0f) H += 360f

            hues[i] = H
            chrms[i] = C
            lums[i] = L

            if (L > lMin && L < lMax && C > cMin) kept++
        }

        if (kept < 20) return fallbackGray()

        // 3.2 色相直方图，权重 C^cExp
        val NB = hueBins
        val binWidth = 360f / NB
        val hist = FloatArray(NB)
        for (i in 0 until n) {
            val c = pixels[i]
            if ((c ushr 24) and 0xFF < 128) continue
            if (!(lums[i] > lMin && lums[i] < lMax && chrms[i] > cMin)) continue
            val bin = ((hues[i] / binWidth).toInt() % NB + NB) % NB
            hist[bin] += chrms[i].pow(cExp)
        }

        // 3.3 圆核平滑（环状卷积）
        val R = max(1, (kernelDeg / binWidth).roundToInt())
        val ker = FloatArray(2 * R + 1)
        var ksum = 0f
        for (j in -R..R) {
            val cv = cos(Math.toRadians((j * binWidth).toDouble())).toFloat()
            val v = if (cv > 0f) cv * cv else 0f
            ker[j + R] = v
            ksum += v
        }
        for (j in ker.indices) ker[j] /= ksum

        val sm = FloatArray(NB)
        for (i in 0 until NB) {
            var s = 0f
            for (j in -R..R) {
                val idx = ((i + j) % NB + NB) % NB
                s += hist[idx] * ker[j + R]
            }
            sm[i] = s
        }

        // 3.4 找峰
        var peakBin = 0
        for (i in 1 until NB) if (sm[i] > sm[peakBin]) peakBin = i
        val peakHue = (peakBin + 0.5f) * binWidth

        // 3.5 峰邻域加权圆均值 → 精确 H*
        var sxv = 0.0
        var syv = 0.0
        var sw = 0.0
        var inWin = 0
        for (i in 0 until n) {
            val c = pixels[i]
            if ((c ushr 24) and 0xFF < 128) continue
            if (!(lums[i] > lMin && lums[i] < lMax && chrms[i] > cMin)) continue
            var d = abs(hues[i] - peakHue) % 360f
            if (d > 180f) d = 360f - d
            if (d > peakWinDeg) continue
            val wt = chrms[i].pow(cExp).toDouble()
            val rad = Math.toRadians(hues[i].toDouble())
            sxv += cos(rad) * wt
            syv += sin(rad) * wt
            sw += wt
            inWin++
        }

        var H = peakHue
        if (inWin >= 5 && sw > 0.0) {
            H = Math.toDegrees(atan2(syv, sxv)).toFloat()
            if (H < 0f) H += 360f
        }

        // 3.6 归一化明度与彩度
        val cmax = maxChroma(targetL, H)
        val C = chromaRatio * cmax
        val rad = Math.toRadians(H.toDouble())
        val rgb = labToRgb(targetL, (C * cos(rad)).toFloat(), (C * sin(rad)).toFloat())

        val R8 = rgb[0].roundToInt().coerceIn(0, 255)
        val G8 = rgb[1].roundToInt().coerceIn(0, 255)
        val B8 = rgb[2].roundToInt().coerceIn(0, 255)

        return Result(
            hex = toHex(R8, G8, B8),
            colorInt = Color.rgb(R8, G8, B8),
            hue = H,
            chroma = C,
            maxChroma = cmax,
            targetL = targetL,
            sourceHue = peakHue,
            keptPixels = kept,
            totalPixels = totalOpaque,
            usedFallback = false
        )
    }

    // ---------------- 色域边界 ----------------

    /**
     * 给定 (L*, H*)，二分求 sRGB 内可达到的最大彩度 Cmax。
     * 这是输出颜色"鲜艳"的来源：主题色位于色域边缘附近（C ≈ 0.82·Cmax）。
     */
    fun maxChroma(l: Float, hueDeg: Float): Float {
        val hr = Math.toRadians(hueDeg.toDouble())
        val cosH = cos(hr).toFloat()
        val sinH = sin(hr).toFloat()
        var lo = 0f
        var hi = 180f
        repeat(34) {
            val mid = (lo + hi) / 2f
            if (labToRgbOog(l, mid * cosH, mid * sinH)) hi = mid else lo = mid
        }
        return lo
    }

    // ---------------- 派生工具 ----------------

    /**
     * 生成色阶（Android 侧做容器/描边/深色模式直接用）。
     * 在 Lab 空间按明度等比插值，色相不漂移。
     */
    fun tonalPalette(
        result: Result,
        steps: IntArray = intArrayOf(95, 90, 80, 70, 60, 50, 40, 30, 20, 10)
    ): List<Pair<Int, Int>> {
        val rad = Math.toRadians(result.hue.toDouble())
        return steps.map { L ->
            val Lf = L.toFloat()
            val cmax = maxChroma(Lf, result.hue)
            val c = cmax * chromaRatio
            val rgb = labToRgb(Lf, (c * cos(rad)).toFloat(), (c * sin(rad)).toFloat())
            val r = rgb[0].roundToInt().coerceIn(0, 255)
            val g = rgb[1].roundToInt().coerceIn(0, 255)
            val b = rgb[2].roundToInt().coerceIn(0, 255)
            L to Color.rgb(r, g, b)
        }
    }

    /** 判断该主题色上应放深色还是浅色文字（WCAG 相对亮度） */
    fun prefersDarkText(colorInt: Int): Boolean {
        fun ch(v: Int): Double {
            val s = v / 255.0
            return if (s <= 0.03928) s / 12.92 else ((s + 0.055) / 1.055).pow(2.4)
        }
        val lum = 0.2126 * ch((colorInt shr 16) and 0xFF) +
            0.7152 * ch((colorInt shr 8) and 0xFF) +
            0.0722 * ch(colorInt and 0xFF)
        return lum > 0.179
    }

    // ---------------- 内部：色彩空间 ----------------

    private fun srgbToLinear(c: Int): Float {
        val v = c / 255f
        return if (v <= 0.04045f) v / 12.92f else ((v + 0.055f) / 1.055f).pow(2.4f)
    }

    private fun linearToSrgb(v: Float): Float {
        val s = if (v <= 0.0031308f) 12.92f * v
        else 1.055f * abs(v).pow(1f / 2.4f) * sign(v) - 0.055f
        return s * 255f
    }

    /** sRGB(0-255) → CIELAB（L 为 0~100，与 HSL 的 L 不同） */
    private fun rgbToLab(r: Int, g: Int, b: Int): FloatArray {
        val rl = srgbToLinear(r)
        val gl = srgbToLinear(g)
        val bl = srgbToLinear(b)

        val X = (rl * 0.4124564f + gl * 0.3575761f + bl * 0.1804375f) / WHITE[0]
        val Y = (rl * 0.2126729f + gl * 0.7151522f + bl * 0.0721750f) / WHITE[1]
        val Z = (rl * 0.0193339f + gl * 0.1191920f + bl * 0.9503041f) / WHITE[2]

        fun f(t: Float): Float = if (t > LAB_EPS) cbrt(t) else (LAB_KAPPA * t + 16f) / 116f
        val fx = f(X); val fy = f(Y); val fz = f(Z)

        return floatArrayOf(116f * fy - 16f, 500f * (fx - fy), 200f * (fy - fz))
    }

    /** CIELAB → sRGB(0-255)，越界分量先裁剪 */
    private fun labToRgb(l: Float, a: Float, b: Float): FloatArray {
        val fy = (l + 16f) / 116f
        val fx = fy + a / 500f
        val fz = fy - b / 200f

        fun finv(t: Float): Float {
            val t3 = t * t * t
            return if (t3 > LAB_EPS) t3 else (t - 16f / 116f) / 7.787f
        }

        val X = WHITE[0] * finv(fx)
        val Y = WHITE[1] * finv(fy)
        val Z = WHITE[2] * finv(fz)

        val rl = 3.2404542f * X - 1.5371385f * Y - 0.4985314f * Z
        val gl = -0.9692660f * X + 1.8760108f * Y + 0.0415560f * Z
        val bl = 0.0556434f * X - 0.2040259f * Y + 1.0572252f * Z

        return floatArrayOf(linearToSrgb(rl), linearToSrgb(gl), linearToSrgb(bl))
    }

    /** 只判越界，不做事后计算，供二分法用（避免不必要的对象分配） */
    private fun labToRgbOog(l: Float, a: Float, b: Float): Boolean {
        val fy = (l + 16f) / 116f
        val fx = fy + a / 500f
        val fz = fy - b / 200f

        fun finv(t: Float): Float {
            val t3 = t * t * t
            return if (t3 > LAB_EPS) t3 else (t - 16f / 116f) / 7.787f
        }

        val X = WHITE[0] * finv(fx)
        val Y = WHITE[1] * finv(fy)
        val Z = WHITE[2] * finv(fz)

        val r = linearToSrgb(3.2404542f * X - 1.5371385f * Y - 0.4985314f * Z)
        val g = linearToSrgb(-0.9692660f * X + 1.8760108f * Y + 0.0415560f * Z)
        val bb = linearToSrgb(0.0556434f * X - 0.2040259f * Y + 1.0572252f * Z)

        return r < -0.5f || r > 255.5f || g < -0.5f || g > 255.5f || bb < -0.5f || bb > 255.5f
    }

    private fun fallbackGray(): Result = Result(
        hex = "#808080",
        colorInt = Color.rgb(128, 128, 128),
        hue = 0f, chroma = 0f, maxChroma = 0f, targetL = 50f,
        sourceHue = 0f, keptPixels = 0, totalPixels = 0, usedFallback = true
    )

    private fun toHex(r: Int, g: Int, b: Int): String =
        "#%02X%02X%02X".format(r, g, b)
}
