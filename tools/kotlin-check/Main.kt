import com.example.themecolor.ThemeColor
import java.io.File

/**
 * 桌面数值校验：读入 Python 侧导出的 96×96 RGB 字节，跑 analyze，打印 hex。
 * 与 verify.js / bench3.json 对比即可确认 Kotlin 与 JS/Python 逐色一致。
 */
fun main(args: Array<String>) {
    val dir = File(args.getOrElse(0) { "data" })
    val files = dir.listFiles { f -> f.extension == "bin" }?.sortedBy { it.name } ?: return
    for (f in files) {
        val bytes = f.readBytes()
        if (bytes.size != ThemeColor.SIZE * ThemeColor.SIZE * 3) {
            println("${f.name} 尺寸不符 ${bytes.size}")
            continue
        }
        val px = IntArray(ThemeColor.SIZE * ThemeColor.SIZE)
        for (i in px.indices) {
            val r = bytes[i * 3].toInt() and 0xFF
            val g = bytes[i * 3 + 1].toInt() and 0xFF
            val b = bytes[i * 3 + 2].toInt() and 0xFF
            px[i] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
        }
        val t0 = System.nanoTime()
        val r = ThemeColor.analyze(px)
        val ms = (System.nanoTime() - t0) / 1_000_000
        val pal = r.palette.joinToString(" ") { it.hex }
        println("${f.nameWithoutExtension} ${r.hex} role=${r.role} bg=${"%.3f".format(r.bgFraction)} ${ms}ms | $pal")
    }
}
