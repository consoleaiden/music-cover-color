# A. 卡片主题色（早期独立取色逻辑）

> 本目录是 [`music-cover-color`](../README.md) 中的**第一套算法**：对应 QQ 音乐推荐卡片等高饱和
> 强调色场景。第二套「封面代表色（v5）」在根目录的 `js/`、`android/`、`demo/` 下，
> 两套逻辑独立标定、不可混用，选型对比见根 README。

从封面图算出「主题色」，供 Android / Web 端做动态配色。

## 结论先说

样本里 `95A7F0` 出现了 3 次、`E5BF45` 出现 2 次，图片内容完全不同却算出同一色号 —— 这不是巧合，而是算法本身的设计：

> **只从图里借「色相 H」，明度 L\* 与彩度 C\* 由算法重新赋值。**

所以输出必然比原图更「正」，不同图片只要色相落在同一刻度就会得到同一个色号。这也解释了为什么直接用 Palette API / k-means 取主色永远出不来这种饱和度 —— 那些方法只能从图中「挑」一个已存在的颜色，而原图里根本没有 `#62C875` 这种像素（最近像素距它 ΔE00 也有 33）。

## 实测精度

6 张样本，与文件名标称色对比（CIEDE2000，ΔE00 < 2 肉眼难辨，< 5 同色系）：

| 文件 | 输出 | 期望 | ΔE00 |
|---|---|---|---|
| 62C875.webp | #4ECE5A | #62C875 | 4.83 |
| 95A7F0.jpeg | #ABB1F2 | #95A7F0 | 4.89 |
| 95A7F0.jpg | #A3B4F2 | #95A7F0 | 3.75 |
| 95A7F0.webp | #A5B3F2 | #95A7F0 | 3.86 |
| E5BF45.jpeg | #E0AF3A | #E5BF45 | 4.93 |
| E5BF45.webp | #CFB53B | #E5BF45 | 4.52 |

平均 ΔE00 = 4.46，最大 4.93，6/6 全部落在同色系。
色相误差平均 3.2°、最大 5.1°。

## 管线

```
降采样（256 → 96，居中裁方）
  → sRGB → CIELAB
  → 过滤：30 < L* < 90 且 C* > 2
  → 色相直方图（72 箱 / 5°，权重 C*^0.5）
  → raised-cosine 圆核平滑（半宽 45°）
  → 取最高峰
  → 峰邻域（±22°）内按彩度加权的圆均值  → H*
  → 固定 L* = 74
  → 二分求 (L*, H*) 在 sRGB 色域内的最大彩度 Cmax
  → C* = 0.82 × Cmax
  → Lab → sRGB
```

关键三步的作用：

1. **圆核平滑 + 取峰**：主题色应当是画面里「成片」的那个色相，不是单个高饱和噪点。直方图直接取 max 会被零散噪点带偏，卷积后取峰才稳。
2. **圆均值而非算术平均**：色相是环形的，350° 和 10° 的算术平均是 180°（完全错），圆均值才得到 0°。
3. **色域边界反推彩度**：这是「鲜艳」的来源。给定明度和色相，sRGB 能表达的彩度有上限；取上限的 82% 就得到一个既饱和又不溢出的颜色。这一步让灰扑扑的原图也能产出正色。

## 文件

| 文件 | 说明 |
|---|---|
| `theme-color.js` | 算法唯一真源，UMD 模块，浏览器 / Node 通用 |
| `ThemeColor.kt` | Android 版，与 JS 逐函数对应 |
| `index.html` | 验证台：上传图片、看过程明细、拖参数看影响 |
| `samples-data.js` | 6 张样本 96×96 内嵌 PNG，`file://` 直接打开也能跑 |
| `bench.json` | 6 张样本的 96×96 RGBA 基准输入（base64） |
| `verify.js` | Node 一键复验，期望 mean 4.46 / max 4.93 / 6/6 |
| `samples/` | 6 张样本（原图转 PNG）+ `index.json` |
| `diag.html` / `diag2.html` | 缩放与参数诊断页 |

## 本地跑

```bash
node verify.js                    # 6 张基准复验，无第三方依赖
python -m http.server 8770        # 或直接双击 index.html（样本已内嵌）
# 打开 http://127.0.0.1:8770/index.html
```

## Android 接入

```kotlin
// build.gradle 无需额外依赖，纯 Kotlin，不依赖 androidx.palette

val result = ThemeColor.extract(bitmap)         // 96px 采样约 3~8ms
imageCard.setBackgroundColor(result.colorInt)
statusBarColor = result.colorInt
titleTextColor = if (ThemeColor.prefersDarkText(result.colorInt))
    Color.BLACK else Color.WHITE

// 需要色阶（容器/描边/深色模式）
ThemeColor.tonalPalette(result).forEach { (tone, color) ->
    // tone: 95..10
}
```

线程：纯 CPU 计算、无共享状态，放 `Dispatchers.Default` 即可；不建议主线程对大图做降采样。

## 踩过的坑

1. **`img.width` 不是图像宽度**。`<img>` 一旦进 DOM，`width` 返回 CSS 布局宽度（如 168×120），而 `drawImage` 的源矩形按图像像素算。混用会裁到画面角落 —— 主页面曾因此把 `95A7F0.jpeg` 算成 ΔE00 28.33。必须用 `naturalWidth`。
2. **不要一步缩到 96**。浏览器单级高质量降采样会丢失高频区域的彩色像素占比，实测让 `62C875` 那类浅底图的 ΔE00 从 4.9 涨到 6.4。先到 256 再到 96（两级盒式滤波）才稳。
3. **色阶文字颜色别用 L\* 阈值判**。中等明度（L\*=60）的鲜艳色上白字很难读，要用 WCAG 相对亮度（阈值 0.179）。

## 调参

`CONFIG` 里 9 个参数已在验证台暴露成滑块，改任一参数会即时重算 6 张样本并显示平均 ΔE00。三个最常调的：

| 参数 | 作用 | 调大的效果 |
|---|---|---|
| `TARGET_L` | 输出明度 | 颜色更浅、更粉 |
| `CHROMA_RATIO` | 彩度系数 | 更鲜艳，>0.95 接近荧光 |
| `KERNEL_DEG` | 平滑半宽 | 更倾向取画面主导色相，弱化局部点缀色 |

若目标色号不走「色域边缘」路线（例如想保留原图的实际明暗），把 `CHROMA_RATIO` 降到 0.5 左右并放宽 `TARGET_L` 为图片实测中位明度即可，此时结果会明显偏向原图观感。
