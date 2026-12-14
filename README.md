# KL 外置准星 GPU · KL Crosshair GPU

> 原 `KL外置准星_C#`（WPF）的 **Python + GPU 重写版**：准星完全由 NVIDIA GPU 渲染，
> 设置文件与原版 **100% 通用**，支持 Windows / Linux，新增多准星、CS2 参数面板与压枪弹道。
>
> 本项目由作者提出设计需求与技术方案，在 AI 编程助手协助下完成实现。

<p align="center">
  <img src="assets/app.png" width="96" alt="icon">
</p>

---

## 界面预览

![设置界面](docs/screenshots/settings.png)

| 压枪弹道（33 把武器，GPU 计算着色器生成） | CS2 参数面板（含职业选手预设） |
|---|---|
| ![压枪](docs/screenshots/spray.png) | ![CS2](docs/screenshots/cs2.png) |

![覆盖层实拍：3 个准星同时显示 + AK-47 压枪轨迹（橙色弹道 / 蓝色压枪方向）](docs/screenshots/features_crop.png)

![单个准星覆盖在桌面之上（真实透明，桌面文字可见）](docs/screenshots/overlay.png)

---

## 1. 亮点

| | |
|---|---|
| **设置文件完全通用** | `crosshair_config.json` 与 C# 版 **逐字节相同**（同样的 18 个键、同样的顺序、同样的 2 空格缩进 / CRLF / 无结尾换行）。用 C# 版写的文件直接可用，反之亦然。 |
| **完全 GPU 渲染** | 准星、设置界面、字体、压枪轨迹全部由 OpenGL 4.3 着色器在 **NVIDIA GPU** 上绘制；透明通道直接在 GPU 合成，**没有任何 CPU 像素拷贝**（不用 `UpdateLayeredWindow`、不做 CPU 回读）。 |
| **极快启动** | 准星上屏 ≈ **0.35 秒**（原 C# WPF 版实测 **1.7 秒**）。空闲时 **0% GPU / 0% CPU**：画面只在参数变化时重绘。 |
| **静止即零开销** | 静态准星只渲染一次，之后不产生任何每帧工作；只有压枪动画 / 调整参数时才重绘。 |
| **多准星同时显示** | 一个覆盖层同时绘制多个准星，各自独立位置、缩放、颜色、形状。 |
| **最新的 CS2 准星设置** | 支持 CS2 2026-09-22「Rush Hour」更新后的**新一代像素级准星参数**（`cl_crosshair_length` / `_thickness` / `_gap` / `cl_crosshaircolor_a` / `cl_crosshairstyle 0–9` / `cl_crosshair_screen_height`…），并保留**旧版参数**一键切换；可导入/导出控制台命令，内置职业选手预设与分享代码。 |
| **枪械压枪弹道** | 内置 33 把武器的连发弹道（数据来自 DMarket 弹道图，见第 7 节），GPU 计算着色器生成平滑轨迹 + 压枪方向提示。 |
| **现代化界面** | 无边框、圆角、毛玻璃深色 UI，全部由 GPU 即时绘制：SDF 字体、圆角矩形容器、软阴影、渐变、HSV 取色器、平滑动画。 |

---

## 2. 快速开始

### Windows

1. 安装 **Python 3.9+**（<https://www.python.org/downloads/windows/>，安装时勾选 *Add python.exe to PATH*）。
2. 双击 **`run_windows.cmd`**。
   首次运行会自动创建 `.venv` 并安装两个依赖（`moderngl`、`glfw`），需要联网。
   也可以先手动执行 `install_windows.cmd`。
3. 想开机就用？把 `run_windows.cmd` 发送快捷方式到桌面 / 启动目录即可。

> 没有控制台窗口（启动器使用 `pythonw.exe`）。日志在
> `%LOCALAPPDATA%\KLCrosshairGPU\log.txt`。

### Linux

```bash
# 依赖：X11 会话 + 合成窗口管理器（mutter/kwin/picom…）
./install_linux.sh      # 首次：装 venv + 依赖（会检查 libGL / libX11 / libXext）
./run_linux.sh          # 启动
./run_linux.sh --help   # 全部命令行参数
```

* Deck/Arch：`sudo pacman -S python python-pip mesa libx11 libxext`
* Ubuntu：`sudo apt install python3 python3-venv libgl1 libx11-6 libxext6`
* 使用 NVIDIA 独显（双显卡笔记本）时，`platform_linux.py` 会设置
  `__NV_PRIME_RENDER_OFFLOAD=1`，也可自行 `prime-run ./run_linux.sh`。
* **Wayland 桌面（Ubuntu/Kubuntu 24.04+ 默认）**：本程序需要 X11 语义（置顶、点击穿透、
  窗口定位），会自动通过 **XWayland** 运行。`run_linux.sh` 与程序内部都会设置
  `PYGLFW_LIBRARY_VARIANT=x11`（pyglfw 的 wheel 同时带 X11/Wayland 两套库，默认在
  Wayland 会话里会挑 Wayland 那套，而 Wayland 无法点击穿透/置顶）。

### 通用参数

```
python -m crosshair_gpu                # 启动准星 + 设置窗口
python -m crosshair_gpu --no-ui        # 只显示准星（不打开设置窗口）
python -m crosshair_gpu -c path.json   # 指定配置文件
python -m crosshair_gpu --benchmark    # 打印启动耗时 / GPU 信息后退出
python -m crosshair_gpu --selftest DIR # 自动化自检（截图 + 热键 + 配置回环）
python -m crosshair_gpu --reset        # 删除配置，恢复默认
```

---

## 3. 热键（后台全局生效，游戏内也可用）

| 热键 | 功能 |
|---|---|
| `Ctrl+F10` | 打开 / 关闭设置窗口 |
| `Ctrl+F12` | 退出程序 |
| `F2` | 显示 / 隐藏准星 |
| `F3` | 显示 / 隐藏压枪轨迹 |
| `F4` | 切换当前编辑的准星（多准星时） |
| `F5` | 压枪轨迹前进一步（练习用） |
| `F9` | 重新载入配置文件 |

热键可在 **设置 → 热键** 中点击后直接按新组合键修改（与 C# 版一致，默认值相同）。

---

## 4. 界面说明

左侧 6 个页面：

1. **准星** — 形状（十字 / 十字描边 / 方块 / 圆形）、颜色、粗细、长度、间隙、不透明度、描边、CS2 T 型（隐藏上臂）；右侧实时预览（可缩放、四种背景）。
2. **中心点** — 圆点 / 十字 / 方块、大小、颜色、不透明度、描边。
3. **CS2** — 与游戏内 `cl_crosshair*` 一一对应，见第 5 节。
4. **压枪** — 33 把武器的弹道 + 压枪路径，可叠加到屏幕上（位置、缩放、透明度、发数可调）。
5. **多准星** — 同时启用多个准星，各自偏移 / 缩放 / 名称；主准星固定在屏幕中心并与 C# 版共享配置。
6. **设置** — 热键、对齐网格 / 屏幕中心标记 / 安全区框、语言（中文/English）、强调色、配置文件路径与导入、GPU 信息、启动耗时。

所有修改 **自动保存**（0.5 秒防抖），也可点右上「保存」。窗口可拖动（标题栏）、最小化、关闭。

---

## 5. CS2 准星面板

支持两个时代，可一键切换（`当前版本` / `旧版参数`）：

* **当前版本（2026-09-22 起）**：[Valve 官方更新](https://www.counter-strike.net/newsentry/674006995886407685?l=english) 把准星改为**分辨率无关的像素单位**：
  `cl_crosshair_length`、`cl_crosshair_thickness`、`cl_crosshair_gap`、`cl_crosshaircolor_r/g/b/a`、
  `cl_crosshair_drawoutline`（0 关 / 1 完整 / 2 **半轮廓**）、`cl_crosshair_screen_height`（基准分辨率）、
  `cl_crosshairstyle` 0–9（新增 *Static Square*、*Static Quadrant*，默认 *Dynamic Quad*）。
* **旧版参数**：`cl_crosshairsize`、`cl_crosshairthickness`、`cl_crosshairgap`、`cl_crosshairalpha`、`cl_crosshaircolor 0–5`、`cl_crosshairusealpha` 等。

功能：

* 编辑后 **实时预览**（按 `基准像素高度` 自动换算成屏幕像素，与游戏内尺寸一致）。
* **复制控制台命令** → 生成可直接粘贴进 CS2 控制台 / `autoexec.cfg` 的 `cl_crosshair… "值"` 列表。
* **粘贴 CS2 配置** → 从剪贴板里的 autoexec 文本中解析所有 `cl_crosshair*` 参数。
* **应用到准星** → 把 CS2 参数换算成本软件的原生准星（形状/长度/粗细/间隙/颜色/透明度/描边/中心点/T 型）。
* **职业选手预设**（含分享代码）：NiKo、s1mple、ZywOo、ropz、device、donk、m0NESY、Valve 默认（动态四方）、Valve 像素示例（1/8/4）等。

> 说明：CS2 的动态扩散（`cl_crosshair_dynamic_*`）与「半轮廓」在原生准星模型里没有对应项，
> 面板会照常保存这些参数（写入配置文件），但预览按静态准星绘制。

---

## 6. 多准星

在 **多准星** 页「添加准星」即可再增加一个，勾选启用后会**同时**绘制在覆盖层上：

* 每个准星拥有完整的 18 项原生参数 + 独立 `offset_x / offset_y / scale`；
* **主准星**（第一个）始终位于屏幕中心，并且就是 `crosshair_config.json` 顶层的 18 个键。
  文件开头仍是那 18 个准星键；
* 其余准星保存在同一个文件的 `profiles` 数组里（C# 版会忽略它，不影响使用）。

---

## 7. 枪械压枪弹道

* 数据来源：[DMarket — CS2/CS:GO Spray Patterns](https://dmarket.com/blog/csgo-spray-patterns/) 的逐发弹道图，
  由 `tools/extract_spray_patterns.py` 自动提取（识别每一帧新出现的弹孔、按出现顺序排列、归一化），
  共 **33 把武器**（AK-47、M4A4、M4A1-S、AUG、Galil、SG553、FAMAS、MP9、MP7、UMP-45、P90、MAC-10、
  Glock、USP-S、P250、Deagle、Tec-9、CZ75、Five-SeveN、M249、Negev、G3SG1、SCAR-20、XM1014…）。
* 渲染：**计算着色器**（GL 4.3 compute）在 GPU 上做 Catmull-Rom 样条插值，得到平滑轨迹并直接作为
  实例化顶点数据绘制。每次换武器/发数只更新一次 GPU 缓冲，CPU 不做任何逐帧插值。
* 屏幕叠加：橙色 = 弹孔轨迹（准星向右下的偏移规律），蓝色 = 对应的**压枪方向**。
  可调位置、缩放、透明度、显示发数；`F3` 开关，`F5` 逐发前进，适合练习压枪节奏。

---

## 8. 性能（本机实测：i7 + RTX 3060 Laptop，2880×1620 @175%）

| 指标 | 数值 |
|---|---|
| 启动到准星上屏 | **0.26–0.42 s**（首次/冷缓存取上限；C# WPF 版同机实测 **1.70 s**）→ 快约 **4–6 倍** |
| 首帧渲染 | **3–11 ms** |
| 打开设置窗口（含 4096×2048 字体图集上传） | 0.10–0.20 s（懒加载，仅第一次） |
| 空闲态 | 0 帧渲染 → **0% GPU / ≈0% CPU** |
| 单帧 GPU 提交 | 1 个全屏窗口 + 每个准星 1 次实例化绘制（约 2 万个像素） |
| **Linux 实测**（VMware 中 Kubuntu 26.04 / XWayland / SVGA3D 虚拟 GPU） | 准星上屏 **239–299 ms**，首帧 22–55 ms，设置窗口 105 ms，`alpha-surface=True`，GPU 计算着色器可用 |

启动耗时由三部分构成，且都是驱动层的一次性成本：
`glfw.init` 13 ms → 首次创建 GL 窗口/加载 NVIDIA 驱动 **≈ 210 ms** → moderngl 上下文 36 ms → 首帧 8 ms。
界面、字体、压枪数据、CS2 数据全部**懒加载**，不占用准星上屏时间。

---

## 9. 设置文件兼容性（核心承诺）

**同一个文件**：`crosshair_config.json`，默认与启动器同目录（首次运行若发现 C# 版配置会自动导入一份）。

* 顶层就是 C# `CrosshairConfig.cs` 的 18 个属性，**名称、类型、顺序、格式完全一致**；
* 本程序追加的功能只写进**额外的顶层键**（`profiles` / `hotkeys` / `overlay` / `spray` / `cs2` / `ui`），
  并且**只在偏离默认值时才写入**。所以「只用原生功能」的配置与 C# 版输出**逐字节相同**；
* 读取时**保留未知键**，C# 版写入的文件不会丢失本程序的设置（另见
  [`docs/SETTINGS_COMPAT.md`](docs/SETTINGS_COMPAT.md) 的备份恢复机制）。

验证命令（无需 GPU）：

```bash
python tools/verify_settings_compat.py "D:/my programs/KL外置准星_C#/bin/Release/net8.0-windows/win-x64/crosshair_config.json"
```

---

## 10. 故障排查

| 现象 | 处理 |
|---|---|
| 准星不显示 | 游戏是否 **全屏独占**？请改用「全屏窗口化 / 无边框」；覆盖层无法覆盖独占全屏。 |
| 准星不显示（F2 按了没反应） | 看日志确认热键是否被其它软件占用；在「设置 → 热键」里改成别的组合。 |
| 透明背景变成黑色 | 窗口透明度依赖桌面合成：Windows 需开启 DWM（默认开启）；Linux 需合成窗口管理器。 |
| 提示「未检测到 NVIDIA GPU」 | 双显卡笔记本请在 *NVIDIA 控制面板 → 管理 3D 设置 → 程序设置* 里把 Python/`pythonw.exe` 设为「高性能 NVIDIA 处理器」；Linux 用 `prime-run`。 |
| 启动即退出 | 查看日志 `%LOCALAPPDATA%\KLCrosshairGPU\log.txt`（Linux：`~/.local/state/kl-crosshair-gpu/log.txt`）。 |
| CS2 里尺寸对不上 | 在 CS2 面板把 `基准像素高度` 改成你在游戏里使用的分辨率高度（如 1080 / 1440）。 |
| 想完全恢复默认 | 删除 `crosshair_config.json`，或 `--reset`。 |

---

## 11. 目录结构

```
KL外置准星_GPU_py/
  run_windows.cmd / install_windows.cmd     Windows 启动与安装
  run_linux.sh    / install_linux.sh        Linux   启动与安装
  requirements.txt                          运行时依赖（moderngl, glfw）
  crosshair_config.json                     设置文件（与 C# 版通用）
  crosshair_gpu/                            程序主体
    main.py __main__.py app.py              入口、参数、生命周期、热键
    compat.py config.py                     设置文件兼容层 / 扩展配置
    overlay.py crosshair_gl.py effects_gl.py  覆盖层与 GPU 着色器
    spray.py spray_gpu.py                   弹道数据 + GPU 计算着色器
    cs2.py cs2_cvars.py                     CS2 参数模型 / 数据表
    presets.py                              原生准星预设
    platform_win.py platform_linux.py       平台：透明/置顶/点击穿透/热键/剪贴板
    gl_windows.py                           GLFW 窗口 + moderngl 上下文
    ui/                                     即时模式 GPU 界面
      painter.py widgets.py icons.py font.py strings.py theme.py preview.py
      app_ui.py settings_window.py
  assets/                                   字体 SDF 图集、图标、弹道数据
  tools/                                    构建工具（烘焙字体、提取弹道、兼容性校验、截图）
  docs/                                     架构、兼容性说明、CS2 调研、项目简报
```

---

## 12. 开发

```bash
# 重新烘焙 SDF 字体图集（改动 ui/strings.py 后必须执行）
python tools/bake_font_atlas.py

# 重新提取武器弹道
python tools/extract_spray_patterns.py

# 界面离屏渲染（无需窗口，逐个页面出图，便于调 UI）
python dev/render_pages.py crosshair cs2 spray multi settings dot

# 校验与 C# 版的设置文件互通
python tools/verify_settings_compat.py "<C# 的 crosshair_config.json>"

# 完整自检（截图 + 热键 + 配置回环）
python -m crosshair_gpu --selftest out_dir
```

运行时依赖只有 **moderngl + glfw**；字体图集与弹道数据都是**构建期**产物，运行期不需要
Pillow / numpy / 任何字体库。

细节见 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)（渲染管线、为何能「完全不经过 CPU」）
与 [`docs/SETTINGS_COMPAT.md`](docs/SETTINGS_COMPAT.md)（设置文件契约）。

---

## 13. 已知限制

* 覆盖层无法覆盖 **全屏独占** 游戏（与 C# 版相同，需要用无边框全屏）。
* CS2 的**动态扩散 / 半轮廓 / 四角准星**在原生准星模型中没有等价项（参数会保存，预览按静态绘制）。
* 压枪弹道来自公开图示的自动提取，属**练习参考**，不等于逐帧精确的游戏内弹道。
* Linux 需要 X11/XWayland + 合成管理器；Wayland 原生会话暂不支持点击穿透。
* Linux **已实测通过**（见第 14 节）：VMware 中的 Kubuntu 26.04（KDE Wayland + XWayland、SVGA3D 虚拟 GPU）跑通全部功能；Wayland 原生会话不支持点击穿透，必须走 XWayland。

---

## 14. Linux 实测验证（VMware Kubuntu 26.04 LTS）

在 VMware Workstation 的 **Kubuntu 26.04（KDE，Wayland 会话 + XWayland，虚拟机 SVGA3D 显卡）**
里做了完整的真机验证（脚本：`dev/vm_verify.sh`、`dev/vm_live.sh`，可复现）：

| 项目 | 结果 |
|---|---|
| 依赖安装 | Python 3.14.4 + venv + `pip install moderngl glfw` 全自动完成 |
| 单元测试 | **43/43 通过** |
| 设置文件兼容 | **8/8 通过**（含与 C# 文件逐字节回环）。顺带修掉一个跨平台差异：Windows 写 CRLF、Linux 写 LF 会让同一文件回环不一致 → 现在保存时保留原文件的换行风格 |
| GLFW / GL 后端 | `glfw: initialised on x11`（XWayland），GL 4.3 core，`alpha-surface=True`，计算着色器可用 |
| 准星覆盖层（只开准星） | **上屏 239 ms**，首帧 22 ms；准星正确绘制在 Kubuntu 桌面正中，**真透明**（下方对话框文字可透过覆盖层看到，见下图） |
| 设置窗口 | 105 ms 打开；圆角、透明、六页布局与 Windows **像素级一致**，`dev/linux_result/*/page_*.png` 是 Linux 上同一套 GPU 管线离屏渲染的结果 |
| 全局热键 / 剪贴板 | `XQueryKeymap` 轮询正常（`key_layout_ok: True`）；xclip 读写成功 |
| 屏幕适配 | 发现并修复：175% 缩放下 1180×800 面板超出 1339 高的工作区 → 现在按工作区自动缩放 UI（1.444×，窗口 1779×1230） |

![Linux：准星覆盖层（桌面文字透过它可见）](docs/screenshots/linux_overlay.png)

![Linux：设置窗口（圆角透明，与 Windows 一致）](docs/screenshots/linux_settings.png)

> 测试虚拟机没有 NVIDIA 显卡（显示 `SVGA3D`），因此界面顶部正确显示了
> 「未检测到 NVIDIA GPU」提示；真实 NVIDIA 机器上会显示「NVIDIA GPU 渲染」。

### 自动跟随游戏内武器

开启「压枪 → 自动跟随游戏内武器」后，程序通过 CS2 官方的 **Game State Integration**
接收游戏状态（本地 127.0.0.1:31337），你换哪把枪就自动切成哪把枪的弹道；
手持刀 / 手雷 / C4 等没有弹道的物品时**只显示准星、不显示轨迹**。

首次运行会自动在 CS2 目录写入配置：
...\Counter-Strike Global Offensive\game\csgo\cfg\gamestate_integration_klcrosshair.cfg
（若没找到游戏目录，面板上会出现「写入 CS2 配置」按钮，指到 csgo\cfg 目录即可）。
CS2 需要在启动时加载该配置，改动后重启游戏一次生效。

### 宽高比与全屏

* 「画面比例」默认 **自动**：按显示器宽高比（16:9 / 16:10 / 21:9 / 5:4）自动换算。
* 弹道大小按**游戏画面实际占用的高度**换算：16:10 显示器跑 16:9（上下黑边）时按 1080 算，
  跑 4:3 拉伸时按整屏算并且横向 ×1.2。这正是 16:10 笔记本最常见的错位原因，已修正。
* 独占全屏下任何桌面覆盖层都无法绘制；程序会检测并提示，可用「一键修复全屏显示」
  重新开启 CS2 的全屏优化（重启游戏生效），或直接改成无边框窗口模式。

---

## 15. 常见问题（FAQ）

### 为什么不做「自动压枪」？

本程序是**外部绘制工具**：不读游戏内存、不注入进程、不修改游戏文件、不模拟输入（见 NOTICE.md）。

真正意义上的自动压枪需要读取武器/弹药状态并模拟鼠标移动，**必然**要读内存或注入输入，
既违反上述边界，也会触发 VAC / FACEIT 等反作弊。

现有的是**压枪弹道显示**：用计算着色器绘制 33 把武器的弹道轨迹，供练习时参考，不代玩家操作。
所以这不是遗漏，是刻意的边界。

### Linux 上界面字体模糊、错字或出现方块？

先确认 `scipy` 已安装，再重新烘焙：

```bash
pip install -r requirements-dev.txt
python tools/bake_font_atlas.py
```

1.0.4 之前的版本在缺少 `scipy` 时会静默回退到错误的距离变换实现，产出损坏的字形图集；
现在缺少 `scipy` 会打印提示，烘焙末尾还有质量断言（MAE > 0.05 或 IoU < 0.90 即失败）。

---

## 从源码运行（克隆仓库后）

仓库里**不含**字体图集（它由系统字体烘焙而来，见 NOTICE.md），所以第一次运行前要先生成一次：

`ash
python -m venv .venv
# Windows: .venv\Scripts\activate     Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt          # 运行程序只需要这两个包
pip install -r requirements-dev.txt      # 烘焙字体图集 / 生成图标时需要
python tools/bake_font_atlas.py          # 生成 assets/font_atlas.bin / .json
python -m crosshair_gpu                  # 启动
`

Windows 用户也可以直接双击 install_windows.cmd（会自动建环境、离线装依赖、
烘焙图集）再运行 KL准星.exe（exe 由 	ools/launcher.cs 用系统自带的 csc 编译）。

## 许可证与免责声明

* **代码**：MIT（见 LICENSE）。
* **第三方素材**：弹道数据来自公开图表的测量结果；字体图集由**本机**系统字体烘焙，
  不再分发。详见 NOTICE.md。
* **本项目不是 Valve 官方软件**，未获得任何反作弊系统（VAC / FACEIT / ESEA）的白名单。
  它不读内存、不注入进程、不修改游戏文件、不模拟输入。
* **不要在第三方对战平台或正式比赛使用覆盖层工具**，相关风险与后果由使用者承担。
* 作者不对使用本软件造成的账号处罚、封禁或其他损失负责。
