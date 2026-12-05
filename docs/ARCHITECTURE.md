# 架构说明（Architecture）

## 1. 一句话总结

**两个 GLFW 窗口 + 两个 OpenGL 4.3 上下文**：一个全屏透明、点击穿透、置顶的**覆盖层**绘制准星/网格/压枪轨迹；
一个**设置窗口**绘制即时模式 GPU 界面。所有可见像素都来自片元着色器，CPU 只负责每帧提交极少量绘制调用。

```
                 ┌─────────────────────────── 进程 ───────────────────────────┐
                 │                                                            │
  NVIDIA GPU     │  overlay window (2880×1620, transparent, click-through)    │
  ─────────      │    ├─ crosshair shader   (SDF 十字/方块/圆/描边/中心点/T)   │
  OpenGL 4.3     │    ├─ grid shader        (对齐网格 / 中心标记 / 安全区)     │
                 │    └─ spray compute + instanced draw (压枪轨迹)             │
                 │                                                            │
                 │  settings window (frameless, rounded, transparent)         │
                 │    ├─ painter:   instanced rounded-rect SDF (阴影/描边/渐变)│
                 │    ├─ text:      SDF 字体图集 (单个 8-bit 纹理)             │
                 │    ├─ lines:     胶囊 SDF (矢量图标)                        │
                 │    ├─ hsv:       HSV 取色器                                 │
                 │    └─ preview:   复用覆盖层的着色器（像素级一致的预览）      │
                 └────────────────────────────────────────────────────────────┘
```

## 2. 为什么是「完全 GPU」而不是「看起来像 GPU」

| 常见做法 | 本程序 |
|---|---|
| WPF/WinForms 画准星 + `AllowsTransparency`（C# 原版） | — |
| `WS_EX_LAYERED` + `UpdateLayeredWindow`（CPU 合成，需要把像素从 GPU 拷回内存） | ❌ 不使用 |
| `SetLayeredWindowAttributes` 色键透明（无抗锯齿、边缘发黑） | ❌ 不使用 |
| 用 CPU 画布绘制 UI，再上传纹理 | ❌ 不使用 |
| **DWM `DwmExtendFrameIntoClientArea(-1)` + GL 表面 alpha**（Windows） | ✅ 使用 |
| **带 alpha 的 GLX visual + 合成器**（Linux/X11） | ✅ 使用 |

Windows 上的关键验证（`dev/probe6.py` 场景矩阵）：把已知的预乘 alpha 颜色写进 GL 表面，
再截屏测量最终混合结果，得到 `out = surface.rgb + (1 - surface.a) * desktop`
—— 即 **DWM 把窗口表面当作预乘 alpha 合成**。因此整条管线统一使用预乘 alpha：
`glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA)`，着色器输出 `vec4(rgb*a, a)`。
没有回读、没有 CPU 逐像素处理、没有 `glReadPixels`。

静态内容只在参数变化时重绘（`Overlay.dirty`），所以空闲时：

* GPU：0 次提交（DWM 复用上一帧表面）
* CPU：仅 33–50 Hz 的 `GetAsyncKeyState` 轮询（<0.05%）

## 3. 模块图

```
main.py            参数解析、异常兜底、日志
  └─ app.py        生命周期：config → overlay → 首帧 → (懒加载) settings UI → 事件循环 / 热键 / 防抖保存
       ├─ config.py     AppConfig：主准星(18键) + 额外准星 + 热键/覆盖层/压枪/CS2/UI 扩展段
       │    └─ compat.py   C# 兼容序列化（顺序/缩进/CRLF/无尾换行/未知键保留）
       ├─ overlay.py     覆盖层窗口
       │    ├─ crosshair_gl.py   准星 SDF 着色器（几何与 C# 版逐项对应）
       │    ├─ effects_gl.py     网格 / 中心标记 / 安全区
       │    └─ spray_gpu.py      计算着色器样条插值 + 实例化 SDF 点
       ├─ gl_windows.py   GLFW 窗口 / moderngl 上下文 / 显示器信息
       ├─ platform_*.py   透明、置顶、点击穿透、全局热键轮询、剪贴板、图标
       └─ ui/            设置界面（见下）
```

### UI 层

| 文件 | 职责 |
|---|---|
| `ui/painter.py` | 4 个 GL 程序：**shape**（实例化圆角矩形/阴影/边框/渐变）、**text**（SDF 字形）、**line**（胶囊，用于矢量图标）、**hsv**（取色器）；批处理 + 裁剪栈 |
| `ui/font.py` | 读取烘焙好的 SDF 图集（`KLFA` 二进制 + JSON 度量），文本度量/省略/换行 |
| `ui/widgets.py` | 即时模式控件：开关、滑块、分段选择、按钮、颜色选择器、下拉框、按键捕获、滚动区、Toast；每个控件按 id 保存交互/动画状态 |
| `ui/icons.py` | 用 GPU 图元绘制的矢量图标（无图标字体、无贴图） |
| `ui/app_ui.py` | 六个页面 + 标题栏/侧边栏布局（与窗口无关，可在离屏基准里渲染，便于调试） |
| `ui/settings_window.py` | 无边框透明圆角窗口、输入、拖动、首帧呈现、与覆盖层的 z-order |
| `ui/preview.py` | 预览画布：复用覆盖层着色器 + 视口/裁剪，保证「预览 == 实际」 |

## 4. 关键实现细节

### 4.1 准星着色器（`crosshair_gl.py`）

* 输入：配置单位（像素），一次绘制一个准星的包围盒四边形。
* 距离场：`sd_box` / `sd_segment` 组合出 4 条臂、方块环、圆环、中心点（圆/十字/方块）与描边。
* 抗锯齿：`cov = clamp(0.5 - d/w, 0, 1)`，`w = 1/zoom`（缩放时仍是 1 个物理像素的过渡）。
* 图层合成在着色器内完成（描边 → 主体 → 中心点描边 → 中心点），输出预乘 alpha。
* 与 C# 的几何对应：十字臂 `[gap, gap+length]`、方块 `2*length` 宽高、圆半径 `length`、
  中心点半径 `center_dot_size`、十字点线宽 `max(1, size/2)`、中心点描边半径 `size+outline_thickness`。

### 4.2 压枪轨迹（`spray_gpu.py`）

1. CPU 只上传 N 个弹孔坐标（最多 120）到 SSBO；
2. **计算着色器**（`local_size_x=64`）对每段做 Catmull-Rom 采样（`u_sub=12`）并写入 mid/shots 两个 SSBO，
   同时支持 `u_mirror` 直接生成「压枪方向」镜像路径；
3. 实例化绘制直接把 SSBO 当作顶点属性读取，用一个圆形 SDF 片元着色器画点（轨迹点细、弹孔点粗）。
   → 换武器 / 改发数 / 拖动位置 = 一次 compute + 两次 draw，CPU 不做逐帧插值。

### 4.3 字体（`ui/font.py`, `tools/bake_font_atlas.py`）

* 构建期：FreeType 4× 超采样 → 精确欧氏距离变换 → `clamp(0.5 + d/(2·spread))` → 打包进 4096×2048。
* 运行期：一个 8-bit 纹理 + 每字形 4 个 vec4 实例数据。片元：`smoothstep(0.5±w, texel)`，
  `w = 0.25/(spread·px_per_texel)`（1 像素过渡）。
* 图集包含 510 个字形 × 2 字重（中文 + 拉丁 + 符号），`missing: []`。

### 4.4 启动顺序（为速度而设计）

1. `platform.init_process()`（DPI 感知）→ `glfw.init()`
2. 读取配置（<5 ms）
3. 创建覆盖层窗口 + 上下文 + 准星着色器 → **首帧**
4. 仅创建准星渲染器；网格/压枪渲染器**按需**创建（属性访问时）
5. 设置界面（字体图集 8 MB 上传、UI 着色器、预览器）在第一次 `Ctrl+F10` 时才创建

## 5. 测试与验证

| 工具 | 作用 |
|---|---|
| `tests/run_tests.py` | 纯逻辑单元测试（compat / config / cs2 / spray），无需 GPU 与窗口 |
| `tools/verify_settings_compat.py` | 与 C# 文件的逐字节回环校验 |
| `python -m crosshair_gpu --benchmark` | 启动耗时与 GPU 信息 |
| `python -m crosshair_gpu --selftest DIR` | 端到端：覆盖层截图、设置窗口截图、合成 F2 热键、配置回环 |
| `dev/render_pages.py` | 离屏渲染 6 个页面为 PNG（无窗口，调 UI 用） |
| `dev/probe6.py` | Windows 透明合成策略矩阵实验（**结论**见第 2 节） |

## 5.1 实机验证记录

| 环境 | 结果 |
|---|---|
| Windows 11 + RTX 3060 Laptop（NVIDIA 621.24） | 准星上屏 0.26–0.42 s，首帧 3–11 ms，`alpha-surface=True`，DWM 预乘 alpha 合成（`dev/probe6.py` 实测） |
| Kubuntu 26.04（VMware / KDE Wayland + XWayland / SVGA3D） | 准星上屏 239–299 ms，首帧 22–55 ms，设置窗口 105 ms，GL 4.3 core，计算着色器可用；透明/圆角/六页 UI 与 Windows 一致；43/43 测试 + 8/8 兼容性检查 |

## 6. 平台差异

| | Windows | Linux |
|---|---|---|
| 透明 | GL 表面 alpha + `DwmExtendFrameIntoClientArea(-1)` | GLFW `TRANSPARENT_FRAMEBUFFER`（ARGB visual）+ 合成器 |
| 点击穿透 | `WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE` | 空的 X Shape input region |
| 置顶 | `SetWindowPos(HWND_TOPMOST)` | EWMH `_NET_WM_STATE_ABOVE`（属性 + ClientMessage） |
| 不进任务栏 | `WS_EX_TOOLWINDOW` | `_NET_WM_STATE_SKIP_TASKBAR` / `SKIP_PAGER` |
| 全局热键 | `GetAsyncKeyState` 轮询 | `XQueryKeymap` 轮询 |
| 后端选择 | 只有 WGL | pyglfw 的 wheel 内含 X11/Wayland 两套库，按 `XDG_SESSION_TYPE` 选择；本程序强制 `PYGLFW_LIBRARY_VARIANT=x11`（Wayland 桌面经 XWayland 运行），否则无法定位窗口/置顶/点击穿透 |
| 剪贴板 | user32 剪贴板 API | `xclip` / `xsel` / `wl-copy` |
| 圆角 | `DwmSetWindowAttribute(DWMWA_WINDOW_CORNER_PREFERENCE)` + 自绘圆角 | 自绘圆角（合成器透明） |
