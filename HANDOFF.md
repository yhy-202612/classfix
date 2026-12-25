# EveTech 开发交接

EveTech（原 ClassFix）服务于教室里的 Windows 大屏，优先支持 Microsoft PowerPoint 与 WPS 演示。核心目标是在不打断授课的情况下发现问题，并留下课后能复查的证据。优先考虑 i5、8 GB 内存和触屏环境。WPS 的文件级诊断、打包和加载已接入；放映自动化按 WPS 版本能力尝试，目标教室的多版本真机验收仍待完成。

## 1.9.43 性能优化

- [v1.9.43](https://github.com/yhy-202612/classfix/releases/tag/v1.9.43) 已正式发布并确认 Latest。发布提交 `3d344fb`（`release: EveTech 1.9.43`），标签 `v1.9.43`。包含 `ad576d5` 的三项性能改动：玻璃首帧前保留原生设置页、`--background` 且窗口未显示时不创建 WebView2、显式切回经典后释放 WebView2。实现和测量见下方「性能与内存诊断（2026-12-25，随 1.9.43 发布）」。
- 使用 Windows Python 3.13.15、PySide6 6.8.3、PyInstaller 6.22.3。`ship.py test` 门槛通过。完整包 120177843 字节，SHA-256 `7725d9e8eba70c2ea1232608a94f5e28d04b2222e8678c1f80098c55f625f7f3`；上版增量 `1.9.42-to-1.9.43.zip` 4220517 字节，SHA-256 `f78f3b092c943b5ffdf059db5ba9c92091c96b726a9a4e195a9ea86a7fd2ae71`。完整包由 [GitHub Actions 组包任务](https://github.com/yhy-202612/classfix/actions/runs/51788962491) 用 1.9.42 完整包与增量重建并校验。
- 本版共 7 个发布资产：完整包、`1.9.42-to-1.9.43.zip`、`EveTechSetup.exe`（28672 字节，SHA-256 `c4f33ce31fd5445d5b34c28ca1f0dc24196503af118c70dd909030f76c7178b2`）、`EqualizerAPO-src-1.4.2.zip`（37939831 字节，SHA-256 `bacd5c78be71f3aaab010684ab39f0e5c1bbb45fcd75cbb92c103a145a731dc4`）、`update.json`、`sha256.txt`、`zip-recipe.json`。公开主清单已核对为 1.9.43。
- `update.json` 仅为 1.9.42 提供增量；1.9.42 客户端选 `patch`，1.9.41 客户端无对应补丁并回退 `full`。`verify_delta.py` 核对 1.9.42→1.9.43：4 个文件变化、428 个沿用、0 个删除，覆盖后与全量目录逐文件一致。
- 本次按精简流程发布：只跑 `ship.py test`、打包版和安装版 `--quick-smoke-test`，未重跑全量回归（性能改动的 669 项全量回归记录见性能小节）。构建时 `ship.py build` 仍因 `C:\Users\seanx\.cache\evetech` 不可写停在组件阶段，改用手工 `bundle_components.py --cache C:\Users\seanx\Desktop\何意味\_build\evetech-cache` 并 `write_package_meta.py` 补齐；`build_setup.py` 使用可写 `TEMP/TMP`。`ship.py publish` 仍然只上传增量、recipe、update.json 和 sha256.txt，本次沿用临时脚本补传下载器与 APO 源码并在云端组包成功后发布，发布工具本身未改。
- 本机安装：原 1.9.42 备份到 `%LOCALAPPDATA%\Programs\EveTech-1.9.42-backup-20261225-210307`，已安装 1.9.43 到 `%LOCALAPPDATA%\Programs\EveTech`；安装版快速冒烟输出 `version: 1.9.43`、`window: true`、`sections` 四项、`transfer_sdk: true`，退出码 0，耗时约 3.2 秒。工作区归档在 `EveTech-1.9.43-Windows-x64\EveTech`。用户数据目录未覆盖。

## 1.9.42 AI 模型配置与 API key 保存

- [v1.9.42](https://github.com/yhy-202612/classfix/releases/tag/v1.9.42) 已正式发布并确认 Latest。发布提交 `cb6e035`（`release: EveTech 1.9.42`），标签 `v1.9.42`。本版基于合并后的 `main`（`aa07258`），包含 1.9.34–1.9.41 发布线以及 AI 模型配置、DPAPI API key 保存。
- 使用 Windows Python 3.13.15、PySide6 6.8.3、PyInstaller 6.22.3 构建。完整包 120176613 字节，SHA-256 `2e8a634e220ad2f142da853db0c12d1b091b7721d03da01f526b322c12b82fdb`；上个版本增量 `1.9.41-to-1.9.42.zip` 15518321 字节，SHA-256 `4bbd5dfdb408b20542fd26d69e6752ad55786817d25309c4f2b6705c39de8793`；`update.json`、`sha256.txt` 和 `zip-recipe.json` 随包发布。完整包由 [GitHub Actions 组包任务](https://github.com/yhy-202612/classfix/actions/runs/51724156842) 用 1.9.41 完整包与增量重建并校验。
- 本版共 7 个发布资产：完整包、`1.9.41-to-1.9.42.zip`、`EveTechSetup.exe`（28672 字节，SHA-256 `a4d7982de9e168ba6873e24eee8bf5bfeba3ef1c721e5a369e1a034e0b834f5b`）、`EqualizerAPO-src-1.4.2.zip`（37939831 字节，SHA-256 `bacd5c78be71f3aaab010684ab39f0e5c1bbb45fcd75cbb92c103a145a731dc4`）、`update.json`、`sha256.txt`、`zip-recipe.json`。
- 本版运行库从 3.11.4 升级到 3.13.15。`update.json` 只为 1.9.41 提供一条增量条目，且该增量的运行库标记为 3.13。用 v1.9.41 标签源码读取公开 [releases/latest/download/update.json](https://github.com/yhy-202612/classfix/releases/latest/download/update.json) 后，`delta.choose` 对 1.9.41 返回 `full`（Python 不一致），对 1.9.33 备份目录也返回 `full`（无对应补丁）。
- 打包版和安装版 `--quick-smoke-test` 均通过：`version: 1.9.42`、`window: true`、`transfer_sdk: true`、四个设置分区；安装版退出耗时约 3.3 秒。
- 本机安装：原 1.9.33 备份到 `%LOCALAPPDATA%\Programs\EveTech-1.9.33-backup-20261225-123009`，已安装 1.9.42 到 `%LOCALAPPDATA%\Programs\EveTech`；工作区归档在 `EveTech-1.9.42-Windows-x64\EveTech`。用户数据目录未覆盖。
- 本次发布的额外步骤与工具缺口：`ship.py build` 没有运行 `tools/build_dsp.py`，本机没有 g++，因此从 1.9.41 包的 PYZ 中提取并重建了 `client/evetech/_dsp_binary.py`（该文件被 gitignore；随后确认新包包含 `evetech._dsp_binary`）。组件缓存改用工作区目录；`build_setup.py` 需要把 `TEMP/TMP` 指向可写工作区，否则 .NET csc 会报 CS1567。`ship.py publish` 只上传增量、recipe、update.json 和 sha256.txt，不生成/上传下载器和 APO 源码；本次用临时发布脚本补传并在云端组包成功后发布。后续应把这部分并回工具，避免发布资产不全。

## 1.9.41 桌鹅圣诞帽

- [v1.9.41](https://github.com/yhy-202612/classfix/releases/tag/v1.9.41) 已正式发布并确认 Latest。标签指向 `release/1.9.41` 的 f30877c，接续 `feat/goose-santa-angles-1940` 的 3c59a98，包含 1.9.40 正式版及贴合修正 f7c23d2。保留 2026 年 12 月 23 日至 25 日的本地日期限制、窝内跨日刷新、拖动惯性、截图隐藏和启动动画。
- [Windows 构建](https://github.com/yhy-202612/classfix/actions/runs/51485546366) 在辅助分支 `release/assemble-1.9.41` 检出同一提交，沿用 1.9.40 运行库和配套文件。重建主程序、桌鹅助手、Mod 和统一下载器。完整包共 120870833 字节，SHA-256 为 `ab91e47a357ae7ccbb93c6d161577bd50a5d5afb2df7022cb1b9f5a126045989`。1.9.40 直升补丁共 4184033 字节，SHA-256 为 `f929832a058556ffb1a9d60b6bfd99d5c06762b270dde4c3fc0309bf2f954853`。
- 75 项更新和安装测试、Windows 桌鹅 Smoke、主窗口、设置页、传输 SDK 与下载器启动退出测试通过。核验 9 个发布附件。1.9.40、1.9.38、1.9.37 三条直升路径均更新 5 个文件，保留 415 个。用三个旧版的更新模块通过公开主清单选包、下载、校验、离线识别和暂存，按替换清单应用后与完整包逐文件一致。
- 确认正式补丁的两个桌鹅文件都内嵌新版图稿。加载补丁中的 DLL 复核了 96 个方向、480 帧眨眼和 6,480 组眨眼与窝内平移姿势。升级后应通过 EveTech 重启桌鹅，使临时运行目录载入新 DLL。旧试用 ZIP 不可用作线上增量包。
- 12 月 24 日调整帽檐贴合和遮挡。桌面和窝内都先画眼睑，最后画帽子，取消将眼睛重绘到绒边上的逻辑。沿头部朝向调整帽檐高度与前后位置，侧面遮住远眼，转身时遮住眼睛和部分喙。收拢帽尖过中线时的轮廓，修正约 128° 和 308° 的转向突变。
- `client/desktop_goose/tools/BakeSantaHat.cs` 离线输出 96 个方向的手绘帽子，每格 54×48。修改图稿后重新生成 `assets/santa-hat.png` 并通过 `desktop_goose/build.ps1` 重新嵌入助手、Mod 和 Smoke。
- Mono C# 5 独立测试了日期、96 个朝向、冬青遮挡、帽檐与头部重叠范围和首尾环绕。用官方 v0.31 UpdateRig、RenderGoose 和测试画笔离屏核查 8,640 组姿势，未出现正面眼睛被挡、背面眼睛透出或喙穿过帽顶。[Windows 构建和完整 Smoke](https://github.com/yhy-202612/classfix/actions/runs/51461746087) 通过。
- 试用 ZIP 的 SHA-256 为 `ec39635117b0dcfb2967539e9373e6e916a1b2a9cb92edcca0653425ed2640cb`。包内助手和 Mod 的校验值与构建记录一致，Mono 离屏载入成品 DLL 复核 6,480 组眨眼与窝内平移姿势，96 个朝向的头部图像与源码绘制结果逐像素一致。Windows 高 DPI、真实入窝动画和午夜切换仍需实机检查。

## 当前基线（2026-12-25 合并后）

- 仓库 [yhy-202612/classfix](https://github.com/yhy-202612/classfix)，当前开发分支 `main`，跟踪 `origin/main`。最近正式版为 [v1.9.43](https://github.com/yhy-202612/classfix/releases/tag/v1.9.43)。本机已安装 `1.9.43`（`%LOCALAPPDATA%\Programs\EveTech`）；1.9.42 备份为 `EveTech-1.9.42-backup-20261225-210307`。
- 2026-12-25 已将 `origin/release/1.9.41`（53389ad）合入 `main`，保留 1.9.34–1.9.41 发布线和 main 上原有的 AI 模型配置、DPAPI API key 保存及 Python 3.13.15 开发环境改动；随后发布为 1.9.42，并发布 1.9.43 性能优化。源码 `VERSION` 为 **1.9.43**。
- 合并时保留两边功能，解决了 `HANDOFF.md`、`client/.gitignore`、`client/evetech/ai.py`、`client/evetech/desktop_goose.py`、`client/examples/controls.html` 的冲突；`controls.html` 用合并后的源码重新生成。正式版 `v1.9.41` 的发布包不包含 AI 设置和 API key 保存。
- 合并前 main 的 AI 设置/DPAPI 变更及验证记录见下方「AI 模型配置与 API key 保存（2026-12-20，随 1.9.42 发布）」。
- 2026-12-25 合并后（1.9.42 发布前）验证：完整 `unittest discover` 为 `Ran 665 tests`，6 项跳过；`test_transfer.py` 补齐本机 WebView2 SDK 后 19 项通过。唯一失败是 `test_overlay.py::test_error_bottom_edge_moves_between_seconds_and_slides_out` 在整套满载时的 70ms 动画时序断言，单独运行及整个 `test_overlay.py` 模块重跑通过，未修改该测试。AI、桌鹅、截图、设置页和玻璃路由针对性回归通过；`tools/quick_check.py` 通过，源码 `--quick-smoke-test` 输出 `version: 1.9.41`、`window: true`、`sections` 四项。合并后的 `controls.html` 已核对包含发布线的 `repairs` 路由及 AI 设置/已保存密钥提示，无头浏览器预览无 JS 运行时错误。

## 历史发布基线

- 已由 ltxfish 发布 [GitHub 正式版 v1.9.40](https://github.com/yhy-202612/classfix/releases/tag/v1.9.40)（575e371），发布后已确认 Latest。源码分支为 `feat/evetech-splash-goose-motion`，从 1.9.38 交接提交 0a879b3 接续，包含 1.9.39 的改动。选择性合入 `feat/goose-santa-2026` 的 63dc5df，保留新版鼠标捕获、惯性和截图时隐藏桌鹅的逻辑。当时上游 main 的 AI 设置和 DPAPI 变更仍单独维护（2026-12-25 已合入 main）。完整 ZIP 的 SHA-256 为 `fff124872175d8500bc93362524e808d58b0b59935c21443942cfd649bebe3d5`。
- 1.9.39 为离线测试版，未正式发布。
- 已发布 [GitHub 正式版 v1.9.38](https://github.com/yhy-202612/classfix/releases/tag/v1.9.38)（93f6509），发布后已确认 Latest。源码在 `feat/goose-screenshots-1938` 上接续 1.9.37 交接提交 68fcdf8。重建主程序、桌鹅助手、Mod 和统一下载器，复用核验过的 1.9.37 配套文件。完整 ZIP 的 SHA-256 为 `b7898c2925242373446111d7a5cb326d3844df7fe07b56e3dbe9fb5bef0552d6`。上游 main 的独立改动当时仍待合并（2026-12-25 已合入 main）。
- 已发布 [GitHub 正式版 v1.9.37](https://github.com/yhy-202612/classfix/releases/tag/v1.9.37)（d7124d7），发布时已核实为 Latest。源码分支为 `fix/goose-input-1937`，接续 1.9.36 发布后的交接提交 90dd50c。沿用经校验的 1.9.36 运行库和资源，重建主程序、桌鹅助手、Mod 和统一下载器。完整 ZIP 的 SHA-256 为 `e882e75f0835218142a81ba21087b6d7c0c37676f390360591b829134fdeed14`。
- 1.9.36 的发布分支为 `fix/lively-host-1936`，基于 `v1.9.35-delta`（c562c0a）。已发布 [GitHub 正式版 v1.9.36](https://github.com/yhy-202612/classfix/releases/tag/v1.9.36)（d12c3ec），发布时已核实为 Latest，包含完整包、下载器、APO 对应源码和 1.9.33、1.9.35 直升补丁。发布状态以 GitHub Latest Release 和 `update.json` 为准。
- 合并前上游 `main` 核对到 d98fac4，其基线为 v1.9.33，包含尚未发布的 AI 设置和 DPAPI 变更。当前客户端延续 1.9.35 和 1.9.36 的发布线；2026-12-25 已将发布线与 main 合并并重建玻璃页面。
- 1.9.33 有同号开发包（Python 3.12），不要混用。正式包 SHA-256 为 32b68f2ff3cc4dc0b2ae07933df48ea9ee08bda5533cb4a9478db7152fdd86c2。
- 修复中心网页入口沿用 fix/repair-center-glass（76b8f65）中的 workbench.tsx 和页面注册测试，controls.html 使用与正式版相符的设置界面重新构建。
- 1.9.36 使用 Windows Python 3.11.4、PySide6 6.8.3、PyInstaller 6.22.3。重新构建客户端和统一下载器，从校验后的 1.9.33 正式包叠加 1.9.35 增量保留配套运行库、控制台和资源。完整 ZIP 的 SHA-256 为 `47d0bb4db90b0aea0059ff068c7b07c951c4169ada8303367c0cbedcb7f1c5b8`。
- 接手先运行 `git status -sb`、`git fetch origin --tags`、`git branch -vv` 和 `git log --oneline --left-right HEAD...@{upstream}`（PowerShell 中给最后一个参数加引号）。没有上游时与 `origin/main` 比较。保留协作者和本地未提交的改动，先确认基线再修改。

## 代码入口与职责

下表以 `client/` 为起点，Python 模块的默认目录为 `client/evetech/`。桌面端为 Python、PySide6、Windows 原生接口和 SQLite，桌鹅助手及 Mod 使用 C#。

| 入口 | 职责和修改位置 |
| --- | --- |
| `main.py`、`evetech/app.py` | 启动、单实例、托盘、后台任务、界面信号接线及冒烟测试入口。 |
| `evetech/monitor.py`、`powerpoint_errors.py`、`ui/ppt_track.py` | 分别负责进程与 COM 状态监视、Win32/UI Automation 对话框取证、跟踪页和详细日志。 |
| `evetech/pptx.py`、`transport_package.py`、`find.py`、`opencheck.py`、`preflight.py`、`presentation_names.py` | 检查 Open XML、媒体和外链，打包可搬运的课件与本地视频，诊断无法打开的课件，识别 PowerPoint / WPS 演示并执行课前巡检。相同媒体复用探测结果，编码结论看 FFprobe。 |
| `evetech/layered.py`、`windows_events.py`、`media_trace.py`、`storage.py` | 汇总证据、读取 Windows Application 事件、短时 ETW 追踪和本地持久化。 |
| `evetech/audio.py`、`equalizer.py`、`apo.py`、`ui/tuner.py` | 系统默认输出、放映音量急救、频响及 Equalizer APO 整机调节。 |
| `evetech/performance.py`、`memory_cleanup.py`、`ui/overlay.py`、`ui/popup_stack.py` | 内存压力检测、按需提权清理、通知绘制与堆叠动画。 |
| `evetech/ui/window.py`、`ui/workspace.py`、`ui/web_controls.py`、`ui/weblayer.py`、`examples/` | Qt 页面与导航、面向网页的控件映射、WebView2 宿主、液态玻璃源码和生成的 HTML。 |
| `evetech/desktop_goose.py`、`goose_install.py`、`desktop_goose/src/` | 安装校验、助手通信、原版桌鹅 Mod、课表、入窝、气泡、便签及触摸键盘。 |
| `evetech/ai.py`、`providers.py`、`goose_api.py`、`ui/screenshot.py` | 诊断与问答、服务协议、桌鹅请求和圈屏。支持 DeepSeek、MiniMax 等兼容服务及本地 Ollama。 |
| `evetech/repairs.py`、`ui/repair_center.py`、`storage.py` | 本机修复记录、安全恢复、同一视频批量重链与修复中心页面；记录保存在原有 SQLite 的 `repairs` 表，不写入诊断记录。 |
| `evetech/native_transfer.py`、`ui/file_transfer.py`、`ui/qr.py`、`qrcodegen.py` | 原生局域网传输服务、手机浏览器页、二维码生成；`FileTransferPage` 同时承载默认原生模式与可切换的微信模式。 |
| `evetech/transfer.py`、`wallpaper.py`、`wallpaper_online.py` | 微信文件传输 WebView2 会话、壁纸预览、下载进度、校验和应用。内置极光资源位于仓库根目录 `wallpapers/`。 |
| `evetech/update.py`、`delta.py`、`tools/`、`setup/`、`goose_setup.py` | 更新源、补丁选择与暂存、打包校验、统一下载器和独立桌鹅下载器。 |

仓库根目录的 `server/` 是早期 Node 服务，`server-v2/` 为 TypeScript 服务、管理后台和共享类型。`site/`、`site-eeo/` 是独立部署的下载页。发布客户端不会自动部署网站或服务端。

## 已实现行为和容易回归的地方

### 1.9.40 启动画面和桌鹅运动

- [Windows 发布任务](https://github.com/yhy-202612/classfix/actions/runs/51368784276) 使用 1.9.38 正式包、直升补丁和 ZIP 配方重建完整包，验证主窗口、设置页、文件传输 SDK 以及下载器的启动和退出。12 个附件的大小和 SHA-256 与本地一致。通过公开链接下载的完整包和下载器也逐字节一致。辅助分支 `release/assemble-1.9.40` 仅供复核，Windows 检出时要用 `release-input/** -text` 保留发布文件的原始换行。
- 从 1.9.33、1.9.35、1.9.36、1.9.37、1.9.38、1.9.39 的源码分别运行更新逻辑，读取线上 Latest 清单，全部选中直升补丁并通过下载、校验和暂存。每条路径还原后的 420 个文件与完整包逐个一致。未在教室电脑上执行实际替换、重启或全新安装。
- `SantaHat.cs` 按 Windows 本地日期仅在 2026 年 12 月 23 日至 25 日显示。保留 `StockGoose` 中正常绘制与窝内姿势的两处 `DrawFace` 调用。窝内使用既有的眨眼重绘在跨日后更新缓存。鼠标捕获由 GooseInput 管理。[合并后 Windows 测试](https://github.com/yhy-202612/classfix/actions/runs/51366784166)通过，含原版 v0.31、圣诞日期边界、Smoke、340 项拖动和 84 组停步检查。录屏确认戴帽时快速拖动和松手滑行。未实际等待午夜跨日。
- `evetech/ui/splash.py` 在单实例检查通过后使用独立的 Qt 浮窗覆盖主界面，兼容 WebView2 子窗口。配置、账号、设置页、功能页与导航各阶段完成后更新进度，最后一段为定时动画。1 秒内有两次粉紫变化，随后红色插值和窗口透明度共用 1.4 秒的缓动曲线。后台自启、已有实例唤起、关闭系统动画和冒烟测试均跳过。主界面就绪后可点按或按 Esc 跳过。
- `DragFeet.cs` 用世界坐标分别计算脚的静摩擦、滑动摩擦及弹性腿的反作用力。以不超过 2.5 毫秒的子步积分，拖动期间持续交替摆脚。松开鼠标后撤掉外力，重新按住、丢失捕获、隐藏或开始交谈时中断滑行。不使用固定的脚部距离上限。仅限制释放速度和屏幕边界。
- `WanderStop.cs` 在 EveTech 减速的最后阶段连续过渡至最多 6 像素/秒，再用 1.4 秒降到零，最多前移约 4.2 像素。收脚和驻足计时在此之后进行。原版停步没有改动。
- [Windows 桌鹅回归与录屏](https://github.com/yhy-202612/classfix/actions/runs/51308273521)使用 v0.31 原版宿主，覆盖输入、340 项接触与惯性断言、84 组停步检查、助手和 Mod 冒烟测试及两次真实鼠标释放。末段位移为数值积分结果，教室实机和实体触屏仍需验收。[启动画面验证和录屏](https://github.com/yhy-202612/classfix/actions/runs/51308603491)在 Windows 经典界面启用动画进行，检查变红和淡出共享进度、点击和 Esc 跳过、隐藏与缩放。Linux 针对性回归运行 147 项，跳过 2 项 Windows 专属测试。最终调整同步淡出后重跑了 4 项启动测试。

### 1.9.39 文件传输和桌鹅

- 微信模式入口合并首次显示和刷新请求，先显示连接进度，按实际可用尺寸初始化网页宿主。液态玻璃切换到原生页时跳过中间页投影并立即重绘。已选微信模式时后台提前加载本地 WebView2 类型库和 DLL。工作线程串行初始化，Qt 主线程创建控制器。结束会话后忽略迟到回调。不要预建联网会话或跨线程共享 COM 对象。
- `StockGoose` 拖动时按每次指针移动和绘制帧同步更新双脚，替代独立的 30 ms 定时器。`DragFeet` 按原版朝向和脚距定位，惯性最多 6 像素，交替摆幅最多 3 像素。松手或丢失捕获时沿用站姿复位。用 v0.31 SDK 引用编译 `DragFeetTest.cs`、`DragFeet.cs` 和 `WanderStop.cs`，覆盖单次大跳、急转、停住和松手。
- `GooseApplication` 在可见且允许投递时，纯文字提交立即切换到 `Fetching`，恢复原版移动并保留聊天栏取消按钮。离开最近一侧且得到有效回答才开始 `CollectNotepad`。取消或失败时空手返回。带图请求仍走原有气泡，保留暂停、课表和全屏入窝规则。
- 验证通过 Linux 针对性测试 206 项（另跳过 2 项 Windows 测试，均已在 Wine 补测）、`quick_check.py`、Wine 下 25 项文件传输和 30 项桌鹅等相关测试。打包 EXE 在 Wine 独立显示环境下完成窗口、设置和传输 SDK 启动检查并退出。C# 助手、Mod 和 Smoke 编译通过，运行了 29 组拖脚测试、84 组停步测试及使用模拟宿主和模型的 14 个取便签场景。未运行完整 Smoke 和原版 Windows 联测。真机优先检查快速往返拖动、慢速回复与取消、全屏切换、微信首次打开及扫码。
- 沿用已校验的 1.9.38 配套资源，重建主程序、助手、Mod 及下载器。分别从 1.9.33、1.9.35、1.9.36、1.9.37、1.9.38 还原补丁，420 个文件均与完整包一致。另用 1.9.38 原更新代码验证本地清单选包、离线识别和暂存，通过逐文件校验。

### 1.9.38 桌鹅连续截图

- `evetech/ui/screenshot.py` 的选区器增加回调，主窗口单图问答仍单独走 `ScreenshotQuestion`。桌鹅通过 `ui/goose_screenshots.py` 管理最多四张内存附件，长边上限 1600 像素。小预览经用户专属管道回到 Mod，原图和 API 请求留在 Python。切换 AI 配置或断线时废弃旧会话及其迟到的回调。
- `GooseApplication.cs` 在选区期间暂停走动、隐藏鹅和气泡，结束后在原聊天栏恢复草稿。`ScreenshotStrip.cs` 绘制带序号的缩略图，点图可放大标注，× 移除。`ChatWindow.cs` 复用现有动画计时器，按经过时间把小预览滑入对应位置（285 ms），尊重系统关闭动画设置。使用 UpdateLayeredWindow 同时提交位置、尺寸和画面，分开调整窗口和重绘会在缩小时裁掉右下角。不要在动画帧中处理原图。
- 带图提问使用 `GooseConversation.Messages` 的同一组文字历史（最近六轮及最多两轮相关内容），通过 `ProviderChat` 请求 Python 确认与发送。仅成功的文字问答写入历史。关闭气泡移除全部截图，文字回答中提及的图片内容可能留在本机历史内。再次发图需重新确认，取消发送保留草稿。纯文字沿用原有便签。不要将图片写进 JSONL、命令行或日志。
- [Windows 原版联测](https://github.com/yhy-202612/classfix/actions/runs/51030788114) 验证两次从选区缩入不同位置、标注与补截取消、确认前无请求、第二轮包含上一轮问答及两图、单张移除、关闭后纯文字续问不重发图片。测试机默认关闭系统动画，另在隔离桌面开启后采样位置，测试后恢复。网络端使用回环模拟服务。实体触屏、混合 DPI、真实云端模型和本机 Ollama 的视觉效果仍待验。测试入口为 `tests/test_goose_screenshots.py`、`tests/test_screenshot.py`、`tests/test_api_providers.py` 和 `desktop_goose/tests/Smoke.cs`。
- [Windows 构建](https://github.com/yhy-202612/classfix/actions/runs/51030590593) 以 Qt 离屏模式跑通 173 项单元测试，重建的 EXE 在上一版运行库上通过启动测试。使用 PyInstaller 时版本文件路径用绝对路径，避免相对 spec 再附加一层 build。
- [发布任务](https://github.com/yhy-202612/classfix/actions/runs/51031685788) 已校验 10 个附件，发布后从公开链接下载的完整包与下载器和本地逐字节一致。用 1.9.33、1.9.35、1.9.36、1.9.37 的原更新代码读取线上 Latest，均选中对应补丁并通过下载、校验、暂存，合并后的 420 个文件与完整包一致。未在教室电脑上执行替换、重启。核查用分支为 `qa/goose-screenshots-1938`、`build/windows-1938` 和 `release/assemble-1.9.38`，后续开发请继续用源码分支。

### 1.9.37 桌鹅点按和拖动

- 旧版在每帧检查鼠标位置后才切换整屏窗口的 `WS_EX_TRANSPARENT`。按下先于渲染帧时，会把输入送到下面的软件。仅去掉该标志也有问题，Windows 双进程测试发现透明背景会吞掉空白处的点击。
- `desktop_goose/src/GooseInput.cs` 让原版画布一直穿透。用一个不激活的附属窗口接收输入，区域按身体、头颈和喙裁剪，跟随原版骨架移动。只有收到按下后才跟踪拖动，释放和丢失捕获只结算一次。聊天和隐藏时撤掉区域。`StockGoose.cs` 继续负责原版绘制、步态、站定和聊天。
- 在隔离 Windows 桌面从 `client/desktop_goose` 编译 `src/Native.cs`、`src/GooseInput.cs` 和 `tests/GooseInputTest.cs` 为 x86 控制台程序（引用 System.Drawing、System.Windows.Forms），传入 `--isolated-desktop`。此测试会移动鼠标。双进程实测通过，覆盖首次直按、头部、右键、透明区域、跨界拖放、关闭聊天、隐藏和旧位置。教室大屏的实体触摸及多屏不同缩放待验。
- [Windows 联测记录](https://github.com/yhy-202612/classfix/actions/runs/50978370301) 使用与官方 v0.31 ZIP 内 SHA-256 一致的原程序、API 和音频，实际加载待发布 Mod。前台文档上直接点鹅弹出聊天，关气泡后拖动 145 像素，原位置的下一次点击交还文档。测试机从 itch.io 直下遇到 HTTP 429，改用逐文件校验的镜像仅作测试，产品下载源不变。
- Windows Python 在 Wine 下通过 148 项测试，Linux 运行 148 项、跳过 1 项。打包程序快速冒烟通过。从 1.9.33、1.9.35、1.9.36 本地暂存增量后，均与完整目录 420 个文件逐一匹配。
- [发布任务](https://github.com/yhy-202612/classfix/actions/runs/50978598430) 从 1.9.36 正式包、增量和 ZIP 配方重组完整包。9 个附件的 SHA-256 与本地一致。通过公开链接重新下载的完整包、下载器均与本地逐字节一致。发布后用 3e00ac8、c562c0a、d12c3ec 的更新代码读取 Latest 清单，分别选中并下载 18,126,035、3,996,814、3,915,540 字节的补丁，校验和暂存均通过，合并后 420 个文件与完整包一致。没有在教室电脑上执行替换或重启。辅助分支 `qa/goose-input-1937` 和 `release/assemble-1.9.37` 仅供核查，开发请沿用源码分支。

### 1.9.36 Lively 识别和应用

- 旧版从进程名判断运行状态，却只用卸载注册表和默认目录查找应用入口。现在 `wallpaper._lively_state` 统一处理状态和指令目标。优先使用同会话同用户进程的绝对路径，保留安装目录和商店注册查询。进程路径不可读和扫描失败都有独立提示，避免重复下载。软件区安装按钮在点击时重新核对状态。
- 商店版通过 `IApplicationActivationManager` 调用注册的应用标识。极光和在线完整项目写到商店独立的壁纸库，`_library_paths` 区分本地磁盘路径和 Lively 校验的 WallpaperDir 路径。不要直接假设 WindowsApps 目录内可执行文件可以启动。商店版卸载使用 Windows 设置。
- 在 client 下将 tests 加入 PYTHONPATH，以离屏 Qt 运行 test_wallpaper、test_wallpaper_online、test_glass_workspace、test_glass_routes、test_download_progress、test_update、test_update_wiring、test_delta、test_repairs 和 test_ppt_console。Linux 和 Wine 各通过 152 项。Wine 中用隔离的同名测试进程确认自定义路径识别及应用、打开、暂停、恢复指令，商店版测试覆盖参数和库路径映射。已通过新版封装后的 --quick-smoke-test。两份增量通过 verify_delta.py 还原并逐项比对 420 个文件。
- 发布后使用 3e00ac8 与 c562c0a 两版原更新代码请求 GitHub Latest 的 update.json，均发现 1.9.36，分别下载 17,895,515 与 3,766,283 字节并通过 stage_patch 校验。两个暂存结果与完整目录均比对 420 个文件一致。下载器和完整包通过公开链接回下载后与本地逐字节一致。未执行目标机器上的替换及重启。
- 当前云环境从 uploads.github.com 直接上传附件曾返回 401。此次用仓库的 [GitHub Actions 发布任务](https://github.com/yhy-202612/classfix/actions/runs/50950407539) 从正式 1.9.33 完整包、已验证增量及 ZIP 配方重组并上传，核对 8 个附件的摘要后再发布。辅助分支 `release/assemble-1.9.36` 仅供核查此次打包，含本版固定 ID 和校验值，后续开发从源码分支开始。
- 后续真机验证 Windows 10/11 的商店版与桌面版、两版共存、不同权限及自定义库。确认桌面实际播放、重启后选中项与暂停/恢复。Wine 无法证明商店激活成功或桌面已变化。

### 1.9.35 课件右键跟踪

- `client/ppt_trace.py` 是独立控制台程序入口。直接运行可设置或移除菜单，`--ppt-trace "路径"` 用于资源管理器。集成版在 `ui/ppt_track.py` 使用相同的 `ppt_menu.py`，把 HKCU 的 SystemFileAssociations 下六个扩展名指向 `tools/PowerPointTrace.exe`。仅操作固定的命名项，不改默认关联。独立版和集成版以最后一次设置的路径为准。
- `evetech/ppt_console.py` 负责彩色输出、每行刷新本机 PowerPointLogs 日志、程序启动与会话结束。启动前先订阅新事件、排除已经显示的对话框。只传绝对路径给 POWERPNT.EXE，不调用 shell、不自动修复，不结束 Office。不要改回从 Qt 窗口版临时分配控制台，Wine 下曾出现 WinError 6。打包使用 `build-exe.ps1` 额外生成的控制台 EXE，两种入口运行相同文件。
- `evetech/ppt_trace.py` 复用 PowerPoint 静态标签和 UIA 读取、Application 日志订阅。COM 独立线程比对完整路径。只有已确认目标的放映才显示页码。启动进程可能转交已有实例，执行事件的 PID 也可能只属于报告程序。按事件数据中的目标 PID 和创建时间筛选，WER 优先核对报告 ID。进程级证据和无 PID 的 Office 警告保留未确认标记。短暂弹窗、跳页和 Office 未公开的信息可能遗漏。不可把读取失败解释为课件损坏。
- Windows Python 3.12.2 在隔离 Wine 下运行 `test_ppt_console`、`test_ppt_track`、`test_powerpoint_errors`、`test_track_log`、`test_layered`、`test_opencheck`、`test_opencheck_lifetime`，102 项通过，非 Windows 专用测试跳过 1 项。实测程序设置和移除六项菜单、注册命令含中文和特殊字符的文件路径、缺少 Office 的红底错误、退出及日志。使用 1.9.32、1.9.33、1.9.34 分别演练更新，覆盖后 419 个文件与新目录相同。
- 下一步需要真实 Windows 11 上的资源管理器和 Office 验收。检查无现有实例、已有其他课件、同名不同路径、受保护视图、修复弹窗、拒绝 COM、放映快速翻页等场景，对照事件查看器及原始对话框。当前环境无 PowerPoint，模拟测试不能作为以上场景已通过的证据。

### PowerPoint 排障

- **1.9.28 已拆开进程存在、COM 可用、已打开课件、正在放映四种状态。** 早期只看放映或 COM 时，打开失败、修复弹窗阻塞 COM 都可能显示未运行。现在开启后台监视即可按当前登录会话识别 PowerPoint 进程，独立扫描原生弹窗，在编辑模式也能读取活动课件。上课前即可用，无需全屏时切出。
- 打不开时先看「PPT 跟踪 → 查看详细日志」，核对进程、可用的 HRESULT、弹窗原文与时间，再对照近期 Application 事件。可复制、导出 TXT，或进入「检查打不开的课件」。本地 `office_dialog` 记录可跨重启读取。日志可能含路径，分享前脱敏。
- 对话框原文、事件、文件检查和推测原因要分开显示。窗口消失太快、控件不公开文本或系统没写事件都可能缺证据。未取得就标明未取得，不推断页码或唯一根因。保持进程外只读监视，验证使用副本，不能关闭教师已有的课件。ETW 只在满足播放异常、进程身份和权限条件时短时启用。
- 「PPT 视频诊断 → 课件搬运包」会复制课件、把本机可找到的外链视频收集到 `media/`，并改写**课件副本**里的相对链接；原课件不变。未找到、远程或损坏的引用会写入 `manifest.json` 和 `使用说明.txt`，不会假装已打包。首版只处理视频，不打包音频、字体和其他附件。打包结果使用新文件夹名，不覆盖已有包。
- 「视频播放器」卡片新增「选择 PPT 并加载…」，与选择视频并列，复用现有课件视频清单；不启动 PowerPoint，也不修改课件。`find.rewrite_copy_links` 复用了相对链接写回逻辑，修复了反斜杠路径在正则替换字符串中的转义问题。
- 「本机修复中心」使用 `evetech.sqlite3` 的新表 `repairs` 记录修复历史，不写入诊断记录或日志。每条记录保存课件、备份、原目标、新目标、替换视频、修复后课件哈希、备份哈希和恢复时间。恢复前会核对备份哈希、课件哈希和 `~$` 锁文件；课件在修复后又被编辑时会拒绝恢复，避免覆盖新内容。批量重链只匹配文件名相同的缺失外链视频，按课件独立备份并记录。

### 1.9.34 双声道实时音效

- `client/dsp/processor.h` 负责低频谐波、随输入变化的咬字增强、三频段动态平衡和约 1.5 ms 的联动前瞻限峰。目标是 −1 dBFS 采样峰值，不保证下游插件、重采样或实际扬声器的峰值。`plugin.cpp` 提供 64 位 VST2 入口。音频回调不调用 Python，不读写文件。固定音色修正与实时增强同开时省去前置 88 Hz 高通，以保留用于生成谐波的信号。频响图只预估静态部分。
- 构建增加 x64 MinGW-w64 g++（C++17）。在 `client/` 下执行 `python tools/build_dsp.py`，或使用已接入该步骤的 `build-exe.ps1`。交叉编译传 `--cxx x86_64-w64-mingw32-g++-posix`。生成的 `evetech/_dsp_binary.py` 仅参与本地打包。修改插件实现时注意磁盘上已有的 DLL，当前版本遇到不同内容的同名文件会停止，后续需做文件名版本化并保留旧配置的解析兼容性。
- 只在确认应用或恢复实时音效时，由 `evetech/dsp.py` 从内嵌数据校验并复制至主机安装目录的 `VSTPlugins`，再写 APO 配置。取消或失败时不覆盖配置。只接受固定的组件名，导入参数不携带路径。总开关关闭和移除配置均不依赖 DLL。EQ/1 和 EQ/2 的旧配置按原样读取，EQ/3 增加实时开关、低音质感、人声清晰、动态平衡。切换实时开关停止同步，首次应用前保留草稿。多声道只用静态滤波。
- 运行 `g++ -std=c++17 -O2 dsp/test.cpp -o build/dsp-test` 后执行测试程序。32 至 384 kHz 六个采样率通过，包括静音、谐波、分块、极端峰值、非有限数和声道隔离。Wine 加载本次 Windows DLL，通过 Equalizer APO 1.4.2 Benchmark 验证 44.1、48、96 kHz。60 Hz 输入有 120、180 Hz 谐波，右声道无串音，关闭总开关和原声逐样本相同，压力信号采样峰值约 −1 dBFS。已比对打包进 EXE 的 DLL 与实测文件。两种界面的相关测试 `test_equalizer`、`test_realtime_audio` 共 23 项通过。
- 以 1.9.33 配套资源和运行库补齐新编译的 Windows 目录。1.9.32 及 1.9.33 两份增量均经 `verify_delta.py` 应用并与新目录 418 个文件逐个核对一致。尚未发布 GitHub Release。需在 Windows 实机验证受保护目录首次复制的权限提示、Realtek 驱动实际加载、音量相当时的音乐和人声效果、退出和重启恢复，以及其他增强叠加的影响。
- Linux 全量首轮有 9 项未通过，涉及 Windows 接口、Qt 多媒体缺失以及前一版也能复现的 FFprobe 用例（`test_real_ffprobe_reads_codecs_for_embedded_and_linked_video` 缺少 video 字段）。Windows Python 在 Wine 下回归 77 项，75 项通过，真实音量写入无设备而跳过，启动快捷方式测试失败。新旧版 EXE 在无显示器的 Wine 中都生成了启动报告，但退出超时。新版生成了课前巡检报告，设置页与传输 SDK 初始化可用，退出仍需真机核查。

### 1.9.33 音效、驻足和打包

- 声音诊断的总开关经 `ui/tuner.py` 和 `apo.Config.set_enabled` 一次写入全部 EveTech 设备段。停用时用注释保存已应用的参数，保留原始 APO 文件内容与备份。重启后按文件恢复，不根据勾选框推断驱动生效。写入冲突时拒绝覆盖。旧版配置须能逐字节复原，外放用 EQ/2 格式。
- `equalizer.py` 在 48 kHz 预估六段参数滤波，外放模式按合成曲线峰值预留余量。经典和玻璃共用 Qt 控件。使用 Wine 和 Equalizer APO 1.4.2 Benchmark 处理双声道脉冲，外放推荐的 10 个频点与预估相差小于 0.05 dB。总开关关、开后与原始、处理过的 PCM 分别一致。没有实测物理扬声器，仍需在 Realtek 外放和蓝牙耳机间切换验证，特别注意关闭衰减时的响度差。
- 桌鹅在 EveTech 停步模式下由 `StockWanderPause` 调用 `WanderStop.cs`。原版步态求解会允许脚留在目标附近，等脚步计时归零仍会前后错开。保留来速 20% 的短暂缓行，再减至零，等原版落脚，按 v0.31 的左脚锚点和右脚侧距依次收齐，每只脚约 105 ms。原版停步选项保持不变。独立编译 `WanderStopTest.cs` 与 `WanderStop.cs`，引用原版 SDK，84 组数值检查通过。另以原版脚步求解器和新版 Mod 驱动 96 组停步，均归位。仍需实机观察连续游走、拖动、聊天、入窝与低帧率下的衔接。
- 1.9.33 正式发布包使用 Windows Python 3.11.4、PySide6 6.8.3 和 PyInstaller 6.22.3 构建；以 1.9.32 正式包补齐 `licenses`、`examples`、`tools`、`wallpapers`、`assets`，并用原版 `GooseModdingAPI.dll` 重新编译 x64 桌鹅助手和 Mod（`Smoke.exe` 在可写工作区 TEMP 下全部通过）。冻结版 `--quick-smoke-test` 输出 `version: 1.9.33`、`window: true`、`transfer_sdk: true`；增量应用到 1.9.32 完整包后与新版逐文件比对，云端组装 `50628229332` 成功。1.9.32 由 Python 3.12.2 构建，1.9.32 客户端会按运行时指纹回退完整包。

### 界面、桌鹅及系统功能

- 在线壁纸在经典和液态玻璃模式下均可从卡片直接应用。「完整壁纸」含 Rain、Fluids 和 12 段 ESO 视频。「Lively 动图」播放官网 GIF，不提供原作的实时交互。构建时须带上 `wallpapers/lively` 的本地目录和 93 张封面，网络刷新失败时仍能浏览。
- 经典和液态玻璃共用 Qt 业务状态。玻璃页只向当前页面开放已登记操作，页面切换后旧控件请求应失效。修改导航或主题时检查连续跨页切换、滑块先行、阴影丢帧和下拉菜单边界。修改 `examples/` 源文件后同步生成 HTML，否则安装包仍会加载旧页面。
- 通知从底部进入并把旧通知向上推。报错有可配置的停留时间，音量和内存提醒手动关闭。内存清理使用短时提权进程，PowerPoint 运行或进程检查失败时有保护。评估清理效果看整机可用内存和课堂流畅度。
- 桌鹅使用原版 v0.31 和官方 Mod API。预览无需 AI 服务。保留课表、全屏入窝、拖动、唤醒、文字便签及圈屏。直接清零速度曾造成急停，改动驻足时需保留补步并检查转角抖动。截图层、任务栏缩略图不应触发入窝。1.9.26 增加自动眨眼，未修改制动参数。
- 触摸键盘可独立运行。系统插入光标出现时立即请求 Windows 原生键盘，自绘输入框通过辅助功能接口补充识别。忽略光标闪烁，收起交给系统或用户。
- 「文件传输」默认使用 **EveTech 原生局域网模式**：电脑绑定选定的具体 IPv4 地址和随机端口，展示本地生成的二维码（二维码链接片段只用于一次性配对，之后换成 HttpOnly 会话 Cookie），手机浏览器可上传文件或下载电脑添加的共享文件。上传流式写入接收目录的 `.part` 临时文件，完成后原子改名；限制单文件/会话大小、文件名和并发，拒绝路径穿越与 Windows 保留名。页面不记录令牌、文件名或传输内容到日志/诊断。隐藏窗口、离开页面、切换模式或退出都会停止监听并清理临时文件；不要把服务改成后台常驻。原生模式使用明文 HTTP，仅适用于同一可信局域网，不是端到端加密。
- 模式栏可在「EveTech 原生传输」和「微信文件传输助手」之间切换，选择保存在 `transfer_mode` 设置；默认及非法值回退原生。两个后端互斥，切换时先关闭旧会话再启动新模式。
- WPS 兼容层见 `presentation_names.py`：COM 入口按 `PowerPoint.Application` → `KWPP.Application` → `Kwpp.Application` → `WPS.Application` 依次尝试；后台监视会识别应答程序是 WPS 还是 Microsoft PowerPoint，再决定状态文案。WPS 提供放映窗口接口时走同样的页码与音量逻辑；接口不可用时退回文件级扫描并提示人工确认，不冒充 PowerPoint 结论。打开测试仍明确标注 WPS 结果。
- 声音诊断会收集 WPS 演示相关进程的音频会话；内存优化遇到 PowerPoint 或 WPS 演示进程会跳过；短时媒体追踪允许 WPS 演示进程目标。WPS 原生 `.dps`/`.dpt` 暂不直接解析，需在 WPS 中另存为 `.pptx`。
- 声音测试默认播放 `client/assets/sound-test-music.wav`（RADIO HUMMINGBIRD《true feelings》开头 10 秒，CC0，来源和许可见同目录 `sound-test-music.txt`），带淡入淡出；也可用环境变量 `EVETECH_SOUND_TEST_MUSIC` 或界面「选择音频文件…」覆盖。资产缺失时回退生成的提示音。`build-exe.ps1` 会把 `assets` 目录复制进发布包。
- AI 服务按地址隔离配置，诊断只发送用户确认的允许字段。课件、原始日志和私人部署文件留在本机。源码、发布目录和增量包均不得混入个人配置或凭据。

### AI 模型配置与 API key 保存（2026-12-20，随 1.9.42 发布）

- 「设置 → AI 服务」改为多提供商模型配置页。提供商保存在设置键 `ai_profiles`，当前选择保存在 `ai_current`；旧版 `ai_url`/`ai_model`/`ai_provider`/`ollama_*` 在没有 `ai_profiles` 时仍走原读取路径，首次进入新页面会把旧设置迁移成等价的 DeepSeek、MiniMax、Ollama 或自定义提供商。数据、迁移、规范化、校验和地址解析在 `client/evetech/ai_profiles.py`。
- 每个提供商可编辑显示名称、API 地址、API 协议（OpenAI Chat Completions / OpenAI Responses / Anthropic Messages / Ollama 本机）、重试策略和多个模型。模型可编辑 ID、显示名称、上下文窗口、最大输出 token 数、输入类型（文本/图片）、推理等级开关及档位到 API 参数值的映射。列表支持添加、从模板新建、编辑、删除、上下移动、恢复默认模型和获取可用模型。当前使用的模型在页面顶部切换。
- 经典与经典回退使用 `client/evetech/ui/ai_service.py` 的原生列表和模态编辑器；液态玻璃使用 `client/examples/controls.tsx` 的 `AIServiceSettings`，`controls.html` 已用 `examples/build.sh` 重建。玻璃页新增 `saveAIProvider(id, data, secret, clearKey)` / `deleteAIProvider` / `selectAIModel` / `discoverAIModels` 桥接命令，命令返回 `{ok, message, models?}`；`weblayer.COMMANDS` 同步登记。两个界面共用 `SettingsPage` 的数据和校验逻辑。旧原生 AI 控件保留为兼容层并隐藏，旧 `saveAI` 桥接命令仍在。
- API 密钥可由用户保存：提供商编辑页点击“保存”后，普通 API 密钥经 Windows DPAPI（当前用户范围）加密写入数据目录的 `ai-credentials.dat`，不经明文写入设置数据库、日志、源码或发布包；应用启动时解密加载，界面只接收掩码和来源 `saved`/`session`/`env`。编辑页提供“清除已保存的 API 密钥”，保存时生效；删除提供商或修改 API 地址时会清除旧密钥。存储实现在 `client/evetech/ai_credentials.py`，密钥文件已加入根和 `client/` 的 `.gitignore`。DeepSeek 六位快捷码解锁的密钥**仍只保留本次会话**，旧隐藏 `saveAI` 路径也保持会话内，以保留专用包的快捷码约定。
- 运行时接入：`AIConfig` 增加 `protocol`、`max_output`、`image_input`、`reasoning_effort`、`retry`。`providers.api_endpoint` / `models_address` 按协议解析地址；Chat / Responses / Messages 分别使用 `max_tokens` / `max_output_tokens` / `max_tokens`；模型输入类型不含图片时圈屏问答（含合并自 1.9.38 的多截图/上下文入口）会明确拒绝；`retry=transient` 只对 429、5xx 和网络错误重试；`desktop_goose` 与 `GooseAPI` 保留协议。`reasoning_effort` 字段已预留但页面尚没有选择当前推理档位的入口，推理等级和上下文窗口目前只保存/展示。获取可用模型使用同步请求，网络慢时会阻塞界面。
- 验证（2026-12-20）：Python 3.13.15 / PySide6 6.8.3 / PyInstaller 6.22.3（`client/.venv`）通过 `test_ai_profiles.py`（7 项）、`test_ai_settings.py`（11 项）、`test_ai_credentials.py`（4 项）及既有 `test_ai_storage.py`、`test_api_providers.py`、`test_ollama.py`、`test_deepseek_shortcut.py`、`test_desktop_goose.py`、`test_screenshot.py`、`test_glass_workspace.py`、`test_settings_layout.py`、`test_download_progress.py`、`test_shell.py`、`test_modules.py`、`test_performance.py`；`tools/quick_check.py` 通过。另用临时数据目录实际跑过“保存 → 关闭 → 新设置页读回”的默认 DPAPI 存储路径，并验证密钥文件不含明文；液态玻璃页用无头 Chrome + 真实设置状态快照预览了提供商列表、编辑卡片、已保存密钥提示/清除入口、模型选项和推理等级，无 JS 运行时错误；**尚未在真实 WebView2 和真实点击中验收，也未在目标教室机复测**。
- 后续：为推理档位增加请求选择入口；把获取可用模型改成后台任务；在真实 WebView2 和经典界面验收。根 README、客户端 README、发布说明和 AI 使用说明已随 1.9.42 更新。

### 性能与内存诊断（2026-12-25，随 1.9.43 发布）

- **测量条件与结论。** 本机 Windows，WebView2 Runtime 159.0.4402.78，Python 3.13.15 / PySide6 6.8.3；源码用真实 Windows QPA 和隔离数据目录。原生窗口显示约 2.0–2.6 秒；液态玻璃的 JS 桥约 2.9–3.5 秒就绪，但真正首帧在全新的 WebView2 配置下要 8.4–10.1 秒，暖配置约 3.2–3.4 秒。首次玻璃首帧的额外成本与首屏 WebGL 初始化有关：临时用 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--disable-3d-apis` 时首帧约 4.3 秒。
- **内存。** 优化前安装版 1.9.42 的 45 秒隔离采样中，液态玻璃进程树总 RSS 约 698 MB、private 约 413 MB（主进程约 244 MB，另有 6 个 WebView2 子进程）；经典界面约 196 MB RSS、132 MB private。内存到峰值后 20–45 秒保持稳定，没有持续增长。主要额外占用来自 WebView2/玻璃渲染，而非页面 Python 对象；原生 `create_window` 页面构造对内存的增量为几十 MB 量级。
- **首屏门控。** `SettingsPage.select_surface` 原先在 JS 桥发出 `available` 时立即切到 WebView；现在等 `SettingsBridge.painted`（React 首次 state 渲染并完成两帧 rAF）后才切换，等待期间保留可用的原生设置页并保持当前设置分区同步。桥接断连/渲染进程终止时重置首帧状态，下次重新显示玻璃仍经过门控。该改动不缩短 WebGL 首帧，而是消除了“桥接已就绪、首帧尚未出现”时呈现空白 WebView 的时间窗。
- **后台启动按需加载。** `--background` 登录启动或窗口尚未显示时，原逻辑仍会因设置页的 0 ms 计时器创建 WebView2。现在 `start_controls` 发现主窗口不可见即不创建 WebView，安装 Show 事件过滤器；用户从托盘打开窗口后才启动，并继续经过首屏门控。源码实测：后台隐藏 4 秒时没有 WebView2 子进程，进程树 RSS 约 180 MB、private 约 109 MB；`showNormal()` 后 5 秒内 WebView2 载入（此时首帧仍待完成，原生界面保持可用）。
- **释放 WebView2。** `SettingsPage.release_controls` 在显式切回经典控件样式时从 `QStackedWidget` 移除、停止并销毁玻璃视图，关闭 WebView2 子进程；重新选择液态玻璃时再创建。源码热态切换实测，切换后 5 秒进程树总 RSS 从 591.5 MB 降到 244.7 MB、private 从 390.5 MB 降到 157.9 MB，WebView2 子进程全部退出。
- **验证。** 新增 `test_glass_surface_waits_for_first_paint`、`test_glass_publishes_state_before_first_paint_without_switching`、`test_controls_wait_for_window_to_be_shown` 与 `test_switching_to_classic_releases_glass_view`；`test_glass_workspace.py` 18 项通过，`test_transfer.py` 临时复制 WebView2 SDK 后 19 项通过，`test_download_progress.py` 7 项通过，`tools/quick_check.py` 通过。全量 `unittest discover` 为 669 项、6 项跳过；唯一失败仍是既有 `test_overlay.py::OverlayTest::test_error_bottom_edge_moves_between_seconds_and_slides_out` 在满载时的 70 ms 动画时序偶发断言，与本次改动无关，单独复跑通过。
- **未解决。** 冷 WebGL/WebView2 首帧本身仍约 8.4–10.1 秒，当前通过原生界面兜底改善可用性，尚未预暖 WebView2 配置或压缩首屏玻璃组件。窗口隐藏到托盘后玻璃仍常驻内存（约 0.4–0.5 GB）；未做自动卸载，因为会丢失玻璃表单中尚未保存的编辑。上述改动已随 1.9.43 发布并安装；冷首帧限制和常驻内存策略仍待后续处理。

### 性能与使用流畅度（2026-12-20）

- **壁纸页启动阻塞。** `WallpaperPage` 构造时会同步检查 Lively/Bing；`wallpaper._bing_store_installed()` 曾在 UI 线程运行 PowerShell `Get-AppxPackage`，本机实测约 0.92 秒，是壁纸页约 1.1 秒的主要成本。现优先读取当前用户/本机 AppX 包仓库注册表判断 `Microsoft.BingWallpaper_`，只有仓库不可读时才回退 PowerShell；常见情况下轮询和页面刷新都不再启动子进程。
- **页面容器按需创建。** `MainWindow.add_page` 只登记页面；首次进入某页时才由 `_viewport_for` 创建滚动容器并加入页面栈。页面对象本身仍保留，外部代码和测试无需改变；首次打开页面会承担容器创建成本。壁纸数据在窗口显示后 500ms 预热，避免把列表和依赖检查全部塞进启动。
- **监视器避免启动与空闲探测。** `PowerPointWatcher` 构造时不再导入 `comtypes` 或轮询 COM；`start()` 只启动定时器和后台进程扫描，第一次 `poll()` 在窗口显示后由定时器触发。后台扫描确认没有 PowerPoint/WPS 进程时跳过对话框读取；闲置 `poll()` 直接进入等待状态，避免每 900ms 重复 COM 探测。空载 watcher 实测 CPU 基线约 1.0–1.2%，优化后约 0.2–0.4%（单核占比）。
- **其他缓存与延迟。** `find_ffprobe` 默认路径检测缓存 2 秒；`wallpaper_assets()` 路径缓存；图标按名称/颜色/尺寸 LRU 缓存；壁纸封面缩放结果按路径和 mtime 缓存（48 张）；在线壁纸卡片按场景 LRU 复用（30 张），回看页面不重建控件；本地预览网格只在切到预览模式时构建。对应回归在 `test_wallpaper.py`、`test_wallpaper_online.py`、`test_monitor.py` 和 `test_shell.py`。
- **本机源码基准**（`QT_QPA_PLATFORM=offscreen`、Python 3.11.4、PySide6 6.8.3，独立新数据目录，与上一提交 `ac1c925` 对照）：`create_window` 进程 CPU 约 0.94–1.03 秒降到约 0.45–0.55 秒（约减半，系统高负载时测量波动较大）；完整 `main()` 到窗口显示约 2.0–2.4 秒降到约 1.3–1.8 秒。固定 PySide6 导入仍占约 0.8–1.0 秒，是总启动未同比减半的主要原因。在线壁纸首次翻页约 30–80ms；回看已建页面直接复用卡片。
- **验证与边界。** 本轮在 Windows 运行 `test_wallpaper.py`、`test_wallpaper_online.py`、`test_glass_workspace.py`、`test_shell.py`、`test_modules.py`、`test_monitor.py`、`test_pptx.py`、`test_download_progress.py`、`test_performance.py`、`test_native_transfer.py`、`test_ppt_track.py`、`test_account_page.py`、`test_desktop_goose.py`、`test_video_page.py`、`test_sound_test.py`，均通过；`tools/quick_check.py` 通过。上述优化已随 v1.9.33 发布，并已安装到本机；冻结版安装冒烟输出 `version: 1.9.33`、`window: true`、`transfer_sdk: true`。尚未在目标教室机复测；首次打开页面按需创建容器、壁纸页首次加载仍会有一帧左右的停顿，继续优化应以真机手感为准。

### 下载进度（1.9.31 已发布，仍是容易回归的点）

本轮给软件更新、桌鹅、原生局域网传输、两个静态下载页和独立桌鹅下载器补了下载进度。共同约定：**有总长用确定进度，未知总长用不定进度；失败、取消、中断要看得见且可重试；已有进度 UI 不重做。** 下面各条里的路径和控件名是容易回归的点。

- **软件更新（原生 + 液态玻璃）。** `ui/preferences.py` 新增 `QProgressBar` `update_progress`（可访问名「软件更新下载进度」），默认隐藏。`start_download` 开始后显示并按 `entry["size"]` 设 `0..total`；`paint_progress` 同步 value/max，保留百分比与 MB 的状态文字，总长为 0 时 `setRange(0, 0)`；`busy(False)` 在完成、失败或切换完整包前隐藏它。`download_prefix` 在刷新中保留「正在下载增量更新…」或「补丁失败原因 已改为下载完整包…」，新的非回退尝试会重置 `used_fallback`。`ui/web_controls.py` 的 `SettingsBridge` 新增 `updateDownloading`、`updateProgress`、`updateProgressMax` 并监听 `update_progress.valueChanged`，`examples/controls.tsx` 用原生 `<progress aria-label="软件更新下载进度">` 显示，`updateProgressMax <= 0` 时省略 `value`/`max` 走不定进度。改过 `controls.tsx` 必须重新生成 `controls.html`。
- **桌鹅（Qt 页与玻璃投影）。** `GoosePage.goose_progress` 是原有控件，不动；`paint_goose_progress` 在 `download` 且有总长时 `setRange(0, total)`、`setFormat("下载中 · %p%")`，状态文字补上百分比与 MB；总长未知以及 `verify`/`install` 阶段仍为不定进度。`ui/workspace.py` 的 `progress` 节点新增 `label`（取 `QProgressBar.accessibleName()`，桌鹅为「桌宠安装进度」）；`examples/workbench.tsx` 把 `label` 用作 `aria-label`，`max <= 0` 时不写 `value`/`max`，让 `<progress>` 真正 indeterminate（玻璃端桌鹅进度由 `Workspace` 快照驱动，不走 `SettingsBridge` 的 `progress/total` 字段）。改过 `workbench.tsx` 必须重新生成 `examples/index.html`。
- **原生局域网传输。** 手机页每个共享文件行新增 `<progress>`（`aria-label="下载进度：<文件名>"`）和状态文字。点「下载」时 `startDownload(item)` 生成 32 位十六进制随机令牌，把下载地址写成 `/api/file/<id>?track=…` 再触发浏览器下载，同时每 300ms 轮询 `/api/state` 的 `downloads` 并 `renderDownloadState`：准备中、下载中（百分比 + 已发/总量）、`下载完成 · 100%`、取消/中断、失败。活动期间该行链接禁用重复点击，结束后可重下，完成状态保留在行内；`awaiting` 阶段轮询最多等 30 秒让浏览器/服务端完成建连，避免排队或迟到的请求被 3 秒误判中断。服务端 `_send_file` 仍按 256 KB 分块流式发送，不缓存整文件，每块调 `progress_download` 把 `sent` 钳在 `[0, size]`；`begin_download` 只接受 16–64 位十六进制 track（不合法就另生成），`finish_download` 跑完记 `done`、提前断开记 `stopped`，已结束记录在 `DOWNLOAD_TRACKING_SECONDS = 30` 后清理，下载中的不清理。`state_payload()` 新增 `downloads`，`snapshot()` 新增仅含 `state == "downloading"` 的 `active_downloads`；电脑端 `ui/file_transfer.py` 新增 `native_download_progress`（可访问名「手机下载进度」）和 `native_download_status`，按活动下载聚合显示「手机正在下载…」、百分比与已发/总量，无活动下载时隐藏。`track` 只用于进度查询，不改变 `/api/file`、`/api/state` 的配对会话鉴权。
- **静态下载页。** `site/index.html` 与 `site-eeo/index.html` 各自内置同一套 `#downloadDock` 浮层（`<progress id="downloadDockBar" aria-label="下载进度">`，含文件名、状态、已下载/总量/百分比和取消/重试按钮）。点击事件对 `download`、`data-download`、`.file` 以及 zip/exe/msi/dmg/7z/rar/patch 链接统一拦截后走 `startDownload(link)`，修饰键和中键点击保持浏览器默认。下载用 `fetch` + `response.body.getReader()` 流式读取，有 `Content-Length` 时确定进度，无则不定；读完整块后 `Blob` + `URL.createObjectURL` 保存（`new Blob` 后立即清掉分块引用，60 秒后回收 URL），成功显示「下载完成，已交给浏览器保存。」。已知超过 512 MB 的大文件不读进 JS 内存，直接回退浏览器原生下载。`AbortController` 支持取消；HTTP 非 2xx 与读取中断可点「重试」，错误浮层 12 秒后自动收起。下载在 `<dialog>` 里发起时，`__eveMoveDownloadDock()` 会把浮层移入打开的 dialog 顶层（否则原生模态层会盖住），关闭后再移回 `body`。iframe 内不接管：仍按原链接下载，并复制绝对链接、给提示；浏览器缺少 `fetch`/流式读取/`AbortController`，或读取前就抛 `TypeError` 时，`fallbackDownload` + `showBrowserFallback` 回退原生下载并提示去浏览器下载列表看进度，不画假进度。两页代码独立，改动要同步；跨域下载要读进度需目标站允许 CORS，否则会回退原生下载。
- **独立桌鹅下载器。** `client/goose_setup.py`（`build-exe.ps1` 打包成控制台版 `EveTechGooseSetup.exe`）只在真正从 itch.io 下载时把 `console_progress` 作为 `on_progress` 传给 `install_goose`，用 `\r` 单行刷新 28 格文本条、百分比和 MB；`--archive` 导入 ZIP 不挂进度，校验/安装阶段只打印阶段文字，结束后补换行。`client/setup/Download.cs` 的 `Install` 在桌鹅阶段先 `progress(-1, "正在从 itch.io 下载并校验 Desktop Goose")`，随后回到 94；`client/setup/Setup.cs` 收到 `percent < 0` 时把 `meter.Style` 设为 `ProgressBarStyle.Marquee`，收到确定百分比时切回 `Continuous`，成功后置 100，取消/异常时恢复 `Continuous` 和 0。这一步没有字节级总长，继续用 marquee，不要改成假的 0–100 确定进度。
- **那一轮没有重做的进度 UI。** 壁纸 `SceneDialog`、Lively 安装对话框和 `EveTechSetup` 主下载进度条是之前就有的，不要算成新增；微信文件传输的下载仍由 WebView2 自带下载 UI 显示，那一轮没有在宿主里另造进度条。

### 1.9.32（已发布）

- **下载器轻量版。** `client/setup/Setup.cs` 新增「轻量版（不装液态玻璃界面 / 桌鹅 / 桌面壁纸）」复选框：勾选时自动取消并禁用「同时下载 Desktop Goose」，并显示约少装 4.5 MB 的提示。`client/setup/Download.cs` 的 `Install` 新增 `lightweight` 参数：解压和 SHA-256 校验通过后删除 `examples/`、`wallpapers/`、`tools/EveTechGoose.exe`、`tools/EveTechGooseMod.dll`，不调用 `--fetch-desktop-goose`；必需项仍逐个校验。已用 .NET Framework `csc` + stub `Release.cs` 编译通过（exit 0）；**未实际运行安装器，也未验证轻量版安装后的升级路径**。
- **缺少玻璃资源时启动兜底。** `evetech/app.py` 的 `create_window` 在加载设置后判断 `install_root()/examples` 是否存在；不存在时在内存中把 `ui_material` 视为 `classic`，不创建设置页的 WebView2，避免轻量版或手动删除 examples 后仍加载玻璃前端。测试在 `tests/test_glass_workspace.py` 的 `test_missing_examples_falls_back_to_classic_without_webview`。
- **音频平衡器一键校准。** 新增 `evetech/calibrate.py`（纯 Python 分析 + QtMultimedia 录音）及 `ui/tuner.py` 的按钮、确认框、进度、取消流程。`analyze_calibration(samples, sr, freqs, ref_freq=1000, max_boost=9.0, max_cut=9.0)` 用 Goertzel 测 12 个 1 s 窗口，以 1 kHz 为 0 dB 参照；增益限制 ±9 dB（31/63 Hz 为 ±6 dB），四舍五入到 0.5 dB；全静音/缺少参照抛出中文 `ValueError`。录音按 12×(1.2 s 正弦 + 0.3 s 静音) 播放；默认请求 48 kHz 单声道 16 位，设备不支持时（本机默认麦克风只报告 48 kHz 立体声 Float）改用受支持的 48 kHz 格式并在内存中转换为单声道 16 位再分析。校准只写入当前 `Profile.bands`，不自动应用；取消/失败不改参数；成功提示走窗口状态栏与 `note`（不是弹窗）。**未用真实扬声器/麦克风做端到端录音，未验证 Windows 麦克风权限提示、蓝牙/独占设备的 48 kHz 支持与声学效果**。
- **本轮验证（2026-12-18）。** 在 Python 3.12.2 / PySide6 6.8.3 / PyInstaller 6.22.3、`QT_QPA_PLATFORM=offscreen` 下运行 `tests.test_calibrate tests.test_equalizer tests.test_glass_workspace tests.test_settings_layout`：`Ran 37 tests in 280.628s / OK`；`tools/quick_check.py` 通过（4.78 s）。`client/setup/*.cs` 用 stub `Release.cs` 编译通过。**1.9.32 构建**（Python 3.12.2）：`build-exe.ps1` exit 0，`EveTech.exe --quick-smoke-test` exit 0（`{"version":"1.9.32","window":true,"sections":["appearance","monitor","ai","updates"],"transfer_sdk":true}`），`tools/release.py` 生成完整包 108,109,045 字节，`make_delta.py` 生成 1.9.31→1.9.32 增量包 14,816,942 字节（`verify_delta.py` 还原一致；因 1.9.31 为 Python 3.11 而本版为 3.12，1.9.31 客户端会回退完整包），`tools/build_setup.py` exit 0。已在 GitHub 发布 [v1.9.32](https://github.com/yhy-202612/classfix/releases/tag/v1.9.32)。
- **触控键盘语音入口（③）。** 新增 `client/desktop_goose/src/SpeechBar.cs`：在 `TouchKeyboard.ControlPane` 同一 STA 线程创建无激活置顶条（`WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW`，拦截 `WM_MOUSEACTIVATE`），`TouchKeyboard` 每次 tick 用 `pane.Bounds` 把它放到键盘上沿上方；键盘隐藏时隐藏并停止识别。点击优先用 `System.Speech.Recognition.SpeechRecognitionEngine` + `DictationGrammar`（优先 zh-CN）；结果用 `SendInput` 的 `KEYEVENTF_UNICODE` 送入原焦点，并恢复原焦点窗口；无可用识别器/麦克风或启动失败时回退模拟 Win+H。再次点击/隐藏/30 秒超时会停止。`build.ps1` 三处 csc 命令都加 `/r:System.Speech.dll`（从 GAC 探测）。本机 `InstalledRecognizers()` 有 1 个 zh-CN `MS-2052-80-DESK`，引擎+语法构造通过；**真实说话识别、SendInput 注入和 Win+H 回退未实际触发**。
- **桌鹅拖动/停步/草窝（④）。** `StockGoose.cs`：拖动时保留同一 `feets` 实例，脚部动画已在 1.9.39 改用 `DragFeet` 同步跟随身体。原代码没有右键路径；现新增右键=站姿停住/再右键=继续（走同一个 `SettleToStand()`），并在呼出对话（`AllowClicks(false)`）前先把两脚落到站立位、`updateRig` 并刷新画面后冻结，避免步态定格。`NestArt.cs` 不再用 GDI+ 绘制，改为从嵌入资源 `nest-back.png` / `nest-front.png` 读取 Bitmap（保留 `Size=165×114`、`Seat=(83,80)` 和 `Dispose`）；素材位于 `client/desktop_goose/assets/`，由 `build.ps1` 三处 csc 加 `/resource:` 嵌入。资源名已在 exe/mod/Smoke 中核对为 `nest-back.png,nest-front.png`。
- **③④ 验证（2026-12-18）。** 用 `client/desktop_goose/build.ps1 -DesktopGooseFolder D:\work\cf-172\goose-v031-official` 构建 x64 `EveTechGoose.exe`、`EveTechGooseMod.dll`、`Smoke.exe`，exit 0；`Smoke.exe` 输出含 `Schedule boundaries passed`、`Touch keyboard activation passed`、`Goose blink cycle passed`、`Nest resources passed`、`DeepSeek reply safety passed`、`Persistent Goose history... passed`、`Provider chat relay passed`（exit 0）。**未进行桌鹅真实窗口拖动/右键/聊天的视觉验证，未截图/录屏；触控键盘未在真机弹出验证语音条位置与识别注入。**

## 构建与测试

在 Windows x64、Python 3.13、PowerShell 中从仓库根目录执行。以下使用独立测试数据目录，示例外部路径换成本机的 FFprobe 发行目录与原版桌鹅目录。

```powershell
Set-Location client
py -3.13 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-build.txt
$env:EVETECH_DATA_DIR = Join-Path $env:TEMP ("EveTech-test-" + [guid]::NewGuid())
& $py -X utf8 -m unittest discover -s tests -v
& $py main.py
```

- **本机构建环境（2026-12-20）。** 已升级到 Python 3.13.15（`%LOCALAPPDATA%\Programs\Python\Python313`，`py` 默认选择 3.13.15，3.11.4 保留可用）；项目虚拟环境 `client\.venv` 使用 3.13.15、PySide6 6.8.3 和 PyInstaller 6.22.3。官方安装器在本机静默安装时挂起，本次通过 python.org 的 NuGet 包解压并写入 `PythonCore\3.13` 注册键完成；Python313 和 Python313\Scripts 已加入用户 PATH 最前，新终端中的 `python`、`pip`、`py` 均解析到 3.13.15（旧终端需重开，`py -3.11` 仍可用）。在 3.13.15 下核心测试模块及 `quick_check.py` 通过，PyInstaller 构建和冻结版 `--quick-smoke-test` 通过。1.9.33–1.9.41 发布线由 3.11.4 构建；1.9.42 已用 3.13.15 构建并发布。
- 小改动先跑针对性测试，例如在 `client/` 运行 `& $py -X utf8 -m unittest discover -s tests -p 'test_ppt_track.py' -v`。文件传输同时覆盖 `test_native_transfer.py` 与 `test_transfer.py`（后者显式切到微信模式）；`test_transfer.py` 的 `test_sdk_callbacks_and_late_environment` 在源码快照缺少 `client/tools/transfer/WebView2.tlb` 时报错，可从完整安装包/构建产物复制该 SDK 目录作本地测试依赖，不要提交二进制。原生传输改动后曾测得 `test_native_transfer.py` 12 项通过，本轮文件增至 15 项并随下方 79 项回归通过；临时复制 WebView2 SDK 后 `test_transfer.py` 16 项全部通过，随后已移除临时目录；`quick_check.py` 通过。课件搬运包新增 `test_transport_package.py`（5 项）；课件加载和后台打包界面由 `test_video_page.py` 覆盖；WPS 兼容由 `test_wps_compat.py` 与既有 `test_office_detect.py`、`test_probe_verdict.py`、`test_opencheck.py` 覆盖；声音测试由 `test_sound_test.py` 覆盖（含默认音乐资产检查）；本机修复中心、恢复保护与批量重链由 `test_repairs.py` 覆盖。PPT 回归再覆盖 `test_track_log.py`、`test_powerpoint_errors.py`、`test_layered.py` 和 `test_monitor.py`。测试目录也兼容旧变量 `CLASSFIX_DATA_DIR`。冻结版 `--quick-smoke-test` 的报告路径要放在 Python 子进程可写的独立目录；系统 TEMP 下由 PowerShell 创建的目录在本机曾导致写入失败和进程不退出。
- **下载进度（本轮）回归。** 在 `client/` 下用离屏 Qt 运行以下 7 个测试模块，当前针对性结果为 `Ran 81 tests ... OK`：

```powershell
Set-Location client
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -X utf8 -m unittest tests.test_download_progress tests.test_native_transfer tests.test_desktop_goose tests.test_glass_workspace tests.test_update_wiring tests.test_wallpaper tests.test_wallpaper_online -v
```

- 上述回归中，`test_download_progress.py` 为本轮新建，覆盖软件更新原生条与玻璃 state、补丁回退提示保留与 `used_fallback` 重置、桌鹅百分比文案和 Workspace 投影、手机页进度行标记、静态两页的 dock、生成后的 controls 与独立下载器控制台进度；`test_native_transfer.py` 补充 tracked 下载完成/字节钳制/停止清理断言，`test_desktop_goose.py` 补充百分比文案与不定进度断言。另用 Chrome 无头验证了 `site/` 的下载中/完成/取消/HTTP 404 重试/弹窗内层级、EEO 页，以及原生传输手机页 8 MB 文件的下载进度、服务端状态和落盘大小一致；`client/setup/*.cs` 用 .NET Framework `csc` 配合 stub `Release.cs` 编译通过（exit 0），Python 语法检查通过。补齐测试依赖后，全量 `unittest discover` 跑出 `Ran 577 tests in 244.811s / OK (skipped=5)`（当时尚未包含最后新增的补丁回退测试）；最终代码又重跑 `test_update`、`test_download_progress`、`test_update_wiring` 共 42 项通过，其中 `test_download_progress` 7 项全过。
- 修改玻璃前端时，在 `client/` 用 Bash 执行 `bash examples/build.sh`，需要 Node.js、npm 和网络。检查并一起提交生成的 HTML 与相关许可。桌鹅助手需要 .NET Framework 4 的 C# 编译器和 v0.31 原版 SDK。2026-12-25 合并重建时 npmjs 多次 `ECONNRESET`，改用 `npm_config_registry=https://registry.npmmirror.com/` 与 `npm_config_replace_registry_host=always` 后构建成功；只把生成的 `controls.html` 写回仓库。
- 正式构建选空目标目录。构建脚本会拒绝覆盖已有的 `dist/EveTech`。Windows 组件下载需要网络或对应缓存。全新环境曾因缺少 `comtypes.gen` 导致打包版启动失败，保留脚本里的预导入和 PyInstaller 隐式导入。

```powershell
.\build-exe.ps1 -Python $py -FFprobeBundle C:\deps\ffprobe -DesktopGooseFolder C:\deps\DesktopGoose-v0.31
$smoke = Start-Process .\dist\EveTech\EveTech.exe -ArgumentList '--quick-smoke-test', 'quick.json' -WorkingDirectory $PWD -PassThru -Wait
if ($smoke.ExitCode -ne 0) { throw "冒烟测试失败，请查看 quick.json" }
Get-Content .\quick.json
```

检查完整的 `dist/EveTech/`，包括 `_internal`、`tools`、`licenses`、`examples`、`wallpapers` 和包元数据。确认 FFprobe 及许可、桌鹅助手和 Mod、WebView2 文件和 APO 安装器齐全。只复制 EXE 无法运行。桌鹅原程序通过作者渠道下载或用户导入。详见 [客户端说明](client/README.md) 和 [第三方许可](client/THIRD-PARTY.md)。

## 发布和更新

1. 每版同步更新根目录 `README.md`、`client/README.md`、`client/evetech/__init__.py`、`client/release-notes-<版本>.md` 和本交接。`write_package_meta.py` 自动将本版发布说明作为 `README.md` 放入完整包和增量包。核实待发布提交、版本和构建内容一致。用干净的发布目录，避免从用户实际运行目录打包。
2. 运行 `tools/release.py`，指定 `--source dist/EveTech --output release --base-url https://github.com/yhy-202612/classfix/releases/download/v<版本>/ --notes release-notes-<版本>.md`。必须把占位符替换成实际版本。默认地址仍指向旧站。此步骤会重写包元数据，先生成完整 ZIP 和清单，再做增量。
3. 每次发布默认提供前三个正式版各自直升新版的增量包。按实际发布顺序选取，跳过草稿、预发布和未公开的版本。额外支持的测试版不占这三个名额。逐版解压经校验的官方完整包，只有补丁的版本先用原基线还原。用同一解释器运行 `tools/make_delta.py --old <旧版EveTech目录> --new dist/EveTech --out delta --update-json release/update.json --patch-url <最终补丁URL>`。将输出 ZIP 按 URL 文件名复制到 `release/`，用 `tools/verify_delta.py --old <旧版EveTech目录> --new dist/EveTech --patch <补丁路径>` 逐文件比对还原结果。核对清单包含全部目标版本。若运行库不兼容或补丁体积超过客户端阈值，验证完整包回退并在发布说明中标明。
4. 将 `dist/sources/EqualizerAPO-src-1.4.2.zip` 复制到 `release/`，运行 `& $py tools/build_setup.py release` 生成统一下载器 `EveTechSetup.exe`。构建脚本另外生成的 `EveTechGooseSetup.exe` 只用于桌鹅。下载器绑定完整包，重新打包后须重新生成下载器。核对 `sha256.txt`、清单、所有资产的大小和摘要。
5. 将分支推送至 GitHub 后，以核对过的提交创建版本标签和草稿 Release。上传完整包、补丁、APO 对应源码、下载器、`update.json`、`sha256.txt`。确认资产完整后发布为 Latest 正式版。仅推代码不会触发客户端更新。可选的 `.github/workflows/assemble-release.yml` 用上版完整包和增量重建 ZIP，需要手动触发，不能代替构建新客户端。
6. 用旧客户端实际读取 [主清单](https://github.com/yhy-202612/classfix/releases/latest/download/update.json)，检查选包、下载、校验和暂存，并复核完整包及下载器链接。1.9.28 提供从 1.9.23、1.9.27 直升的补丁，已用 1.9.23 更新逻辑在线验证到暂存阶段。

## 未解决问题与下一步

按当前优先级安排，以下均未在目标教室大屏完整验收。

1. **Windows 真机复现 PPT 修复失败。** 上一轮 Wine 下 27 项针对性测试通过，扩大范围后 52 项中通过 51 项，`test_per_user_startup_shortcut_can_be_added_and_removed` 在缺少 PowerShell 的环境失败。先在 Windows 重跑，再分别验证无课件、编辑、修复失败、全屏、退出和重启后查日志。若仍漏报，记录 Office 版本、错误出现时间及脱敏日志，区分进程识别、取词与持久化问题。
2. **排查学校网络更新。** `update.py` 仅在主清单失败时回退到 [备用清单](https://aiclass.openplays.cn/classfix/update.json)。交接时备用仍为 1.9.23，可能使旧版在 GitHub 不通时显示无更新。优先验证两条链路，考虑显示实际来源和失败原因，协调站点维护者同步清单。
3. **补齐实机回归。** 原生局域网传输需在同 Wi-Fi 的 iPhone/Android 相机扫码，验证文字与中文/大文件上传下载、手机页下载进度与取消及切后台行为、接收目录、重名处理、防火墙提示、退出/隐藏后端口释放和校园网客户端隔离提示；目前仅完成离屏 Qt、本地回环 HTTP 与 Chrome 无头页面自动化，不代表实机验收。微信真实扫码收发和保存文件、Lively 下载应用、原生键盘与桌鹅在大屏上的行为仍需实测。对话框模拟、Wine 和离屏 Qt 测试不能替代真实 Office、微信或 Windows 桌面。
4. **下载进度真机验收。** 本轮只有离屏 Qt、Chrome 无头页面验证和 C# 编译检查，仍需在真机确认：真实 iPhone/Android 浏览器的 Safari/Chrome 下载大文件时的进度、取消、切后台/锁屏、Blob 保存与内存限制；真实部署站点的跨域/CORS、`Content-Length` 可见性、iframe 沙箱降级与原生 `<dialog>` 内浮层层级；真实 Windows 大屏上 WebView2 液态玻璃的软件更新和桌鹅进度条（含 `max <= 0` 不定进度、高 DPI、触屏）；统一下载器 `EveTechSetup.exe` 的桌鹅 marquee 切换、取消和重试；独立控制台下载器 `EveTechGooseSetup.exe` 在真实终端里的单行刷新；微信内置 WebView2 下载 UI。未真机验证前不要宣称这些场景已通过。
5. **WPS 实机验收。** 在只装 WPS 的教室机验证 WPS 保存的 `.pptx` 的打开测试、放映监视尝试、声音会话、内存跳过、加载 PPT 和课件搬运包；不同 WPS 版本对 `SlideShowWindows` 等自动化接口支持不同，未真机验证前不要宣称自动放映监视可用。WPS 原生 `.dps`/`.dpt` 目前需在 WPS 中另存为 `.pptx`。
6. **1.9.32 真机验收。** 一键校准需在有麦克风的教室机上实测 12 个频点的录制、静音/权限失败提示、取消后无残留；轻量版安装器需实测完整包下载、删除清单、缺少 `examples` 时的启动与后续升级。触控键盘语音条需在真机验证位置、点击不抢焦点、中文识别结果注入与 Win+H 回退；桌鹅需实测拖动扑腾、右键停/继续、左键呼出对话前的站姿与草窝资源显示（当前只有构建与 `Smoke.exe` 通过）。
7. **继续压缩总启动耗时。** 1.9.33 已将 `create_window` 核心成本压到约一半，但完整到窗口仍受 PySide6 固定导入约 0.8–1.0 秒限制；2026-12-25 又测得主要等待已转移到液态玻璃：原生窗口约 2.0–2.6 秒可见，冷 WebView2 配置的玻璃首帧约 8.4–10.1 秒，暖配置约 3.2–3.4 秒。若还要求总启动再降 50%，需要轻量首屏、预暖 WebView2、拆分首屏玻璃组件或延后导入非当前页面模块等架构改造，并先在目标教室机测量首次打开页面的容器创建成本。
8. **合并后的全量回归。** `test_overlay.py` 的 70ms 动画时序断言在整套测试满载时偶发失败、单独运行通过；下次测试前先复测并确认是否属于既有 flaky。全量运行 `test_transfer.py` 需临时从完整安装包复制 `client/tools/transfer` 的 WebView2 SDK，测试后移除，不提交二进制。
9. **发布工具补全。** `ship.py build` 不生成 DSP 模块；干净环境需先运行 `tools/build_dsp.py`（需要 x64 MinGW g++）或携带已验证的 `evetech/_dsp_binary.py`，否则打包版会缺少实时音效。`ship.py publish` 也不会上传 `EveTechSetup.exe` 与 `EqualizerAPO` 源码，构建下载器需要可写 `TEMP/TMP`，组件缓存也需要可写目录；1.9.42 和 1.9.43 均在发布时手动补齐这些步骤。
10. **玻璃模式的内存策略。** `--background` 启动且窗口从未显示时已不再加载 WebView2；窗口打开后液态玻璃仍常驻，约多占 0.4–0.5 GB。显式切回经典会释放，隐藏到托盘不会自动卸载，以免丢失未保存的玻璃表单草稿。若后续要做后台卸载，需要先定义草稿保护、延迟和恢复体验，再在低内存机器上实测。

## 后续维护

每次完成开发任务，同步修订受影响的章节和待办，注明已验证范围与未验证事项。分开记录源码版本和已发布版本，保留仍能帮助排障的失败方案。清理过期结论，不追加聊天记录、私人数据或凭据。
