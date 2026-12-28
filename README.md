<img src="ui/brand/loadguard.png" alt="" width="80" height="80">

# LoadGuard

当前版本 [**v0.5.0**](https://github.com/LKC218/LoadGuard/releases/tag/v0.5.0)。版本来源、提交约定和发布流程见 [项目规范](docs/project-standard.md)，变化记录见 [CHANGELOG.md](CHANGELOG.md)。

一个在 Windows 本机运行的负载监控与任务保护工具。后台渲染、编译或自动化测试让电脑变慢时，LoadGuard 会调低符合条件的后台进程优先级，负载稳定回落后恢复原设置。

## 功能

- 每 5 秒采集 CPU、显卡 3D、可用内存和系统提交量。面板展示最近 15 分钟的趋势与应用占用排行。
- 通过面板切换日常、渲染和无人值守模式，针对无界面测试、构建、压缩和离线转码任务按需降载。优先保护前台操作，常规降载不结束进程。
- 渲染白名单在所有模式下生效，默认保护 Blender 命令行渲染等常用软件。进入“保护”页可添加自定义进程名，设置仅保存在本机。
- 托盘常驻，面板按需打开。运行无需 Agent 或云端服务，默认只写本机日志。
- 桌面面板提供深浅两套玻璃主题。支持的 Windows 11 设备会模糊窗口背景，关闭系统透明效果或启用高对比度时会改用实色。切换页面时导航位置保持稳定，保存调度模式期间也可继续改选。
- 点击顶栏右侧的图钉，可将面板置于其他普通窗口上方。最小化后还原会保留置顶状态，关闭面板再打开时默认取消置顶。
- 点击图钉左侧的箭头，或拖动面板到屏幕左右边缘，即可[贴边收纳](docs/usage.md#贴边收纳)。悬停预览，单击保持展开，双击回到原位。边条显示完成提醒数、进行中会话数和危险提示。
- 桌面面板的[「会话」页](docs/usage.md#t3-会话)跟踪本机 T3 任务，显示活动、计划进度和耗时。完成后可直接点回原会话，最小化期间仍会提醒。未安装 T3 也可以使用负载监控。
- 支持对已安装的 UU 远程组件进行有限恢复。应急重启默认关闭，已经设置过的账户沿用原有选择。

## 快速开始

已在 Windows 11 x64 和 Python 3.12 上测试。桌面面板需要 Microsoft Edge WebView2 Runtime。请在项目根目录打开 PowerShell，使用已安装的 Python 3.12 执行以下命令。

```powershell
python -m pip install -r requirements.txt
python -I -B scripts/quick_start.pyw
```

以后可双击 [quick_start.pyw](scripts/quick_start.pyw) 启动监控并打开面板。已打开的面板会直接回到前台，原本最大化的窗口会保持最大化。如果 Windows 没有关联 `.pyw` 文件，或关联了其他 Python 环境，请使用上面的第二条命令。

从 v0.4.0 升级时，请先查看要保留的完成提醒，关闭旧面板，再右键托盘选择“恢复优先级并退出监控”。将新版源码包内层目录的内容覆盖到原目录，保留 `.local/` 和 `runtime/`，再双击 `scripts/quick_start.pyw`。无需重启电脑。

点击顶栏 × 只关闭面板，后台监控继续运行。要完整退出，右键托盘并选择“退出 LoadGuard（恢复优先级）”。面板、贴边条和会话跟踪会一起关闭，后台恢复调度调整后退出。退出不会修改登录启动设置。

启动命令只影响当前会话。若需要登录后自动启动，可在当前用户的启动文件夹中创建指向同一 Python 环境下 pythonw.exe 的快捷方式，参数使用 `-I -B "<项目绝对路径>\scripts\负载监控.py" run`。

为快捷方式指定图标时，选择 [loadguard.ico](ui/brand/loadguard.ico)。托盘的蓝绿色表示常规监测，琥珀色表示正在降载，红色表示危险或异常，灰色表示已暂停自动降载。

## 状态和测试

```powershell
python -I -B -X utf8 scripts/负载监控.py status
python -I -B -X utf8 scripts/test_负载监控.py
python -I -B -X utf8 scripts/test_t3_sessions.py
python -I -B -X utf8 scripts/test_edge_dock.py
python -I -B -X utf8 scripts/test_tray.py
python -I -B -X utf8 scripts/check_tray_exit.py
python -I -B -X utf8 scripts/check_panel_dock.py
python -I -B -X utf8 scripts/check_panel_restore.py
```

测试只对自身进程执行真实的调度调整，电源和远程服务操作通过模拟验证。窗口测试会打开独立的面板，使用模拟读数和会话检查快速切页、模式改选、贴边、置顶与最小化恢复。

命令行运行 `python -I -B scripts/负载监控.py stop` 与托盘退出效果相同。单独启动的桌面面板也会关闭。

## 图标资源

[主标志](ui/brand/loadguard.svg)用于面板和桌面，[小尺寸标志](ui/brand/compact.svg)用于托盘和浏览器标签。仓库已包含 PNG 和多尺寸 ICO，运行时无需图形工具。修改矢量源文件后，在安装了 ImageMagick 7 的环境中执行 `pwsh -File scripts/build_icons.ps1` 即可重新生成整套图标。

## 运行边界

自动降载可能让后台任务耗时更长。监控无法确认所有应用的保存状态，正常重启也可能丢失未保存的内容。完全死机时本机程序无法保证自救。详见[使用说明和保护条件](docs/usage.md)。

`runtime/` 包含状态文件和轮转日志，`.local/` 用于本机配置及私有资料。两者均由 Git 忽略，请勿将这些内容发布到公共仓库。
