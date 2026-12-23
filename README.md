# music-cover-color

> 音乐 App 封面图取色工具集：**两套独立标定、各自带 JavaScript 与 Kotlin 实现的取色逻辑**，
> 对应音乐 App 里两种不同的配色场景——「推荐卡片鲜艳主题色」与「封面代表色 / 调色板」。
>
> Each algorithm has one JS source of truth and one function-by-function Kotlin port,
> calibrated against real QQ Music cover/card samples with CIEDE2000 (ΔE00).

---

## 两套取色逻辑（先按场景选）

| | **A. 卡片主题色** (`card-theme/`) | **B. 封面代表色** (`js/`, `android/`) |
|---|---|---|
| 适用场景 | 推荐卡片、榜单卡片的鲜艳强调色 / 状态栏 / 按钮 | 封面详情页背景、播放器渐变、主色 + 调色板 |
| 设计路线 | **只从图里借色相 H**，明度固定 L\*=74，彩度取该色相在 sRGB 色域上限的 0.82 倍 | **六候选 + 暗底门控 + 亮度补偿 + 贴回真实像素** |
| 输出 | 单个高饱和 `hex/rgb/lab/hsl/hsv` + `tonalPalette` 色阶 | 主色 + 命中分支 `role` + 去重六候选 `palette` |
| 标定样本 | 6 张 QQ 音乐推荐卡片图 | 19 张 QQ 音乐歌曲封面图 |
| 精度 | 平均 ΔE00 **4.46**，最大 **4.93**，6/6 < 5，色相误差均值 3.2° | 平均 ΔE00 **5.34**，中位 **2.61**，12/19 < 5，11/19 < 3 |
| JS 真源 | [`card-theme/theme-color.js`](card-theme/theme-color.js) | [`js/theme-color.js`](js/theme-color.js) |
| Kotlin | [`card-theme/ThemeColor.kt`](card-theme/ThemeColor.kt) | [`android/ThemeColor.kt`](android/ThemeColor.kt) |
| 离线验证台 | [`card-theme/index.html`](card-theme/index.html)（内嵌 6 张样本 + 参数滑块） | [`demo/index.html`](demo/index.html)（内嵌 19 张样本 + 参数滑块） |
| 一键复验 | `node card-theme/verify.js` | `node bench/verify.js` |

**两者不是同一套算法的不同参数**，而是针对两种不同产物标定出的独立逻辑：

- **A 的输出可以不在画面中**：例如 `#62C875` 在对应图里根本不存在（最近像素 ΔE00 = 33.8），
  因为算法主动把 L\* 和 C\* 归一化到高饱和区间；不同图片只要主色相落在同一刻度就会算出同一个色号
  （6 张样本里 `95A7F0` 出现 3 次、`E5BF45` 出现 2 次，内容不同却结果相同，正是这个设计的必然结果）。
- **B 的输出优先贴回画面里真实存在的像素**（ΔE00 ≤ 2 才贴回），保留封面自身的明暗与氛围，
  所以暗底封面出深色、彩色封面出中间调，不会把整张图统一拉到 L\*=74。

---

## A. 卡片主题色（`card-theme/`）

### 原理与管线

```
降采样（两级：→ 256 → 96，居中裁方）
  → sRGB → CIELAB
  → 过滤：30 < L* < 90 且 C* > 2
  → 色相直方图（72 箱 / 5°，权重 C*^0.5）
  → raised-cosine 圆核平滑（半宽 45°）→ 取最高峰
  → 峰邻域（±22°）内按彩度加权的圆均值 → H*
  → 固定 L* = 74
  → 二分求 (L*, H*) 在 sRGB 色域内的最大彩度 Cmax
  → C* = 0.82 × Cmax → Lab → sRGB
```

关键三步：**圆核平滑取峰**（要「成片」的色相，不被单点噪点带偏）、**色相圆均值**（350° 与 10° 的平均是 0° 而非 180°）、**色域边界反推彩度**（「比原图更正」的来源，也能把灰扑扑的图变成正色）。

### 6 张样本实测（CIEDE2000）

| 原文件 | 输出 | 期望 | ΔE00 | 色相差 |
|---|---|---|---|---|
| `62C875.webp` | `#4ECE5A` | `#62C875` | 4.83 | 4.3° |
| `95A7F0.jpeg` | `#ABB1F2` | `#95A7F0` | 4.89 | 3.9° |
| `95A7F0.jpg` | `#A3B4F2` | `#95A7F0` | 3.75 | 1.6° |
| `95A7F0.webp` | `#A5B3F2` | `#95A7F0` | 3.86 | 0.0° |
| `E5BF45.jpeg` | `#E0AF3A` | `#E5BF45` | 4.93 | 5.1° |
| `E5BF45.webp` | `#CFB53B` | `#E5BF45` | 4.52 | 4.3° |

平均 ΔE00 **4.46**，最大 **4.93**，6/6 同色系；色相误差均值 **3.2°**，最大 **5.1°**。

### 用法

```js
const TC = require('./card-theme/theme-color.js');
const res = TC.extractFromImage(img);      // 浏览器 <img>/<canvas>
// 或 Node：TC.extractFromPixels(rgba, 96, 96)
console.log(res.hex, res.hsl.h);
TC.tonalPalette(res).forEach(({ tone, hex }) => console.log(tone, hex));
```

```kotlin
val res = ThemeColor.extract(bitmap)        // 96px 采样，约 3~8ms
imageCard.setBackgroundColor(res.colorInt)
titleTextColor = if (ThemeColor.prefersDarkText(res.colorInt)) Color.BLACK else Color.WHITE
```

详见 [`card-theme/README.md`](card-theme/README.md)（含 9 个可调参数、Android 接入、踩过的坑）。

---

## B. 封面代表色（v5，根模块）

### 特性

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

### 效果

19 张真实歌曲封面（QQ 音乐素材）上的实测，CIEDE2000 色差越小越接近人工挑色：

| 指标 | 数值 |
|---|---|
| 平均 ΔE00 | **5.34** |
| 中位 ΔE00 | **2.61** |
| ΔE00 < 5 | **12 / 19** |
| ΔE00 < 3 | **11 / 19** |
| 最大 ΔE00 | 16.45（该样本目标色不在画面色域内） |

> ΔE00 ≈ 1 肉眼几乎不可分辨，≈ 2 需并排细看，> 5 明显不同。
> 作为对照：均值色 13.74、中位数色 13.52、量化众数 17.73、k-means / 3D 密度峰 17~20。

### 算法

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

为什么这么设计、每一步的数据依据（以及 16 类被否掉的思路），见 [`docs/algorithm.md`](docs/algorithm.md)。

### 参数

| 参数 | 默认 | 含义 |
|---|---|---|
| `stdTh` | 5.0 | 平整阈值。L* 局部标准差低于它的像素算「平整」。 |
| `areaTh` | 0.30 | 背景最小占比。最大平整区达不到它，`bg` 候选不参与。 |
| `bgLMax` | 8.0 | 平整区亮度上限。高于它说明这块平整区不是暗底。 |
| `imgLMax` | 18.0 | 全图平均亮度上限。高于它说明整张封面不暗，`bg` 分支关闭。 |
| `hueChromaMin` | 10.0 | 色相分支最低彩度。**最敏感的参数**，有效区间仅 8.5~10。 |
| `liftAlpha` | 0.8 | 明亮封面亮度补偿系数。 |
| `liftPivot` | 65.0 | 补偿起点，全图平均 L* 超过它才开始下压。 |

### 基准结果（19 张封面，同一 96×96 输入）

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

### 已知边界

1. **明亮封面仍是弱项**：`meanL > 65` 的 5 张里只有 2 张 ΔE < 5；
   亮度补偿规则只由 3 个样本支撑，换素材时应优先复核 `liftPivot`。
2. **`hueChromaMin = 10` 处于刀口**：要在 C\* = 8.3（应走 `dark`）和 C\* = 10.0（应走 `hue`）之间切一刀，
   有效区间只有 8.5~10。
3. **目标色不在画面内时无法还原**：`#C0B153` 的 C\* 是该图最大彩度的 1.9 倍，
   最近像素 ΔE00 也有 11.29，单张就贡献了 16.45 的误差。
4. **这不是逆向出对方实现**：这批样本的目标色几乎都是画面里真实存在的像素（18/19 最小 ΔE00 ≤ 0.7），
   但「取哪一个像素」没有可复现的统计规律。本工具是「给定任意封面，最像人会挑的那一个」的近似，
   要与某个 App 完全一致，只能由服务端下发色值或人工取色回填。
5. **换一批素材请先复核参数**：`hueChromaMin`（有效区间仅 8.5~10）与 `liftPivot`（只由 3 个明亮封面支撑）
   是最可能在分布外失效的两个。

---

## 快速开始

### 1. 两个离线验证台（双击即用，零依赖）

| 验证台 | 对应逻辑 | 说明 |
|---|---|---|
| [`card-theme/index.html`](card-theme/index.html) | A. 卡片主题色 | 6 张样本内嵌在 `card-theme/samples-data.js`；9 个滑块实时改参数并看平均 ΔE00；支持上传 / 拖图 / 粘贴 |
| [`demo/index.html`](demo/index.html) | B. 封面代表色 | 19 张样本的 96×96 预处理像素内嵌在 `demo/samples-data.js`；7 个滑块实时重算；表格色块点击复制 |

两个页面都内嵌了样本数据，`file://` 直接打开也不会被 canvas 跨域污染。

### 2. Android 接入（按场景二选一）

```kotlin
// A. 卡片主题色：鲜艳、固定明度，用于推荐卡片 / 按钮 / 状态栏
val card = com.example.themecolor.ThemeColor.extract(bitmap)
imageCard.setBackgroundColor(card.colorInt)

// B. 封面代表色：保留封面明暗，用于详情页背景 / 播放器 / 调色板
val cover = ThemeColor.extract(bitmap)
card.setBackgroundColor(Color.parseColor(cover.hex))
cover.palette.forEach { sw -> Log.d("theme", "${sw.role} ${sw.hex}") }
```

两份 `ThemeColor.kt` 同属 `package com.example.themecolor` 且类名相同，**在同一工程里同时使用时请任选其一改名或放到不同包**；二者都不依赖 `androidx.palette`，只用 `android.graphics.Bitmap`。

B 的显式参数：

```kotlin
ThemeColor.extract(
    bitmap,
    stdTh = 5.0, areaTh = 0.30,
    bgLMax = 8.0, imgLMax = 18.0,
    hueChromaMin = 10.0,
    liftAlpha = 0.8, liftPivot = 65.0
)
```

`Result`（B）字段：`rgb`（Int，`0xRRGGBB`）、`hex`、`lab`、`role`（命中的分支）、`bgFraction`、
`palette`（去重后的候选色）、`meanL`、`lift`。

### 3. JavaScript / Node

```js
const Card = require('./card-theme/theme-color.js');   // A
const Cover = require('./js/theme-color.js');          // B

// 浏览器：传入 <img> / <canvas> / ImageBitmap
Card.extractFromImage(img);   // -> { hex, r, g, b, lab, hsl, hsv, meta }
Cover.extract(img);           // -> { rgb, hex, lab, role, bgFraction, palette, meanL, lift }

// Node：传入 RGBA 像素数组
Card.extractFromPixels(rgba, 96, 96);
Cover.extractFromPixels(rgba, 96, 96);
```

### 4. 命令行复验

```bash
node card-theme/verify.js     # A：6 张卡片基准，期望 mean 4.46 / max 4.93 / 6/6
node bench/verify.js          # B：JS vs Python 逐色对比，期望 19/19、色值与 ΔE 偏差均为 0
node tools/dom-smoke.js       # B：用 DOM 桩跑一遍 demo/index.html 的内联脚本
node tools/bench-speed.js     # B：单张耗时（约 35 ms / 96×96）
node tools/check_samples.js   # B：内嵌 base64 与 bench/verify/*.json 是否同源
```

Python 分析脚本（需要 `numpy`、`scipy`、`Pillow`）在 `tools/` 下，说明见 [`tools/README.md`](tools/README.md)。

---

## 仓库结构

```
README.md                   本文件（两套逻辑总览）
card-theme/                 【A. 卡片主题色（早期独立算法）】
  theme-color.js             算法真源，UMD（色相借用 + 色域边缘彩度）
  ThemeColor.kt              Android 版，与 JS 逐函数对应
  index.html                 离线验证台（参数滑块 + 6 张样本）
  samples-data.js            6 张样本的 96×96 内嵌 PNG（file:// 可用）
  bench.json                 6 张样本的 96×96 RGBA 基准输入（base64）
  verify.js                  Node 一键复验
  README.md                  A 的完整说明
  samples/                   6 张原始卡片样本 PNG + index.json
  diag.html / diag2.html     缩放与参数诊断页

js/theme-color.js           【B. 封面代表色 v5】算法真源（UMD）
android/ThemeColor.kt       B 的 Android 版，与 JS 逐函数对应
demo/index.html             B 的交互工作台：参数实时重算 + 单图取色 + 基准表
demo/samples-data.js        19 张样本的 96×96 预处理像素（base64）
bench/bench5.json           v5 基准结果（hex + ΔE00 + role + meanL + lift）
bench/bench4.json           v4 基准，保留做对比
bench/verify.js             JS vs Python 逐色校验
bench/verify/*.json         每张样本的 96×96 RGB 像素（校验输入）
samples/                    19 张 300×300 封面样本 + index.json
tools/                      Python / Node 分析脚本与 Kotlin 桌面校验入口
docs/algorithm.md           B 的算法说明与完整排查记录
```

## 文档

- [`card-theme/README.md`](card-theme/README.md)：A 的结论、管线、参数、Android 接入与踩坑记录。
- [`docs/algorithm.md`](docs/algorithm.md)：B 每一步的动机、数据依据、被否掉的 16 类思路、
  逐样本诊断与留一交叉验证。
- [`tools/README.md`](tools/README.md)：各分析脚本的用途与运行方式。

## 声明

`samples/` 与 `card-theme/samples/` 中的图片仅用于算法基准测试与验证，版权归原权利人所有，请勿用于其他用途。
