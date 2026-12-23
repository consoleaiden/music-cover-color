# tools

分析脚本。除 `gen_samples.py` 外都需要 `numpy`、`scipy`、`Pillow`，并且要**在本目录下运行**（脚本用的是相对路径）：

```bash
cd tools
python exists.py        # 目标色是否真实存在于画面（最小 ΔE00 + 分布分位）
python rules.py         # 30 条确定性规则一次跑完，输出 mean/median/命中数
python matrix.py        # 规则×样本 ΔE 矩阵，看哪条规则在哪张图上赢
python analyze_space.py # 目标色的空间分布（质心、包围盒、九宫格）
python flat.py          # "最大平整色块 = 主色" 假设检验
python rank.py          # 目标色在各量化层级的名次/占比
python palette_index.py # 调色板固定序号假设
python select.py        # 候选色 + 3 参数打分器
python train.py         # 13 维特征 soft-min 拟合（留一验证）
python hybrid.py        # 大平整区优先 + 兜底 的网格搜索
python v3.py            # 定版管线参数扫描 + 调色板指标
python final.py         # 定版评估，导出 bench/verify/*.json 与 bench/bench3.json
python bench4.py        # 生成 bench/bench4.json
python bench5.py        # 生成 bench/bench5.json（当前定版基准）
python gen_samples.py   # 由 samples/*.png 重新生成 demo/samples-data.js
```

样本目录默认取 `samples/`（随仓库分发）；若本机存在 `C:\Users\Administrator\Desktop\demo` 则优先用那里的原始 webp。

前端校验：

```bash
node bench/verify.js         # JS vs Python 逐色（在仓库根目录跑）
node tools/dom-smoke.js      # 用 DOM 桩跑 demo/index.html 内联脚本，抓运行时错误
node tools/bench-speed.js    # 19 张纯算法耗时
node tools/check_samples.js  # 内嵌 base64 与 bench/verify/*.json 是否同源
```

`kotlin-check/` 是 Kotlin 版的桌面校验工程（`StubAndroid.kt` 提供最小 `android.graphics` 桩）：

```bash
# 需要 kotlin-compiler / stdlib / reflect / script-runtime / trove4j / annotations
java -cp "<这些 jar>" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler \
     -no-stdlib -no-reflect -classpath kotlin-stdlib.jar \
     -d out ../android/ThemeColor.kt StubAndroid.kt Main.kt
java -cp "out;kotlin-stdlib.jar" MainKt data/
```

`data/` 放 96×96 RGB 原始字节（每张 27648 字节），可由 `bench/verify/*.json` 的 `px` 直接写出。
