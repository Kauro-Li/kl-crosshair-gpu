# 设置文件兼容性契约（C# 版 ↔ Python/GPU 版）

本文档定义 `crosshair_config.json` 的**唯一权威格式**。两个程序（原 C#/WPF 版与本次
Python/GPU 重写版）共用同一个文件，**互相读写、互不破坏**。

---

## 1. 顶层 18 个键（必须完全一致）

来源：`KL外置准星_C#/CrosshairConfig.cs`（`System.Text.Json.Serialization.JsonPropertyName`）。

| 键 | 类型 | 默认值 | 含义 / 单位 |
|---|---|---|---|
| `enabled` | bool | `true` | 是否显示准星 |
| `style` | string | `"cross"` | `cross` / `cross_outline` / `square` / `circle` |
| `color` | string | `"#00FF00"` | 主色 `#RRGGBB`（大小写原样保留） |
| `thickness` | int | `2` | 线宽（屏幕像素） |
| `length` | int | `20` | 臂长（屏幕像素） |
| `gap` | int | `0` | 中心到臂起点的间隙（像素） |
| `outline` | bool | `false` | 是否描边 |
| `outline_color` | string | `"#000000"` | 描边色 |
| `outline_thickness` | int | `1` | 描边宽度（像素） |
| `transparency` | int | `255` | 主元素 alpha（0–255，255 不透明） |
| `center_dot` | bool | `false` | 是否绘制中心点 |
| `center_dot_style` | string | `"circle"` | `circle` / `cross` / `square` |
| `center_dot_size` | int | `4` | 中心点半径（像素） |
| `center_dot_color` | string | `"#FF0000"` | 中心点颜色 |
| `center_dot_outline` | bool | `false` | 中心点描边 |
| `center_dot_outline_color` | string | `"#000000"` | 中心点描边色 |
| `center_dot_outline_thickness` | int | `1` | 中心点描边宽度 |
| `center_dot_transparency` | int | `255` | 中心点 alpha（0–255） |

### 1.1 字节级格式（与 C# `JsonSerializer` 完全一致）

```
{
  "enabled": true,
  "style": "square",
  ...
  "center_dot_transparency": 200
}
```

* 缩进 **2 个空格**
* Windows 上换行 **CRLF**（`\r\n`），Linux 上 `\n`
* **写回时保留原文件的换行风格**：加载时检测、保存时沿用，所以「C# 写的文件在 Linux 上打开再保存」也逐字节不变（`compat.detect_newline()`；Linux 实测时发现并修复）
* **文件末尾没有换行**
* 键顺序 = 上表顺序（含 `System.Text.Json` 的 `PropertyNamingPolicy = null` 语义）
* 无 BOM；读取时容忍 BOM（C# 写出的文件没有 BOM）

`crosshair_gpu/compat.py` 的 `load_native()` / `dump_native()` 实现了这一契约：
**读取 C# 文件 → 原样写回 = 逐字节相同**（`tests/test_compat.py` 与
`tools/verify_settings_compat.py` 都对此有断言）。

### 1.2 单位为「屏幕物理像素」

C# 版在 WPF（DIP）里除以 DPI 缩放来保证最终物理像素尺寸；本版直接按物理像素绘制，
所以同一个配置文件在两个程序里的**实际像素大小一致**。

---

## 2. 扩展键（仅 Python/GPU 版使用，C# 版忽略）

`System.Text.Json` 默认忽略未知属性，所以下面这些键对 C# 版**完全无害**；
并且它们**只在偏离默认值时才写入**，因此纯原生配置与 C# 输出保持逐字节一致。

| 键 | 类型 | 何时写入 | 内容 |
|---|---|---|---|
| `profiles` | array | 有额外准星时 | 额外准星数组，每项 = `id` / `name` / `enabled` / `offset_x` / `offset_y` / `scale` + 上述 18 个键 |
| `active_profile` | int | ≠ 0 时 | 当前编辑的准星序号 |
| `hotkeys` | object | 改了热键时 | `open_settings` / `quit` / `toggle_crosshair` / `toggle_spray` / `next_profile` / `spray_step` / `reload` |
| `overlay` | object | 改了覆盖层辅助功能时 | `visible` / `grid` / `grid_step` / `grid_alpha` / `center_marker` / `safe_zone` |
| `spray` | object | 改了压枪设置时 | `weapon` / `show` / `scale` / `offset_x` / `offset_y` / `opacity` / `bullets` / `trail` / `compensation` / `animated` |
| `cs2` | object | 改过 CS2 参数时 | `{ "cvars": { "cl_crosshair_length": 8, ... }, "preset": "niko" }` |
| `ui` | object | 改了外观/界面状态时 | `accent` / `language` / `scale` / `tab` / `preview_zoom` / `window` / `preview_style` |
| `t_style` | bool | 开启 CS2 T 型时 | 隐藏上臂（追加在 18 键之后） |

另外**保留未知键**：读取时任何不认识的顶层键都会原样写回，避免信息丢失。

### 2.1 额外准星示例

```json
{
  "profiles": [
    {
      "id": "9f3a1c2b", "name": "副准星", "enabled": true,
      "offset_x": 320, "offset_y": 0, "scale": 1.0,
      "enabled": true, "style": "circle", "color": "#FF3B30",
      "thickness": 2, "length": 60, "gap": 0,
      "...": "其余 12 个原生键"
    }
  ]
}
```

> 注意：额外准星条目里同时含「放置参数」与「18 个原生键」。主准星永远是**顶层 18 键**，
> 也是唯一会被 C# 版看到和修改的准星。

---

## 3. 双向兼容的实际规则

| 场景 | 行为 |
|---|---|
| C# 写 → 本版读 | 完整还原；未知键保留；缺失键取默认值；类型不符时按 C# 语义回退默认值（不崩溃） |
| 本版写 → C# 读 | C# 只读 18 个键 → 完全正常；`crosshair_config.json` 结构不变 |
| **C# 覆盖保存**（只有 18 键） | 本版启动时检测到「扩展段丢失」，会尝试从同目录的 `crosshair_config.gpu-backup.json`（每次保存时自动写）恢复扩展段；**仅当 18 个共享键仍与备份一致时**才恢复，避免把用户后来在 C# 里改过的准星顶掉 |
| 首次运行 | 本版目录下没有配置、但检测到 C# 版配置 → **自动导入一份**到本版目录（不修改 C# 的文件） |
| 想手动同步 | 设置 → 配置 → **导入 C# 版配置**（自动找原版 `bin/Release/net8.0-windows/win-x64/crosshair_config.json`） |

---

## 4. 校验方式

```bash
# 1) 逐字节回环 + 结构检查（不需要 GPU）
python tools/verify_settings_compat.py "<C# 的 crosshair_config.json>"

# 2) 单元测试
python tests/run_tests.py

# 3) 程序内自检（含配置回环）
python -m crosshair_gpu --selftest out_dir
```

`verify_settings_compat.py` 输出示例：

```
[PASS] byte-identical round trip (480 bytes)
[PASS] 18 keys present, correct order and types
[PASS] defaults reproduce the C# writer output
[PASS] extended sections are appended only when non-default
[PASS] unknown keys preserved
```
