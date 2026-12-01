---
name: xiaomi-band-watchface
description: 为小米手环/手表（实测小米手环 11，212×520 胶囊屏）开发自定义表盘的完整知识。覆盖 .face（Vela Lua 应用）与 .bin（固件原生资源）两条路线各自能做到什么、不能做到什么、容器格式、数据源编码、坐标锚点规则、打包器陷阱与调试方法。当需要生成、修改、调试、打包、安装小米手环表盘时使用。
---

# 小米手环表盘开发

本文全部结论来自**小米手环 11（212×520，胶囊屏，圆角半径 106px）**的实机验证，
不依赖官方文档（官方未公开表盘格式），是逆向 + 反复装机试错得到的经验。

---

## 0. 先读这一节：选哪条路线

手环上有**两套完全不同的表盘技术**，选错会浪费大量时间。

| | `.face` | `.bin` |
|---|---|---|
| 本质 | Vela OS 的 **Lua + LVGL 应用**，运行时解释执行 | 固件**原生资源包**，静态数据 + 声明式控件 |
| 由谁渲染 | Lua 解释器 + LVGL | 固件内置渲染器（C） |
| 需要编程 | 是，写 `main.lua` | 否，只写 JSON + 图片 |
| 典型体积 | 400 KB ~ 4 MB | 200 KB ~ 3 MB |
| 能画任意图形 | 理论上可以，**实际受内存死死限制** | 不能，只能"贴图 + 数字" |
| 整屏位图背景 | **做不到**（见 §2.3） | **可以**，这是它的主场 |
| 中文文字 | 只能靠位图，无法用系统字体 | 只能靠位图（画进背景图） |
| 动态数字 | 任意逻辑（可计算、可动画） | 只能绑定固定数据源 |
| 复杂动画 | 可以（LVGL Anim） | 只有切图动画 `element_anim` |
| 条件逻辑（如"电量低于 20 变色"） | **可以** | **做不到** |
| 安装渠道 | AstroBox | AstroBox、表盘自定义工具 |
| 适用场景 | 极简表盘、纯文字/纯色块、需要逻辑 | **一切以设计稿为驱动的表盘** |

**结论：只要设计里有一张整屏底图（绝大多数好看的第三方表盘都是），就必须走 `.bin`。**
`.face` 不是"更灵活所以更好"，而是"根本放不下整屏位图"。

---

## 1. 设备事实

| 项 | 值 |
|---|---|
| 屏幕 | 212 × 520，AMOLED |
| 形状 | 胶囊（capsule），圆角半径 106px |
| 安全区 | x ∈ [14, 198]，y ∈ [52, 467]（超出会被圆角裁掉） |
| 圆角处可视宽度 | y=100 时约 x ∈ [10, 202]；y=480 时约 x ∈ [24, 188] |
| 存储 | 表盘分区约 128 MB，装十几张表盘无压力 |
| 固件 | 4.100.x |

---

## 2. `.face` 路线（Vela Lua 应用）

### 2.1 容器格式

```
0x000  5A A5 34 12          魔数
0x004  ...
0x005  id_len               ID 字符串长度（9 位 ID 时填 0，实测必须为 0）
0x028  9 位数字 ID + NUL
0x500  索引表起始，每项 16 字节
末尾   212×520 BGRA 预览图（441, 注意是 441 KB 的裸位图）
```

- **ID 必须是 9 位数字**（`^\d{9}$`）。10 位会被 AstroBox 判为 `invalid watchface id`。
- 预览图固定 212×520×4 字节，无论表盘内容是什么都必须带，所以**任何 `.face` 至少 441 KB**。
- 索引表项数 = 文件数。**这个数字有硬上限**（见 §2.4）。

### 2.2 Lua API 实测结论

```lua
local lvgl = require("lvgl")
local dataman = require("dataman")
local SCRIPT = rawget(_G, "SCRIPT_PATH") or ""   -- 形如 /data/app/watchface/market/<id>/lua/

-- 根容器：必须是【一个】表，双花括号（数组套表）会报 invalid key to 'next'
local root = lvgl.Object(nil, {
    w = lvgl.HOR_RES(), h = lvgl.VER_RES(),
    bg_color = 0xF4F4F2, bg_opa = lvgl.OPA(100),
    border_width = 0, pad_all = 0,
})
root:clear_flag(lvgl.FLAG.SCROLLABLE)

-- 文字：稳定可用
lvgl.Label(root, {
    text = "HELLO",
    text_font = lvgl.Font("montserrat", 32, "normal"),   -- 仅 14/16/18/24/32
    text_color = 0x000000,
    align = { type = lvgl.ALIGN.TOP_MID, x_ofs = 0, y_ofs = 200 },
})

-- 图片
local o = root:Image { src = SCRIPT .. "pic.png" }
```

**可靠可用**：`lvgl.Object` / `lvgl.Label` / `lvgl.Image`（小图）/ `dataman.subscribe` / `os.date`

**实测不可用或极危险**：

| API | 现象 |
|---|---|
| `lvgl.Timer{...}` | **创建即崩溃，整屏全黑**。多次复现。要周期性刷新只能靠 `dataman.subscribe` 的时间事件 |
| 大图 / 多图 | 见 §2.3 |
| 系统字体显示中文 | 只有 montserrat，无 CJK 字形 |

### 2.3 内存硬限制（最重要的一条）

实机测试的血泪结论：

| 测试内容 | 结果 |
|---|---|
| 1 张 34×40 的 PNG + 若干 Label | ✅ 正常 |
| 1 张 212×520 的 PNG | ❌ 全黑 |
| 20 张 34×40 的 PNG | ❌ 全黑 |
| 1 张 212×520 的 `.bin`（LVGL 原生位图） | ❌ 全黑 |

**规律**：单张约 5 KB 的图没问题；累计超过约 50~100 KB 就崩。
整屏位图（212×520 RGBA = 441 KB）无论如何都放不下。

推论：**`.face` 只能做纯色块 + 文字 + 极少量小图标**。
想用 `.face` 画整屏插画是不可能的，换 `.bin`。

（顺带：`.bin` 原生位图格式确实比 PNG 省解码内存，但**整屏尺寸依然崩**，
所以"把 PNG 转成 .bin 就能贴背景"这个想法在 Lua 路线里是错的。）

### 2.4 文件数上限

`.face` 容器内文件数超过某个值后，**表盘能装上但整屏全黑**（挂载失败）。

实测：**1 个文件 ✅，32 个文件 ✅，42 个文件 ❌，121 个文件 ❌**。
安全做法：**控制在 32 个以内**。素材多时优先合并（例如 60 张秒标签 → 2 张数字图）。

### 2.5 数据源

```lua
dataman.subscribe("healthStepCount", root, function(obj, value)
    local n = value // 256          -- Q24.8 定点数，低 8 位是小数
    if value == 2147483647 then return end   -- INT_MAX = 无效值
end)
```

可用键：`timeHour` `timeMinute` `timeSecond` `dateMonth` `dateDay` `dateWeek`
`systemStatusBattery` `healthStepCount` `healthHeartRate` `calorie`

---

## 3. `.bin` 路线（本项目实际采用）

### 3.1 容器格式

```
0x000  5A A5 34 12    魔数（与 .face 相同，别搞混）
0x005  0x04           固定标识 ← 打包器会漏写，必须手补
0x006  0x02           固定标识 ← 同上
0x016  0x01           固定标识 ← 同上
0x01C  u8   样式数
0x01E  u16  样式数（重复字段）
0x020  u32  表区起始偏移
0x028  ID 字符串（9~10 位数字）
全长   0xA8 字节头 + 索引表 + 图片数据
```

⚠️ **这也是最容易踩的坑**：第三方打包器（[Mi8WfBinTool](https://github.com/zhy8388608/Mi8WfBinTool)）
在 pack 时会把 `0x05`、`0x06`、`0x16` 三个字节写成 0，
而固件会校验它们 —— 结果就是 **`watchface install failed: InstallFailed`**，
且没有任何具体原因提示。

**打包后必须做这一步**：

```python
b = bytearray(open(out, "rb").read())
b[5], b[6], b[22] = 0x04, 0x02, 0x01
open(out, "wb").write(b)
```

### 3.2 工程结构（解包/打包的工作目录）

```
project/
├── wfDef.json
└── images/
    ├── image_0001.png                单张图（背景等）
    ├── imagelist_0000_0000.png       图组 0 的第 0 张
    ├── imagelist_0000_0001.png       ...
    └── imagelist_0003_0006.png
```

命名规则：`imagelist_<组号4位>_<序号4位>.png`。
**打包器按 wfDef.json 里引用的名字去找文件，缺失会直接报错退出**。

### 3.3 wfDef.json 结构

```json
{
  "name": "MyFace",
  "id": "741699109",
  "previewImg": "preview",
  "faceStyleCount": 1,
  "faces": [{
    "name": "样式1",
    "imageDir": "images",
    "elements": [ ... ],
    "imageDefs": [1],
    "imageListDefs": [0, 1, 2, 3],
    "extraProp9": []
  }]
}
```

- `id`：9 位数字。**每装一次新版就要换 ID**，否则手环/客户端会当成"已安装"直接跳过，
  表现为"读了进度条但没有任何反应"。
- `imageDefs`：本样式用到的单张图编号列表（对应 `image_XXXX.png`）。
- `imageListDefs`：本样式用到的图组编号列表。

### 3.4 元素类型

只实测过这三种，够用：

#### `element` —— 静态图（背景）

```json
{ "type": "element", "x": 0, "y": 0, "image": "image_0001" }
```
锚点是**左上角**。整屏背景必须显式声明这个元素，否则表盘全黑。

#### `widge_dignum` —— 数字

```json
{
  "type": "widge_dignum",
  "x": 89, "y": 136,
  "dataSrc": "081102",
  "showCount": 2,
  "spacing": -12,
  "align": 0,
  "showZero": true,
  "imageList": ["imagelist_0000_0000", "..._0001", ...]
}
```

| 字段 | 含义 |
|---|---|
| `x`, `y` | **包围盒右上角**（不是左上角、不是中心！见 §3.5） |
| `showCount` | 位数（2 = 两位；决定包围盒宽度） |
| `spacing` | 字距增量，**负值收缩**。图像宽 42、想走 30 → `spacing = -12` |
| `showZero` | 前导零。`true` → `09`；`false` → `9`（宽度会变，整列会跳） |
| `align` | 实测 0/1/2 表现一致，不用纠结 |
| `imageList` | 0~9 十张数字图 |

#### `widge_imagelist` —— 图组（星期、天气图标等）

```json
{
  "type": "widge_imagelist",
  "x": 164, "y": 62,
  "dataSrc": "2012",
  "imageList": ["imagelist_0003_0000", ... "imagelist_0003_0006"],
  "imageIndexList": []
}
```
**锚点是左上角**（与 dignum 不同！），图像按数据源的整数值直接取下标。

#### 未验证/不可用

- `widge_process`（进度条）：**三次尝试都不渲染**（补量程、补第二张图、补 w/h），
  本固件疑似未实现。**不要用它做电量条**，改为静态刻度 + 数字。
- `widge_pointer`、`element_anim`：格式里有，未实测。

### 3.5 坐标锚点规则（必须记住）

> **数字控件 `(x, y)` = 包围盒的右上角，不是左上角。**

这是实测得出的（用准星标定法，见 §5.3）。包围盒宽度 = `图像宽 + (位数-1) × 步进`。

所以想把两位数放在 50~94（墨迹范围），而图像宽 42、步进 30：

```
包围盒宽 = 42 + (2-1) × 30 = 72
右边缘 x = 94 + (图像内右边距) ≈ 101
```

写错的典型症状：**数字整体飘到屏幕左边或右边**。

### 3.6 数据源编码

`dataSrc` 是 3 字节十六进制：**前 2 字节是数据源代码，第 3 字节是位数**。

⚠️ 打包器会用 `showCount` 覆盖第 3 字节，所以通常写成 `代码 + "02"` 即可，
但**必须与 `showCount` 一致**（写 `081102` 配 `showCount: 2`）。

实测代码表（完整表见 [VelaWatchFaceEditor](https://github.com/YULIANGMAX/VelaWatchFaceEditor)
的 `src/app/device-definition/data-sources/vela.json`，O66 = 手环 10 通用）：

| 含义 | 代码 | 含义 | 代码 |
|---|---|---|---|
| 时 | `0811` | 步数 | `0821` |
| 分 | `1011` | 心率 | `0822` |
| 秒 | `1811` | 卡路里 | `0823` |
| 年 | `0812` | 电量 | `0841` |
| 月 | `1012` | 充电状态 | `1041` |
| 日 | `1812` | 星期 | `2012` |

### 3.7 图片

- 输入用 **PNG**，打包器负责转成固件的 RLE 调色板格式。
- 背景图**必须**做量化（颜色数越少体积越小）。等高线之类的淡底纹会让调色板变大、
  文件从 240 KB 涨到 330 KB。
- 图片尺寸 = 屏幕上显示的尺寸，**没有缩放参数**。想要多大字就渲染多大字的位图。

---

## 4. 工具链

```bash
# 1. 解包成品（学习别人怎么排版的唯一途径）
javac Mi8WfBinTool.java
java Mi8WfBinTool unpack <face.bin> <out_dir> o66

# 2. 打包
java Mi8WfBinTool pack <dir> <out.bin> o66

# 3. 修正头部三个字节（见 §3.1，必做）
python -c "b=bytearray(open('out.bin','rb').read()); b[5],b[6],b[22]=4,2,1; open('out.bin','wb').write(b)"
```

`o66` = 小米手环 10 的代号；**手环 11 直接共用**（实测 Band10 的 `.bin` 能在 11 上跑）。

### 打包器已知缺陷清单

| 缺陷 | 症状 | 处理 |
|---|---|---|
| 头部 3 字节写 0 | InstallFailed | 打包后手动补 `b[5]=4; b[6]=2; b[22]=1` |
| 克隆元素时 `prop7Index` 重复 | 多个控件显示同一个数字（后写的覆盖前面的） | 删掉 `prop7Index`/`prop7Length`，让打包器重新分配 |
| 有损往返 | 3.17 MB 的原厂文件重打包后变 2.97 MB | 不要用"原样重打包"来验证工具可靠性，它本来就不无损 |
| 不写控件宽高 | `widge_process` 之类靠尺寸工作的控件完全不显示 | 已在本项目里改源码补上 `x/y/w/h` |

---

## 5. 调试方法（不装机也能查错）

### 5.1 往返校验

```bash
java Mi8WfBinTool pack   <dir> t.bin o66
java Mi8WfBinTool unpack t.bin   chk  o66
# 对比 chk/wfDef.json 与原始 JSON：元素位置、dataSrc、showCount、图片名
```
能解回来且字段一致 → 结构基本合法。

### 5.2 模拟渲染

读 `wfDef.json`，按下表规则把控件画到背景图上，得到"装机后大概长什么样"：

- `widge_dignum`：从 `x - 包围盒宽` 开始，每步 `图像宽 + spacing` 画一张
- `widge_imagelist`：从 `x` 开始画 `imageList[值]`
- `element`：从 `(x, y)` 贴图

这一步能在装机前发现 90% 的排版错误（重叠、出界、位数不够）。

### 5.3 准星标定法（定位不准时用）

在背景图上，把每个控件**认为的锚点**画一个品红十字，装机拍一张照片。
一眼就能看出控件实际落在锚点的哪个角上 —— 这正是发现"锚点是右上角"的方法。

### 5.4 二分法定位黑屏

全黑 = 脚本在加载阶段就崩了，看不到任何中间状态。对策是把流程拆成多步、
每步之间留时间（但 `.face` 里 `lvgl.Timer` 会崩，所以只能靠"每次只改一个变量 + 逐个装机"）。

---

## 6. 安装

| 格式 | AstroBox | 表盘自定义工具 |
|---|---|---|
| `.face` | ✅ | 部分版本 ✅ |
| `.bin` | ✅（实测可用） | ✅ |

- 装之前**清掉旧版同名/同 ID 表盘**，否则可能静默跳过。
- 每次改动都要**换 9 位新 ID**。

---

## 7. 硬约束速查

| 约束 | 值 |
|---|---|
| `.face` 文件数 | ≤ 32（42 就已黑屏） |
| `.face` Lua 图片累计 | ≲ 50~100 KB，整屏位图放不下 |
| `.face` 最小体积 | 441 KB（预览图裸位图，无法省略） |
| `.bin` 头部修正 | `b[5]=4, b[6]=2, b[22]=1` 必做 |
| 表盘 ID | 9 位数字，每次新建都换 |
| 安全区 | x ∈ [14,198]，y ∈ [52,467] |
| 数字锚点 | 右上角 |
| 图组锚点 | 左上角 |
| 数据源第 3 字节 | = 位数，必须与 showCount 一致 |

---

## 8. 踩坑速查表

| 症状 | 原因 | 解决 |
|---|---|---|
| 装上后整屏全黑 | `.face` 里用了 `lvgl.Timer` | 删掉，改用 `dataman.subscribe` |
| 装上后整屏全黑 | `.face` 里加载了整屏图/多张图 | 换成 `.bin` 路线 |
| 装上后整屏全黑 | `.face` 文件数 > 41 | 合并素材到 32 个以内 |
| 全黑但只有背景色 | 根容器表写成了 `{{...}}` | 改成单个 `{...}` |
| `invalid key to 'next'` | 同上，传给 `lvgl.Object` 的是数组 | 同上 |
| `invalid watchface id` | ID 不是 9 位 | 改 9 位数字 |
| 装了没反应 | ID 与已安装表盘重复 | 换新 ID |
| `InstallFailed` | `.bin` 头部 3 字节为 0 | 打包后补 `b[5]/b[6]/b[22]` |
| 数字飘到屏幕边缘 | 锚点理解错 | 按右上角计算 |
| 多个控件显示同一个值 | `prop7Index` 重复 | 删掉该字段让打包器分配 |
| `09` 显示成 `9` | `showZero: false` | 改 `true` |
| 数字彼此挨太紧/太散 | `spacing` 不对 | `spacing = 步进 - 图像宽`（负值收缩） |
| 表盘全黑但元素都在 | 缺 `element` 背景元素 | 加 `{"type":"element","x":0,"y":0,"image":"image_0001"}` |
| 电量条不随电量变化 | `widge_process` 在本固件不渲染 | 改静态刻度 + 数字显示 |
| 打包报 `Cannot read image` | 元素引用了不存在的图片文件 | 检查 `images/` 下命名是否与 `imageList` 一致 |
