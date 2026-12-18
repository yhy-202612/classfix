# EveTech 开发交接

EveTech（原 ClassFix）服务于教室里的 Windows 大屏，优先支持 Microsoft PowerPoint 与 WPS 演示。核心目标是在不打断授课的情况下发现问题，并留下课后能复查的证据。优先考虑 i5、8 GB 内存和触屏环境。WPS 的文件级诊断、打包和加载已接入；放映自动化按 WPS 版本能力尝试，目标教室的多版本真机验收仍待完成。

## 当前基线

- 仓库 [yhy-202612/classfix](https://github.com/yhy-202612/classfix)，当前开发分支 `main`，跟踪 `origin/main`。最近核实的正式版为 [v1.9.31](https://github.com/yhy-202612/classfix/releases/tag/v1.9.31)，发布提交 `07b3446`。此处记录发布基线，后续文档提交不会改变软件版本。
- 源码版本 **1.9.31**，以 [client/evetech/__init__.py](client/evetech/__init__.py) 的 `VERSION` 为准。最近正式发布为 1.9.31。根 README 和构建示例里的版本号可能滞后。在线版本另查 GitHub Latest Release 和它的 `update.json`。
- 1.9.31 已发布完整包（105,928,780 字节，SHA-256 `c0fe63a532b7f18888e1a0595677308247b24ea81fe32dab073391ec8f572198`）和 1.9.30→1.9.31 增量包（3,968,766 字节，SHA-256 `4f9c1bef1175a2bc9c414bd929f13056153d4e0c5d4e43579991ef64392b8bfd`）。本版由 Python 3.11.4 构建；旧版客户端按运行时指纹选择增量或完整包。已安装到本机 `%LOCALAPPDATA%\Programs\EveTech`，旧 1.9.30 安装目录保留备份 `%LOCALAPPDATA%\Programs\EveTech-1.9.30-backup-20261218-165155`。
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
| `evetech/update.py`、`delta.py`、`tools/`、`setup/` | 更新源、补丁选择与暂存、打包校验、统一下载器。 |

仓库根目录的 `server/` 是早期 Node 服务，`server-v2/` 为 TypeScript 服务、管理后台和共享类型。`site/`、`site-eeo/` 是独立部署的下载页。发布客户端不会自动部署网站或服务端。

## 已实现行为和容易回归的地方

### PowerPoint 排障

- **1.9.28 已拆开进程存在、COM 可用、已打开课件、正在放映四种状态。** 早期只看放映或 COM 时，打开失败、修复弹窗阻塞 COM 都可能显示未运行。现在开启后台监视即可按当前登录会话识别 PowerPoint 进程，独立扫描原生弹窗，在编辑模式也能读取活动课件。上课前即可用，无需全屏时切出。
- 打不开时先看「PPT 跟踪 → 查看详细日志」，核对进程、可用的 HRESULT、弹窗原文与时间，再对照近期 Application 事件。可复制、导出 TXT，或进入「检查打不开的课件」。本地 `office_dialog` 记录可跨重启读取。日志可能含路径，分享前脱敏。
- 对话框原文、事件、文件检查和推测原因要分开显示。窗口消失太快、控件不公开文本或系统没写事件都可能缺证据。未取得就标明未取得，不推断页码或唯一根因。保持进程外只读监视，验证使用副本，不能关闭教师已有的课件。ETW 只在满足播放异常、进程身份和权限条件时短时启用。
- 「PPT 视频诊断 → 课件搬运包」会复制课件、把本机可找到的外链视频收集到 `media/`，并改写**课件副本**里的相对链接；原课件不变。未找到、远程或损坏的引用会写入 `manifest.json` 和 `使用说明.txt`，不会假装已打包。首版只处理视频，不打包音频、字体和其他附件。打包结果使用新文件夹名，不覆盖已有包。
- 「视频播放器」卡片新增「选择 PPT 并加载…」，与选择视频并列，复用现有课件视频清单；不启动 PowerPoint，也不修改课件。`find.rewrite_copy_links` 复用了相对链接写回逻辑，修复了反斜杠路径在正则替换字符串中的转义问题。
- 「本机修复中心」使用 `evetech.sqlite3` 的新表 `repairs` 记录修复历史，不写入诊断记录或日志。每条记录保存课件、备份、原目标、新目标、替换视频、修复后课件哈希、备份哈希和恢复时间。恢复前会核对备份哈希、课件哈希和 `~$` 锁文件；课件在修复后又被编辑时会拒绝恢复，避免覆盖新内容。批量重链只匹配文件名相同的缺失外链视频，按课件独立备份并记录。

### 界面、桌鹅及系统功能

- 在线壁纸在经典和液态玻璃模式下均可从卡片直接应用。「完整壁纸」含 Rain、Fluids 和 12 段 ESO 视频。「Lively 动图」播放官网 GIF，不提供原作的实时交互。构建时须带上 `wallpapers/lively` 的本地目录和 93 张封面，网络刷新失败时仍能浏览。基于 1.9.31 源码在 Linux 离屏运行 `test_wallpaper`、`test_wallpaper_online`、`test_glass_workspace` 共 46 项通过，Wine 下同一组也通过。实测从网络获取 Rain、Fluids 和 ASCII Bloom GIF，目录含 91 个动图项目。仍需在 Windows 大屏上检查离线封面和 Lively 实际换壁纸。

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

## 构建与测试

在 Windows x64、Python 3.12、PowerShell 中从仓库根目录执行。以下使用独立测试数据目录，示例外部路径换成本机的 FFprobe 发行目录与原版桌鹅目录。

```powershell
Set-Location client
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-build.txt
$env:EVETECH_DATA_DIR = Join-Path $env:TEMP ("EveTech-test-" + [guid]::NewGuid())
& $py -X utf8 -m unittest discover -s tests -v
& $py main.py
```

- 小改动先跑针对性测试，例如在 `client/` 运行 `& $py -X utf8 -m unittest discover -s tests -p 'test_ppt_track.py' -v`。文件传输同时覆盖 `test_native_transfer.py` 与 `test_transfer.py`（后者显式切到微信模式）；`test_transfer.py` 的 `test_sdk_callbacks_and_late_environment` 在源码快照缺少 `client/tools/transfer/WebView2.tlb` 时报错，可从完整安装包/构建产物复制该 SDK 目录作本地测试依赖，不要提交二进制。原生传输改动后 `test_native_transfer.py` 12 项通过；临时复制 WebView2 SDK 后 `test_transfer.py` 16 项全部通过，随后已移除临时目录；`quick_check.py` 通过。课件搬运包新增 `test_transport_package.py`（5 项）；课件加载和后台打包界面由 `test_video_page.py` 覆盖；WPS 兼容由 `test_wps_compat.py` 与既有 `test_office_detect.py`、`test_probe_verdict.py`、`test_opencheck.py` 覆盖；声音测试由 `test_sound_test.py` 覆盖（含默认音乐资产检查）；本机修复中心、恢复保护与批量重链由 `test_repairs.py` 覆盖。PPT 回归再覆盖 `test_track_log.py`、`test_powerpoint_errors.py`、`test_layered.py` 和 `test_monitor.py`。测试目录也兼容旧变量 `CLASSFIX_DATA_DIR`。冻结版 `--quick-smoke-test` 的报告路径要放在 Python 子进程可写的独立目录；系统 TEMP 下由 PowerShell 创建的目录在本机曾导致写入失败和进程不退出。
- 修改玻璃前端时，在 `client/` 用 Bash 执行 `bash examples/build.sh`，需要 Node.js、npm 和网络。检查并一起提交生成的 HTML 与相关许可。桌鹅助手需要 .NET Framework 4 的 C# 编译器和 v0.31 原版 SDK。
- 正式构建选空目标目录。构建脚本会拒绝覆盖已有的 `dist/EveTech`。Windows 组件下载需要网络或对应缓存。全新环境曾因缺少 `comtypes.gen` 导致打包版启动失败，保留脚本里的预导入和 PyInstaller 隐式导入。

```powershell
.\build-exe.ps1 -Python $py -FFprobeBundle C:\deps\ffprobe -DesktopGooseFolder C:\deps\DesktopGoose-v0.31
$smoke = Start-Process .\dist\EveTech\EveTech.exe -ArgumentList '--quick-smoke-test', 'quick.json' -WorkingDirectory $PWD -PassThru -Wait
if ($smoke.ExitCode -ne 0) { throw "冒烟测试失败，请查看 quick.json" }
Get-Content .\quick.json
```

检查完整的 `dist/EveTech/`，包括 `_internal`、`tools`、`licenses`、`examples`、`wallpapers` 和包元数据。确认 FFprobe 及许可、桌鹅助手和 Mod、WebView2 文件和 APO 安装器齐全。只复制 EXE 无法运行。桌鹅原程序通过作者渠道下载或用户导入。详见 [客户端说明](client/README.md) 和 [第三方许可](client/THIRD-PARTY.md)。

## 发布和更新

1. 在 `client/` 更新 `evetech/__init__.py`、对应的 `release-notes-<版本>.md` 和本交接。核实待发布提交、版本和构建内容一致。用干净的发布目录，避免从用户实际运行目录打包。
2. 运行 `tools/release.py`，指定 `--source dist/EveTech --output release --base-url https://github.com/yhy-202612/classfix/releases/download/v<版本>/ --notes release-notes-<版本>.md`。必须把占位符替换成实际版本。默认地址仍指向旧站。此步骤会重写包元数据，先生成完整 ZIP 和清单，再做增量。
3. 每个支持的旧版都解压官方完整包。用同一解释器运行 `tools/make_delta.py --old <旧版EveTech目录> --new dist/EveTech --out delta --update-json release/update.json --patch-url <最终补丁URL>`。将输出 ZIP 按 URL 文件名复制到 `release/`，用 `tools/verify_delta.py --old <旧版EveTech目录> --new dist/EveTech --patch <补丁路径>` 比对还原结果。
4. 将 `dist/sources/EqualizerAPO-src-1.4.2.zip` 复制到 `release/`，运行 `& $py tools/build_setup.py release` 生成统一下载器 `EveTechSetup.exe`。构建脚本另外生成的 `EveTechGooseSetup.exe` 只用于桌鹅。下载器绑定完整包，重新打包后须重新生成下载器。核对 `sha256.txt`、清单、所有资产的大小和摘要。
5. 将分支推送至 GitHub 后，以核对过的提交创建版本标签和草稿 Release。上传完整包、补丁、APO 对应源码、下载器、`update.json`、`sha256.txt`。确认资产完整后发布为 Latest 正式版。仅推代码不会触发客户端更新。可选的 `.github/workflows/assemble-release.yml` 用上版完整包和增量重建 ZIP，需要手动触发，不能代替构建新客户端。
6. 用旧客户端实际读取 [主清单](https://github.com/yhy-202612/classfix/releases/latest/download/update.json)，检查选包、下载、校验和暂存，并复核完整包及下载器链接。1.9.28 提供从 1.9.23、1.9.27 直升的补丁，已用 1.9.23 更新逻辑在线验证到暂存阶段。

## 未解决问题与下一步

按当前优先级安排，以下均未在目标教室大屏完整验收。

1. **Windows 真机复现 PPT 修复失败。** 上一轮 Wine 下 27 项针对性测试通过，扩大范围后 52 项中通过 51 项，`test_per_user_startup_shortcut_can_be_added_and_removed` 在缺少 PowerShell 的环境失败。先在 Windows 重跑，再分别验证无课件、编辑、修复失败、全屏、退出和重启后查日志。若仍漏报，记录 Office 版本、错误出现时间及脱敏日志，区分进程识别、取词与持久化问题。
2. **排查学校网络更新。** `update.py` 仅在主清单失败时回退到 [备用清单](https://aiclass.openplays.cn/classfix/update.json)。交接时备用仍为 1.9.23，可能使旧版在 GitHub 不通时显示无更新。优先验证两条链路，考虑显示实际来源和失败原因，协调站点维护者同步清单。
3. **补齐实机回归。** 原生局域网传输需在同 Wi-Fi 的 iPhone/Android 相机扫码，验证文字与中文/大文件上传下载、接收目录、重名处理、防火墙提示、退出/隐藏后端口释放和校园网客户端隔离提示；本轮仅完成离屏 Qt 与本地回环 HTTP 自动化，不代表实机验收。微信真实扫码收发和保存文件、Lively 下载应用、原生键盘与桌鹅在大屏上的行为仍需实测。对话框模拟、Wine 和离屏 Qt 测试不能替代真实 Office、微信或 Windows 桌面。
4. **WPS 实机验收。** 在只装 WPS 的教室机验证 WPS 保存的 `.pptx` 的打开测试、放映监视尝试、声音会话、内存跳过、加载 PPT 和课件搬运包；不同 WPS 版本对 `SlideShowWindows` 等自动化接口支持不同，未真机验证前不要宣称自动放映监视可用。WPS 原生 `.dps`/`.dpt` 目前需在 WPS 中另存为 `.pptx`。

## 后续维护

每次完成开发任务，同步修订受影响的章节和待办，注明已验证范围与未验证事项。分开记录源码版本和已发布版本，保留仍能帮助排障的失败方案。清理过期结论，不追加聊天记录、私人数据或凭据。
