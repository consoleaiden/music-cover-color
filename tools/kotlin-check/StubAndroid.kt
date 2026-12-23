package android.graphics

/** 仅用于桌面端编译/数值校验的最小 stub，不参与 Android 构建。 */
class Bitmap(val width: Int, val height: Int) {
    fun getPixels(pixels: IntArray, offset: Int, stride: Int, x: Int, y: Int, w: Int, h: Int) {
        throw UnsupportedOperationException("stub")
    }
    fun recycle() {}
    companion object {
        fun createBitmap(source: Bitmap, x: Int, y: Int, w: Int, h: Int): Bitmap =
            throw UnsupportedOperationException("stub")
        fun createScaledBitmap(src: Bitmap, w: Int, h: Int, filter: Boolean): Bitmap =
            throw UnsupportedOperationException("stub")
    }
}

object Color {
    fun red(c: Int): Int = (c shr 16) and 0xFF
    fun green(c: Int): Int = (c shr 8) and 0xFF
    fun blue(c: Int): Int = c and 0xFF
}
