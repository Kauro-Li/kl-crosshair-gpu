"""All user visible strings (Chinese primary, English secondary).

The font atlas is baked from this module, so every character used anywhere in
the UI has to appear here.
"""
from __future__ import annotations

STRINGS = {
    # ---- shell ------------------------------------------------------
    "app_title": ("KL 外置准星", "KL Crosshair"),
    "app_subtitle": ("GPU 渲染的通用准星覆盖层", "GPU rendered crosshair overlay"),
    "gpu_chip_nvidia": ("NVIDIA GPU 渲染", "NVIDIA GPU"),
    "gpu_chip_amd": ("AMD GPU 渲染", "AMD GPU"),
    "gpu_chip_intel": ("Intel GPU 渲染", "Intel GPU"),
    "gpu_chip_other": ("GPU 渲染", "GPU"),
    "gpu_chip_software": ("软件渲染（无 GPU 加速）", "Software rendering"),
    "gpu_ok": ("NVIDIA GPU 渲染", "NVIDIA GPU rendering"),
    "gpu_warn": ("未检测到 NVIDIA GPU", "No NVIDIA GPU detected"),
    "nav_crosshair": ("准星", "Crosshair"),
    "nav_dot": ("中心点", "Center dot"),
    "nav_cs2": ("CS2", "CS2"),
    "nav_spray": ("压枪", "Spray"),
    "nav_multi": ("多准星", "Multi"),
    "nav_settings": ("设置", "Settings"),
    "nav_about": ("关于", "About"),
    "minimize": ("最小化", "Minimize"),
    "close": ("关闭", "Close"),
    "hide": ("隐藏", "Hide"),
    "crosshair_on": ("准星已显示", "Crosshair shown"),
    "crosshair_off": ("准星已隐藏", "Crosshair hidden"),
    "advanced": ("高级设置", "Advanced"),
    "adv_size_defaults": ("恢复默认大小", "Default sizes"),
    "adv_global_scale": ("屏幕高度占比", "Screen height"),
    "adv_weapon_scale": ("当前武器微调", "This weapon"),
    "adv_weapon_offset": ("当前武器位置", "This weapon position"),
    "adv_offset_hint": ("这把枪的弹道整体偏移（px），只影响当前武器",
                        "Position nudge for this weapon only (px)"),
    "adv_mirror": ("左右镜像", "Mirror X"),
    "spray_trail_color": ("轨迹颜色", "Trail colour"),
    "spray_shot_color": ("弹点颜色", "Shot colour"),
    "spray_trail_width": ("轨迹线宽", "Trail width"),
    "spray_shot_size": ("弹点大小", "Shot size"),
    "spray_line_style": ("连线样式", "Line style"),
    "style_dotted": ("点线", "Dotted"),
    "style_solid": ("实线", "Solid"),
    "style_dots": ("只有弹点", "Shots only"),
    "style_hidden": ("不显示", "Hidden"),
    "adv_anchor": ("锚点", "Anchor"),
    "adv_anchor_first": ("首发在准星", "First shot"),
    "adv_anchor_mean": ("整体居中", "Centred"),
    "adv_show_anchor": ("显示锚点标记", "Show anchor"),
    "adv_anchor_tip": ("对准游戏准星：锚点标记应与游戏准星重合，不重合就用上面 X/Y 调",
                       "Align with the game: the anchor marker must sit on the game crosshair"),
    "adv_reset": ("恢复 1.00", "Reset 1.00"),
    "adv_adjusted": ("已单独调整：%s", "Adjusted: %s"),
    "adv_no_adjust": ("所有武器都使用全局大小", "All weapons use the global size"),
    "spray_aspect": ("画面比例", "Aspect"),
    "aspect_auto": ("自动（跟随显示器）", "Auto (monitor)"),
    "aspect_16_9": ("16:9", "16:9"),
    "aspect_16_10": ("16:10", "16:10"),
    "aspect_21_9": ("21:9", "21:9"),
    "aspect_4_3s": ("4:3 拉伸", "4:3 stretched"),
    "aspect_4_3b": ("4:3 黑边", "4:3 bars"),
    "aspect_5_4": ("5:4 拉伸", "5:4 stretched"),
    "spray_calibrate": ("对着墙校准：调「轨迹缩放」直到弹道和真实弹孔重合",
                        "Calibrate on a wall: tune the scale until the trail matches "
                        "the bullet holes"),
    "spray_auto_weapon": ("自动跟随游戏内武器", "Follow game weapon"),
    "gsi_live": ("游戏武器：%s（%s）", "Game weapon: %s (%s)"),
    "gsi_none": ("未收到 CS2 数据 · 使用手动选择", "No CS2 data - manual pick"),
    "gsi_nopattern": ("%s 没有压枪轨迹 · 只显示准星",
                       "%s has no spray pattern - crosshair only"),
    "fix_fullscreen_btn": ("一键修复全屏显示", "Fix fullscreen"),
    "fix_fullscreen_bad": ("CS2 关闭了「全屏优化」→ 全屏时准星无法显示",
                           "CS2 has fullscreen optimizations off - overlay hidden"),
    "fix_fullscreen_ok": ("全屏运行中 · 准星正常覆盖", "Fullscreen OK"),
    "fix_fullscreen_info": ("独占全屏下不显示 → 改用无边框窗口，或点右侧修复",
                            "Not visible in exclusive fullscreen - use borderless or fix"),
    "gsi_setup": ("写入 CS2 配置", "Install CS2 config"),
    "gsi_missing": ("未找到 CS2 文件夹，武器跟随不可用",
                     "CS2 folder not found - weapon follow unavailable"),
    "spray_size_px": ("整条弹道当前高度：%d px（屏幕高 %d px），直接拖动滑块调整",
                       "Current pattern height: %d px on a %d px tall screen -- drag the slider"),
    "footer_hint": ("F2 显示/隐藏准星 · Ctrl+F10 设置 · Ctrl+F12 退出",
                    "F2 crosshair · Ctrl+F10 settings · Ctrl+F12 quit"),
    # ---- common -----------------------------------------------------
    "enable": ("启用", "Enabled"),
    "enabled": ("已启用", "Enabled"),
    "disabled": ("已关闭", "Disabled"),
    "style": ("样式", "Style"),
    "color": ("颜色", "Colour"),
    "thickness": ("粗细", "Thickness"),
    "length": ("长度", "Length"),
    "gap": ("间隙", "Gap"),
    "transparency": ("不透明度", "Opacity"),
    "outline": ("描边", "Outline"),
    "outline_color": ("描边颜色", "Outline colour"),
    "outline_thickness": ("描边宽度", "Outline width"),
    "size": ("大小", "Size"),
    "apply": ("应用", "Apply"),
    "reset": ("重置", "Reset"),
    "save": ("保存", "Save"),
    "cancel": ("取消", "Cancel"),
    "preview": ("预览", "Preview"),
    "zoom": ("缩放", "Zoom"),
    "add": ("添加", "Add"),
    "duplicate": ("复制", "Duplicate"),
    "delete": ("删除", "Delete"),
    "edit": ("编辑", "Edit"),
    "presets": ("预设", "Presets"),
    "copy": ("复制", "Copy"),
    "paste": ("粘贴", "Paste"),
    "import": ("导入", "Import"),
    "export": ("导出", "Export"),
    "copied": ("已复制到剪贴板", "Copied to clipboard"),
    "saved": ("设置已保存", "Settings saved"),
    "reloaded": ("配置已重新加载", "Configuration reloaded"),
    "language": ("语言", "Language"),
    "accent": ("强调色", "Accent colour"),
    "hotkeys": ("热键", "Hotkeys"),
    "none": ("无", "None"),
    "on": ("开", "On"),
    "off": ("关", "Off"),
    "px": ("像素", "px"),
    "percent": ("%", "%"),
    "seconds": ("秒", "s"),
    "milliseconds": ("毫秒", "ms"),
    "primary": ("主", "Main"),
    "ready": ("就绪", "Ready"),
    # ---- crosshair page --------------------------------------------
    "page_crosshair_sub": ("形状、颜色、尺寸与描边", "Shape, colour, size and outline"),
    "section_shape": ("形状与尺寸", "Shape and size"),
    "section_colors": ("颜色", "Colours"),
    "section_outline": ("描边", "Outline"),
    "t_style": ("CS2 T 型准星（隐藏上臂）", "CS2 T-style (hide top arm)"),
    "preview_bg": ("预览背景", "Preview background"),
    "bg_dark": ("暗色", "Dark"),
    "bg_light": ("亮色", "Light"),
    "bg_dust": ("沙色", "Dust"),
    "bg_grid": ("网格", "Grid"),
    "style_cross": ("十字", "Cross"),
    "style_cross_outline": ("十字描边", "Cross + outline"),
    "style_square": ("方块", "Square"),
    "style_circle": ("圆形", "Circle"),
    "dot_circle": ("圆点", "Dot"),
    "dot_cross": ("十字", "Cross"),
    "dot_square": ("方块", "Square"),
    "crosshair_tip": ("提示：准星以屏幕中心为基准绘制，游戏需使用与桌面相同的分辨率。",
                      "The crosshair is drawn around the screen centre; run the game at desktop resolution."),
    # ---- center dot page -------------------------------------------
    "page_dot_sub": ("准星正中的中心点", "The dot in the middle of the crosshair"),
    "enable_dot": ("启用中心点", "Enable center dot"),
    "dot_outline": ("中心点描边", "Center dot outline"),
    "dot_transparency": ("中心点不透明度", "Center dot opacity"),
    # ---- CS2 page ---------------------------------------------------
    "page_cs2_sub": ("与游戏内 cl_crosshair 参数一一对应", "Mirrors the in-game cl_crosshair settings"),
    "cs2_geometry": ("几何", "Geometry"),
    "cs2_appearance": ("外观", "Appearance"),
    "cs2_dynamic": ("动态与行为", "Dynamics"),
    "cs2_apply": ("应用到准星", "Apply to crosshair"),
    "cs2_copy": ("复制控制台命令", "Copy console commands"),
    "cs2_paste": ("粘贴 CS2 配置", "Paste CS2 config"),
    "cs2_pro_presets": ("职业选手预设", "Pro player presets"),
    "cs2_note": ("参数名称与取值范围遵循 CS2 控制台变量；应用后会换算为本软件的原生准星参数。",
                 "Names and ranges follow the CS2 console variables; applying converts them to the native crosshair."),
    "cs2_import_title": ("粘贴 autoexec 或控制台内容", "Paste autoexec or console output"),
    "cs2_share_code": ("CS2 分享代码", "CS2 share code"),
    "cs2_color_custom": ("自定义颜色", "Custom colour"),
    "cs2_color_index": ("颜色索引", "Colour index"),
    "cs2_style_label": ("准星类型", "Crosshair style"),
    "apply_done": ("已应用到准星", "Applied to crosshair"),
    # ---- spray page -------------------------------------------------
    "page_spray_sub": ("武器连发弹道与压枪补偿路径", "Weapon spray pattern and recoil compensation"),
    "weapon": ("武器", "Weapon"),
    "show_on_screen": ("在屏幕上显示", "Show on screen"),
    "spray_scale": ("轨迹缩放", "Path scale"),
    "spray_opacity": ("不透明度", "Opacity"),
    "offset": ("偏移", "Offset"),
    "trail": ("连接弹道", "Connect shots"),
    "compensation": ("显示压枪路径", "Compensation path"),
    "animate": ("动态演示", "Animate"),
    "mag_size": ("弹匣容量", "Magazine"),
    "offset_reset": ("偏移归零", "Reset offsets"),
    "shot_data_only": ("该枪弹道数据只有 %d 发（超出部分无数据）",
                        "only %d shots of chart data available"),
    "shot_count": ("显示发数", "Shots shown"),
    "spray_step": ("步进一发", "Next shot"),
    "no_pattern": ("该武器没有连发弹道", "This weapon has no spray pattern"),
    "pattern_source": ("数据来源：DMarket 弹道图示", "Pattern data: DMarket spray charts"),
    "compensation_hint": ("橙色为弹孔轨迹，蓝色为对应的压枪方向。",
                          "Orange is the bullet path, blue is the matching pull-down direction."),
    "spray_tip": ("轨迹叠加在屏幕中心下方，仅作为练习参考。", "The path is drawn below the screen centre as a practice reference."),
    # ---- multi page -------------------------------------------------
    "page_multi_sub": ("同时显示多个准星，各自独立设置", "Show several crosshairs at once, each with its own settings"),
    "primary_crosshair": ("主准星", "Primary crosshair"),
    "primary_note": ("与 C# 版本共用 crosshair_config.json 的前 18 项", "Shares the first 18 keys with the C# version"),
    "add_crosshair": ("添加准星", "Add crosshair"),
    "profile_name": ("名称", "Name"),
    "profile_offset_x": ("水平偏移", "Offset X"),
    "profile_offset_y": ("垂直偏移", "Offset Y"),
    "profile_scale": ("缩放", "Scale"),
    "multi_note": ("所有勾选的准星会同时绘制在覆盖层上；主准星位置固定在屏幕中心。",
                   "Every enabled crosshair is drawn on the overlay; the primary one stays at the centre."),
    "max_profiles": ("最多 8 个准星", "Up to 8 crosshairs"),
    # ---- settings page ----------------------------------------------
    "page_settings_sub": ("热键、覆盖层、配置文件与 GPU 信息", "Hotkeys, overlay, configuration and GPU info"),
    "section_hotkeys": ("热键", "Hotkeys"),
    "section_overlay": ("覆盖层辅助", "Overlay helpers"),
    "section_general": ("通用", "General"),
    "section_config": ("配置文件", "Configuration"),
    "section_gpu": ("GPU", "GPU"),
    "hk_open_settings": ("打开 / 关闭设置", "Open / close settings"),
    "hk_quit": ("退出程序", "Quit"),
    "hk_toggle_crosshair": ("显示 / 隐藏准星", "Show / hide crosshairs"),
    "hk_toggle_spray": ("显示 / 隐藏压枪轨迹", "Show / hide spray path"),
    "hk_next_profile": ("切换下一个准星", "Next crosshair profile"),
    "hk_spray_step": ("压枪步进", "Advance spray shot"),
    "hk_reload": ("重新载入配置", "Reload configuration"),
    "press_key": ("请按新的组合键…", "Press the new shortcut..."),
    "overlay_grid": ("对齐网格", "Alignment grid"),
    "overlay_grid_step": ("网格间距", "Grid spacing"),
    "overlay_grid_alpha": ("网格亮度", "Grid brightness"),
    "overlay_center": ("屏幕中心标记", "Screen centre marker"),
    "overlay_safe": ("安全区边框", "Safe-zone frame"),
    "config_file": ("配置文件", "Config file"),
    "open_folder": ("打开文件夹", "Open folder"),
    "open_config": ("打开配置文件", "Open config file"),
    "reload_config": ("重新载入", "Reload"),
    "import_cs": ("导入 C# 版配置", "Import C# config"),
    "gpu_renderer": ("渲染器", "Renderer"),
    "gpu_vendor": ("厂商", "Vendor"),
    "gl_version": ("OpenGL 版本", "OpenGL version"),
    "gpu_status": ("状态", "Status"),
    "gpu_compute": ("计算着色器", "Compute shaders"),
    "gpu_compute_ok": ("GPU 计算可用", "GPU compute available"),
    "startup_time": ("启动耗时", "Startup time"),
    "frame_time": ("首帧耗时", "First frame"),
    "gpu_hint": ("如未运行在 NVIDIA GPU 上，请在 NVIDIA 控制面板将该程序设为“高性能 NVIDIA 处理器”。",
                 "If this is not the NVIDIA GPU, set the program to the high-performance NVIDIA processor in the NVIDIA Control Panel."),
    "about_title": ("关于本程序", "About"),
    "about_text": ("KL 外置准星 GPU · Python 移植版\n完全由 GPU 渲染的外置准星，支持多准星、CS2 参数与压枪轨迹。",
                   "KL Crosshair GPU - Python port\nA fully GPU rendered overlay with multi crosshairs, CS2 settings and spray paths."),
    "version": ("版本", "Version"),
    "saved_to": ("已保存到", "Saved to"),
    "spray_card": ("压枪覆盖层", "Spray overlay"),
    "cs2_enum_off": ("关闭", "Off"),
    "cs2_enum_full": ("完整描边", "Full outline"),
    "cs2_enum_half": ("半轮廓", "Half outline"),
    "cs2_current": ("当前版本", "Current (2026)"),
    "cs2_legacy": ("旧版参数", "Legacy (pre-2026)"),
    "loaded": ("已载入", "Loaded"),
    "restored": ("已恢复默认", "Defaults restored"),
    "cs2_scale_note": ("像素尺寸按 cl_crosshair_screen_height 换算", "Pixel sizes are scaled from cl_crosshair_screen_height"),
    "apply_hint": ("修改会自动保存", "Changes are saved automatically"),
    "restore_defaults": ("恢复默认", "Restore defaults"),
    "restore_confirm": ("确定恢复默认设置？", "Restore default settings?"),
}

EXTRA_CHARS = (
    "0123456789"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz"
    " !\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
    "·…—–→←↑↓✓✕✖◻▶◀●○◆◇★☆°±×÷≈≤≥∞µΩ"
    "＃０１２３４５６７８９"
    "，。！？；：、“”‘’（）《》【】～￥"
)


def t(key, lang="zh"):
    pair = STRINGS.get(key)
    if not pair:
        return key
    return pair[0] if lang == "zh" else pair[1]


def chars(lang=None):
    """Every character the atlas must contain.

    Besides the UI strings this scans the package for any non-ASCII character
    used in labels, weapon names, presets or CS2 cvar tables, so the baked atlas
    can never miss a glyph the UI might ask for.
    """
    import os
    out = set(EXTRA_CHARS)
    for pair in STRINGS.values():
        for text in pair:
            out.update(text)
    pkg = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for dirpath, _dirs, files in os.walk(pkg):
        for name in files:
            if not name.endswith(".py"):
                continue
            try:
                with open(os.path.join(dirpath, name), "r", encoding="utf-8") as fh:
                    data = fh.read()
            except OSError:
                continue
            for ch in data:
                if ord(ch) > 0x7F:
                    out.add(ch)
    for ch in "\n\t\r":
        out.discard(ch)
    return out


def missing_from(strings_dict):
    return sorted(set(strings_dict) - set(STRINGS))
