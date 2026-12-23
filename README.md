# music-cover-color

> 音乐 App 封面图取色工具：从专辑封面算出一个「能代表这张图」的主题色与调色板，
> 用于卡片背景、强调色、按钮/进度条配色等场景。
>
> 提供 **JavaScript**（浏览器 / Node 通用）与 **Kotlin**（Android，无第三方依赖）两套
> 逐函数对应的实现，并附带 19 张真实音乐封面的基准数据与一个零依赖的离线工作台。

A cover-image theme color extractor for music apps. One pipeline, two ports (JS + Kotlin),
calibrated and verified against 19 real album covers.

---

## 特性

- **一条管线，两个端**：`js/theme-color.js` 是算法真源，`android/ThemeColor.kt` 与它逐函数、
  逐常量对应，输出色值经交叉校验完全一致（19/19，偏差 0.0000）。
- **不是均值色**：纯均值 / 中位数 / k-means 主色在封面图上会被大面积背景拉灰；
  本工具先分场景（暗底封面 / 彩色主体 / 低彩度封面），再决定用哪个候选。
- **两级降采样**：居中裁方 → 256 → 96。单级直缩到 96 会丢掉彩色细节。
- **输出必可复现**：CIELAB + CIEDE2000 度量；结果若在画面中存在 ΔE00 ≤ 2 的真实像素则贴回该像素，
  否则保留计算值（不强行贴近）。
- **六候选调色板**：`bg / hue / med / dark / bright / chroma` 去重后可直接用于多色配色。
- **可调参数**：7 个参数（平整阈值、背景占比、暗底门限、色相最低彩度、亮度补偿系数等），
  网页工作台里拖滑块即可实时重算基准。
- **零依赖**：JS 单文件 UMD；Kotlin 只用 `android.graphics.Bitmap`。

## 效果

19 张真实封面（来自 QQ 音乐推荐卡片）上的实测，CIEDE2000 色差越小越接近人工挑色：

| 指标 | 数值 |
|---|---|
| 平均 ΔE00 | **5.34** |
| 中位 ΔE00 | **2.61** |
| ΔE00 < 5 | **12 / 19** |
| ΔE00 < 3 | **11 / 19** |
| 最大 ΔE00 | 16.45（该样本目标色不在画面色域内） |

> ΔE00 ≈ 1 肉眼几乎不可分辨，≈ 2 需并排细看，> 5 明显不同。
> 作为对照：均值色 13.74、中位数色 13.52、量化众数 17.73、k-means / 3D 密度峰 17~20。

## 快速开始

### 1. 网页工作台（零依赖，双击即用）

打开 [`demo/index.html`](demo/index.html)。

- 19 张样本的 96×96 预处理像素已内嵌在 `demo/samples-data.js`，不经过图片解码、不用起服务；
- 7 个滑块实时改参数并重算基准；
- 拖图 / 点击 / Ctrl+V 粘贴 → 立即出主色 + 调色板；
- 表格里的色块可点击复制。

### 2. Android 接入

把 [`android/ThemeColor.kt`](android/ThemeColor.kt) 拷进工程即可（纯 Kotlin + `android.graphics`）：

```kotlin
val r = ThemeColor.extract(bitmap)

card.setBackgroundColor(Color.parseColor(r.hex))
r.palette.forEach { sw -> Log.d("theme", "${sw.role} ${sw.hex}") }
```

默认参数就是基准最优值，也可显式传入：

```kotlin
ThemeColor.extract(
    bitmap,
    stdTh = 5.0, areaTh = 0.30,
    bgLMax = 8.0, imgLMax = 18.0,
    hueChromaMin = 10.0,
    liftAlpha = 0.8, liftPivot = 65.0
)
```

`Result` 字段：`rgb`（Int，`0xRRGGBB`）、`hex`、`lab`、`role`（命中的分支）、`bgFraction`、
`palette`（去重后的候选色）、`meanL`、`lift`。

### 3. JavaScript / Node

```js
const ThemeColor = require('./js/theme-color.js');

// 浏览器：传入 <img> / <canvas> / ImageBitmap
const res = ThemeColor.extract(img);
console.log(res.hex, res.role, res.palette);

// Node：传入 RGBA 像素数组
const res2 = ThemeColor.extractFromPixels(rgba, width, height);
```

### 4. 命令行校验

```bash
node bench/verify.js          # JS vs Python 参考实现逐色对比，期望 19/19、色值与 ΔE 偏差均为 0
node tools/dom-smoke.js       # 用 DOM 桩跑一遍 demo/index.html 的内联脚本，抓运行时错误
node tools/bench-speed.js     # 单张耗时（约 35 ms / 96×96）
node tools/check_samples.js   # 内嵌 base64 与 bench/verify/*.json 是否同源
```

Python 分析脚本（需要 `numpy`、`scipy`、`Pillow`）在 `tools/` 下，说明见 [`tools/README.md`](tools/README.md)。

## 算法

```
1. 居中裁方 → 缩到 256 → 缩到 96            （两级双线性；单级直缩会丢彩色细节）
2. sRGB → CIELAB；算 L* 的 5×5 高斯局部标准差 sd（平整度）
3. 六个候选
     bg      最大平整连通区（面积 ≥ areaTh）的均值      ← 封面底色
     hue     色相直方图峰值簇（C*^0.5 加权 + 圆核平滑 + ±22° 圆均值） ← 彩色主体
     med     Lab 逐通道中位数
     dark    最暗 20% 像素均值
     bright  最亮 20% 像素均值
     chroma  最高彩度 15% 像素均值
4. 门控选择
     bg 面积 ≥ 30% 且 bg 自身 L* ≤ 8 且全图平均 L* ≤ 18  → bg     （整张封面确实很暗）
     否则 hue 的 C* ≥ 10                                 → hue    （有明确彩色主体）
     否则                                                → dark
5. 明亮封面亮度补偿
     hue 分支且全图平均 L* > 65 时，结果 L* 下压 0.8 × (meanL - 65)
6. snap：图中存在 ΔE00 ≤ 2 的真实像素才贴回该像素，否则保留计算值
7. palette：六候选按 [bg, hue, med, dark, bright, chroma] 排序，ΔE00 > 6 才保留
```

为什么这么设计、每一步的数据依据（以及 16 类被否掉的思路），见
[`docs/algorithm.md`](docs/algorithm.md)。

## 参数

| 参数 | 默认 | 含义 |
|---|---|---|
| `stdTh` | 5.0 | 平整阈值。L* 局部标准差低于它的像素算「平整」。 |
| `areaTh` | 0.30 | 背景最小占比。最大平整区达不到它，`bg` 候选不参与。 |
| `bgLMax` | 8.0 | 平整区亮度上限。高于它说明这块平整区不是暗底。 |
| `imgLMax` | 18.0 | 全图平均亮度上限。高于它说明整张封面不暗，`bg` 分支关闭。 |
| `hueChromaMin` | 10.0 | 色相分支最低彩度。**最敏感的参数**，有效区间仅 8.5~10。 |
| `liftAlpha` | 0.8 | 明亮封面亮度补偿系数。 |
| `liftPivot` | 65.0 | 补偿起点，全图平均 L* 超过它才开始下压。 |

## 基准结果（19 张封面，同一 96×96 输入）

| 目标色 | 输出 | ΔE00 | 分支 | 全图 L* | 亮度补偿 |
|---|---|---|---|---|---|
| `#C0B153` | `#CCC7AF` | 16.45 | hue | 62.6 | – |
| `#4C4D6B` | `#7B748B` | 15.44 | hue | 35.4 | – |
| `#999999` | `#7D9889` | 13.73 | hue | 79.6 | −11.7 |
| `#3C638F` | `#5985AC` | 12.99 | hue | 23.5 | – |
| `#CCA36B` | `#BAA787` | 8.00 | hue | 85.5 | −16.4 |
| `#2F3B3A` | `#1C2525` | 6.95 | dark | 58.9 | – |
| `#BE8A58` | `#BA886B` | 6.35 | hue | 62.9 | – |
| `#060A0D` | `#151714` | 4.52 | bg | 17.1 | – |
| `#5D3E28` | `#593826` | 2.77 | hue | 25.8 | – |
| `#AE9E84` | `#ADA08D` | 2.61 | hue | 66.8 | −1.5 |
| `#AFAE99` | `#B5B2A0` | 2.11 | hue | 52.3 | – |
| `#826C57` | `#7D6752` | 1.94 | hue | 37.5 | – |
| `#867056` | `#89725A` | 1.43 | hue | 33.8 | – |
| `#9354E8` | `#915AE5` | 1.41 | hue | 60.0 | – |
| `#4D5E81` | `#526081` | 1.35 | hue | 52.1 | – |
| `#100D0A` | `#0A0806` | 1.16 | dark | 35.0 | – |
| `#030707` | `#030505` | 0.80 | bg | 15.8 | – |
| `#060D14` | `#060E16` | 0.79 | bg | 9.8 | – |
| `#59493B` | `#594839` | 0.64 | hue | 53.5 | – |

> 19 个样本的 bootstrap 95% 置信区间：均值 **[3.28, 8.45]**。样本量偏小，真实表现可能落在区间内任何位置。

## 仓库结构

```
js/theme-color.js       算法真源（UMD，浏览器 / Node 通用）
android/ThemeColor.kt   Android 版，与 JS 逐函数对应
demo/index.html         交互工作台：参数实时重算 + 单图取色 + 基准表
demo/samples-data.js    19 张样本的 96×96 预处理像素（base64）
bench/bench5.json       v5 基准结果（hex + ΔE00 + role + meanL + lift）
bench/bench4.json       v4 基准，保留做对比
bench/verify.js         JS vs Python 逐色校验
bench/verify/*.json     每张样本的 96×96 RGB 像素（校验输入）
samples/                19 张 300×300 封面样本 + index.json
tools/                  Python / Node 分析脚本与 Kotlin 桌面校验入口
docs/algorithm.md       算法说明与完整排查记录
```

## 已知边界

1. **明亮封面仍是弱项**：`meanL > 65` 的 5 张里只有 2 张 ΔE < 5；
   亮度补偿规则只由 3 个样本支撑，换素材时应优先复核 `liftPivot`。
2. **`hueChromaMin = 10` 处于刀口**：要在 C* = 8.3（应走 `dark`）和 C* = 10.0（应走 `hue`）之间切一刀，
   有效区间只有 8.5~10。
3. **目标色不在画面内时无法还原**：`#C0B153` 的 C* 是该图最大彩度的 1.9 倍，
   最近像素 ΔE00 也有 11.29，单张就贡献了 16.45 的误差。
4. **这不是逆向出对方实现**：这批样本的目标色几乎都是画面里真实存在的像素（18/19 最小 ΔE00 ≤ 0.7），
   但「取哪一个像素」没有可复现的统计规律。本工具是「给定任意封面，最像人会挑的那一个」的近似，
   要与某个 App 完全一致，只能由服务端下发色值或人工取色回填。
5. **换一批素材请先复核参数**：`hueChromaMin`（有效区间仅 8.5~10）与 `liftPivot`（只由 3 个明亮封面支撑）
   是最可能在分布外失效的两个。

## 文档

- [`docs/algorithm.md`](docs/algorithm.md)：算法每一步的动机、数据依据、被否掉的 16 类思路、
  逐样本诊断与留一交叉验证。
- [`tools/README.md`](tools/README.md)：各分析脚本的用途与运行方式。

## 声明

`samples/` 中的封面图仅用于算法基准测试与验证，版权归原权利人所有，请勿用于其他用途。
