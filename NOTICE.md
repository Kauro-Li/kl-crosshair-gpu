# 第三方素材与使用声明（NOTICE）

本仓库的**代码**使用 MIT 许可证（见 LICENSE）。但下面这些内容不是本项目原创，
公开发布前请确认你能接受相应的约束，或按说明把它们从仓库中移除。

## 1. 弹道数据 `assets/spray_patterns.json`

* 来源：<https://dmarket.com/blog/csgo-spray-patterns/> 文章中的 CS2 弹道图表。
* 本项目的做法：用脚本解码图表中的弹孔位置，换算成「首发在原点、+y 向上、
  纵向范围 0..1000」的**归一化坐标**（见 `assets/spray_patterns.json` 的 `meta`）。
* 说明：坐标本身属于对公开数据的测量结果（事实性数据），但底层图表图片的版权
  属于原作者/站点。若对方提出异议，请移除该文件，或改为在 release 中单独分发，
  或自行用你自己的数据替换。
* 本项目与 Valve、DMarket 均无关联，未获其授权或背书。

如果你不想承担这份风险，可以：

```bash
git rm --cached assets/spray_patterns.json
echo "assets/spray_patterns.json" >> .gitignore
```
程序在没有该文件时不会崩溃，只是压枪功能没有可用数据。

## 2. 字体图集 `assets/font_atlas.bin` / `.json`

* 由 `tools/bake_font_atlas.py` **在你的本机**从系统字体（默认 Microsoft YaHei
  `msyh.ttc` / `msyhbd.ttc`）烘焙成 SDF 位图。
* 系统字体的授权**不允许**把字形位图作为素材再分发，因此本仓库
  **不包含**这些文件（已在 `.gitignore` 中排除）。
* 克隆后请自己生成一次：

```bash
pip install -r requirements-dev.txt
python tools/bake_font_atlas.py
```

## 3. 商标

* "Counter-Strike"、"CS2"、武器名称与图标等是 Valve Corporation 的商标/版权内容，
  本项目仅用于描述兼容性，不含任何游戏素材文件。

## 4. 使用与反作弊（重要）

* 本程序是**外部绘制**的准星/弹道提示工具：不读游戏内存、不注入进程、不修改游戏文件、
  不模拟输入。
* 它**不是** Valve 官方软件，也没有获得任何反作弊系统（VAC / FACEIT AC / ESEA 等）的
  白名单。是否在某一平台使用、以及因此产生的任何后果，由使用者自行承担。
* 在**第三方对战平台（FACEIT、ESEA 等）与正式比赛**中使用覆盖层类工具，
  按平台规则通常是不允许的 —— 请不要在这类环境使用。
* 如果你要公开分发本项目，请保留本文件与 README 中的免责声明，并明确告知使用者上述限制。
