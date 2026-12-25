# EveTech 1.9.43

**Classroom Troubleshooting Assistant** · 面向教师与电教委员的 Windows 原生桌面工具。支持 Microsoft PowerPoint 与 WPS 演示；WPS 的自动化能力随版本不同，详见下方说明。

## 1.9.43 更新

- 首屏切换更稳：液态玻璃完成首帧后才切到 WebView2；加载期间保留原生设置页，冷启动不再出现已经切到 WebView 但页面尚未绘制的空白。
- 随 Windows 以 `--background` 启动且主窗口从未打开时，不再提前创建 WebView2；从托盘打开窗口后才加载玻璃界面，降低开机后的常驻内存。
- 在「设置 → 外观 → 控件样式」选择「经典」并应用后，关闭并释放 WebView2 子进程；重新选择「液态玻璃」时再创建。经典界面可少占用约 0.4–0.5 GB 内存。
- 可通过「设置 → 更新 → 检查更新」升级；1.9.42 支持增量更新，1.9.41 及更早版本会使用完整包。首次冷启动的玻璃初始化仍可能耗时数秒，期间可继续使用原生设置页。详细数据见[1.9.43 发布说明](release-notes-1.9.43.md)。

## 1.9.42 更新

- 「设置 → AI 服务」改为模型配置页：可添加多个模型提供商，模板包括 DeepSeek、MiniMax 国内站、MiniMax 国际站和本机 Ollama，也可使用自定义 API；支持 OpenAI Chat Completions、OpenAI Responses、Anthropic Messages 和 Ollama 本机协议。每个模型可设置上下文窗口、最大输出、图片输入和推理等级；页面顶部可以切换当前模型，模型目录支持获取可用模型和恢复默认模型。
- 普通 API 密钥可在保存提供商时用 Windows 数据保护（DPAPI）加密保存在本机数据目录，编辑页会显示“使用已保存的 API key”并可清除。修改 API 地址或协议、删除提供商会清除旧密钥。DeepSeek 六位快捷码解锁出的密钥仍只保留在本次运行，不写入文件。
- 本版包含 1.9.34–1.9.41 的声音、课件跟踪、文件传输、桌鹅和圣诞帽更新；运行库升级到 Python 3.13，旧版自动更新会改用完整包。详细的模型配置和密钥行为见下方[配置 AI 辅助分析](#配置-ai-辅助分析)。

## 1.9.41 更新

- 通过 EveTech 启动桌鹅即可看到新圣诞帽。帽身、白色绒边、毛球和冬青随头部转向，覆盖 96 个方向。侧身和背身时帽檐自然遮挡眼睛，眨眼、拖动和入窝时都保持贴合。
- 显示时间为电脑本地日期 2026 年 12 月 23 日至 25 日。26 日自动摘帽。保留 1.9.40 的启动动画和拖动惯性。
- 在「设置 → 更新 → 检查更新」升级，支持从匹配的 1.9.40、1.9.38 和 1.9.37 正式版直接增量更新。离线时在「从文件更新」选择[对应版本的补丁 ZIP](https://github.com/yhy-202612/classfix/releases/tag/v1.9.41)，无需解压。升级后请重新启动桌鹅。

## 1.9.40 更新

- 按电脑本地日期，2026 年 12 月 23 日至 25 日桌鹅会自动戴上圣诞帽。走动、拖动和窝内休息时都会显示，26 日起自动摘下。
- 在「模块列表 → 文件传输 → 微信文件传输助手」打开页面时，后台准备 WebView2 接口。发送纯文字问题后，桌鹅会边走向屏幕边缘边等待回答，带截图的问答仍在气泡内显示。
- 前台启动时显示单行 EveTech 字标。背景经过两次粉紫色变化，随后在向红色过渡的同时淡出，露出主界面。初始化完成后可点击或按 Esc 跳过。后台自启、唤起已有实例以及关闭 Windows 动画效果时跳过启动画面。
- 通过 EveTech 启动桌鹅，按住拖动时双脚会交替抓地或滑动。快速松手后鹅会顺势滑行，再次按住即可停下。停稳再松手不会甩出去。
- 在「桌鹅 → 停步与驻足」使用 EveTech 停步时，鹅会在驻足前用约 1.4 秒缓慢走完最后几像素。原版停步模式保持原样。

在「设置 → 更新 → 检查更新」升级，或前往 [GitHub 发布页](https://github.com/yhy-202612/classfix/releases/tag/v1.9.40)。支持从匹配的 1.9.33、1.9.35 至 1.9.39 增量升级。

## 1.9.39 更新

- 「模块列表 → 文件传输 → 微信文件传输助手」直接显示连接进度，后台准备 WebView2 接口。二维码仍需联网加载，关闭会话后不会因后台任务完成而重新打开。
- 拖动桌鹅时，双脚随身体移动，转向时保持左右间距，松手后站稳。
- 桌鹅在桌面活动时，提交纯文字问题就会向较近的屏幕边缘走去，等回答就绪再拖回便签。请求可以取消。带截图的问答仍在气泡内显示。

请通过 EveTech 启动桌鹅。从「设置 → 更新 → 从文件更新」可选择与当前版本匹配的增量 ZIP。[升级说明和适用版本](release-notes-1.9.39.md)

## 1.9.38 更新

点桌鹅 → **Circle Screen** → 框选 → **Use selection**，截图缩到聊天栏里，直接输入问题。点 **Add shot** 可继续截图，最多 4 张。点缩略图放大圈画，点角上 × 移除。取消补截保留草稿。关闭 Windows 动画时直接显示缩略图。

使用支持图片输入的模型。每次发送前，确认当前图片、问题和文字上下文要交给的服务。带图回答留在气泡里，可以继续追问。追问时仍会发送栏内的图片，关闭气泡即清除图片。文字问答按原有桌鹅历史规则本地保存。纯文字拖便签和主窗口单图问答不变。

「设置 → 更新 → 检查更新」支持从匹配的 1.9.33、1.9.35、1.9.36、1.9.37 增量升级。[GitHub 下载](https://github.com/yhy-202612/classfix/releases/tag/v1.9.38)

## 1.9.37 更新

桌鹅经过浏览器、文件夹等窗口时，可以直接点鹅身或头颈打开对话，按住拖动，右键停下或继续。旧版有时把第一次点击交给了下方软件。现在无需先悬停，鹅旁边和走过的位置仍可操作原窗口。

从「设置 → 更新 → 检查更新」升级，或打开 [GitHub 发布页](https://github.com/yhy-202612/classfix/releases/tag/v1.9.37)。支持 1.9.33、1.9.35、1.9.36 的匹配版本增量更新。请通过 EveTech 启动桌鹅，独立运行的 Desktop Goose 不会加载本次修复。全屏归窝行为保持不变。实体触屏仍待验证。

## 1.9.36 更新

在「设置 → 更新 → 检查更新」中升级。支持从 GitHub 正式版 1.9.33 和 1.9.35 增量预发布版直升。运行库不匹配时会下载完整包。[GitHub 下载](https://github.com/yhy-202612/classfix/releases/tag/v1.9.36)

修复 Lively 已运行时仍提示下载安装的问题。「壁纸管理 → 刷新状态 → 已下载 → 应用」会优先使用当前用户和会话中正在运行的程序。商店版通过 Windows 应用标识调用，使用独立的壁纸库。在线卡片的「下载并应用」下载所选壁纸。

若提示无法读取路径，请让两个程序在同一账户下以普通权限运行，再刷新。商店版的实机播放仍待验证。如桌面未变化，可先在 Lively 壁纸库中选用，内置极光可用「导出极光 ZIP」导入。

## 1.9.35 更新

本次提供 GitHub 正式版 1.9.33 的 Windows x64 增量包。下载 `1.9.33-to-1.9.35.zip`，在「设置 → 更新 → 从文件更新」中直接选择 ZIP，无需解压。升级前请保存工作并关闭正在使用的跟踪控制台。

修复了液态玻璃模式下「本机修复中心」无法打开的问题。可从模块列表或左侧快捷入口进入。没有修复记录时仍可批量重链视频。

右键课件可以同时打开 PowerPoint 和跟踪控制台。支持独立版，保留现有默认打开方式。[设置、移除及日志说明](release-notes-1.9.35.md)

## 1.9.34 更新

- [整机音效](#整机音效)增加实时低音谐波、人声细节、三频段动态控制和双声道联动限峰。经典与液态玻璃使用同一组调节器。
- 升级不会改写已有设备配置。新设备默认载入平直均衡和实时增强草稿，确认后才会写入。[查看使用步骤和限制](release-notes-1.9.34.md)

## 1.9.33 更新

- 新增[整机音效总开关与外放推荐](#整机音效)。已有调音参数会保留，升级后不会自动改变系统声音。
- 在「桌鹅 → 停步与驻足」关闭「原版停步」即可使用新版缓行。进入停步后速度逐渐降至来速的约五分之一，短暂保持后减至零。最后一步由原版逻辑完成，双脚依次归位，站稳后再计时。原有步速、驻足时间选项和桌鹅外观保留。
- 启动与交互更流畅：页面首次打开时再建立滚动容器，壁纸数据、图标和封面使用缓存，PowerPoint 后台监视在空闲时减少探测。

## DeepSeek 快捷码与桌鹅停步

专用包在「设置 → AI 服务」中编辑 DeepSeek 提供商，保留官方地址。在「API 密钥」里输入随专用包约定的六位快捷码，点击提供商编辑页的「保存」即可使用。首次运行不需要登记或粘贴完整密钥。六位快捷码解锁出的密钥只保留在本次运行，退出后需要重新输入快捷码。通用安装包不包含任何人的专用密钥，仍支持直接输入个人 API 密钥。

专用配置仅限 DeepSeek 官方接口。快捷码及解锁后的密钥只保存在当前进程内存，不写入设置数据库、Windows 凭据管理器或任何文件。普通 API 密钥的保存、清除和换地址行为见下方[配置 AI 辅助分析](#配置-ai-辅助分析)。

请像保管密钥一样保管专用包和安装目录。六位码可以被离线穷举，同一设备的其他使用者也可能访问已解锁的会话。请为共享设备使用单独限额的密钥，勿将专用包转发或上传。构建通用包请使用干净目录。

「模块列表 → 桌鹅 → 停步与驻足」现在显示 Mod 回报的停步模式和时间。点「恢复 EveTech 默认停步」会关闭原版停步，恢复全速减速 1.5 秒、前段制动力 145%、驻足 4–7 秒。保留原有走路速度、路线和其他设置。

## 文件传输与在线壁纸

「模块列表 → 文件传输」默认使用 **EveTech 原生传输**：电脑打开一个临时的局域网服务并显示二维码，手机连接同一 Wi-Fi 或热点后，用系统相机或任意扫码软件打开链接，即可在手机浏览器中向电脑发送文件，或下载电脑上添加的共享文件。电脑端接收的文件保存在 `%USERPROFILE%\Downloads\EveTech 文件传输\<会话时间>\`，不会自动打开；重名文件会自动追加后缀，不会覆盖已有文件。页面会显示二维码链接和接收路径，可复制链接或打开接收文件夹。离开页面、隐藏窗口、切换模式或结束会话都会停止服务并撤销二维码；同一局域网的设备若拿到二维码即可使用，因此请只在自己的设备处于可信网络时使用。该模式使用局域网 HTTP，不是端到端加密通道，不应在不可信网络或传输敏感文件时使用。Windows 首次监听可能弹出防火墙提示；可允许专用网络访问，但不要开放公用网络。

在模式栏切换到「微信文件传输助手」后，可用手机微信扫描[微信文件传输助手](https://filehelper.weixin.qq.com/)提供的二维码，在手机确认后收发文件。该模式使用独立的 WebView2 InPrivate 控制器，没有设置页的本机命令接口。扫码后如果「正在打开」持续约 15 秒，会尝试在当前隐私会话中重新打开官方首页一次。检测只返回界面状态编号，不传出页面文字。重试后如果仍卡住，点击「重新连接」获取新的二维码。请等文件传完再结束会话或离开页面。已下载的文件会留在电脑上。在系统浏览器打开的会话需自行退出。模式选择会保存；没有保存值时始终默认原生传输。

在「模块列表 → 壁纸管理」切到「在线壁纸」。默认「完整壁纸」提供 Rain、Fluids 两个实时项目和 12 段 ESO 高清视频。点卡片上的「下载并应用」即可设为桌面，无需先预览。来源和许可见 [ESO 署名](../wallpapers/eso/CREDITS.md)。

「Lively 动图」可直接点「应用动图」，由 Lively 按官网 GIF 的原始分辨率循环播放。动图不含商店版的交互和实时渲染，大屏建议优先选完整壁纸。翻页使用随包的小封面，目录在后台更新。见 [Lively 目录与封面来源](../wallpapers/lively/CREDITS.md)。

点击「下载并应用」，或从预览窗口点「仅下载」。极光天幕、已保存的项目和本机 Lively 壁纸在「已下载」中选择。文件保存在本地数据目录的 `wallpapers` 下，预览缓存放在各来源的 `previews` 子目录。应用时需要 Lively 桌面版，首次安装会在确认后下载并校验 [2.2.1.0 官方安装器](https://github.com/lively-community/lively/releases/tag/v2.2.1.0)，展示进度并等待用户完成安装。

从源码运行前，在 client 目录执行 `python tools/bundle_components.py . --transfer-only`，准备微软 WebView2 加载器和类型库。Windows 打包脚本已包含此步骤。

## 教室电脑怎么启动

1. 运行 [EveTechSetup.exe](https://github.com/yhy-202612/classfix/releases/latest/download/EveTechSetup.exe)，选择保存位置后点「开始下载」。也可将同一版本完整 ZIP 放在下载器旁，或自行解压并保留整个 `EveTech` 文件夹。每版下载器只接受与其内置版本、大小和 SHA-256 匹配的完整包。旧目录不会被覆盖。
2. 双击 `EveTech.exe`。目标电脑无需安装 Python，也无需管理员权限。从非标准目录启动时，可以选择安装完整程序到 `%LOCALAPPDATA%\Programs\EveTech` 并打开，或继续使用原目录。安装不会覆盖已有程序，也不会删除原副本或诊断数据。如果受限进程无法写入目标目录，请用资源管理器手动复制完整的 `EveTech` 文件夹。首次运行还会询问是否为当前用户启用开机自启。
3. 关闭主窗口后 EveTech 继续在系统托盘运行。双击托盘图标可重新打开，托盘菜单可以暂停监视或完全退出。
4. 打开 PowerPoint 后，EveTech 会静默检查已保存的 Open XML 课件，并在右下角按故障类型提示。能读取 PowerPoint 媒体错误对话框时，会显示报错原文。
5. 进入有视频的放映页后，EveTech 检查 Windows 音量和静音状态。系统静音或音量低于阈值时，右下角显示音量滑块。可点击滑条跳到所选音量，也可拖动。调音期间可以继续放映，提示保留至手动关闭。

新安装的诊断记录和设置保存在 `%LOCALAPPDATA%\EveTech\evetech.sqlite3`。装过 ClassFix 的电脑会继续使用原有数据库，保留记录、设置和登录态。升级时先从托盘退出旧版，再解压并运行 `EveTech.exe`。在设置中保存一次开机自启选项，即可更新旧版的自启快捷方式。测试时可通过 `EVETECH_DATA_DIR` 指定单独的目录。

## 从源码运行

在 Windows 10 22H2 或 Windows 11 x64 上使用 x64 Python 3.11–3.13（1.8.21 起只支持 Windows 10 22H2 / Windows 11）。1.8.21 在 Windows 10 22H2 x64 / Python 3.12.14 上构建与验证。打开 PowerShell，切换到包含 `main.py` 的源码目录：

```powershell
py -3.13 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe main.py
```

如果装的是 Python 3.11 或 3.12，把首行的 `-3.13` 换成对应版本。若目标电脑不能联网，可在同架构、同 Python 版本的联网 Windows 机器下载 wheels，复制后离线安装：

```powershell
py -3.13 -m pip download --only-binary=:all: -r requirements.txt -d wheels
& .\.venv\Scripts\python.exe -m pip install --no-index --find-links .\wheels -r requirements.txt
```

## 课堂排障

### 课件右键跟踪

在「PPT 跟踪 → 设置课件右键跟踪」中确认添加，或将独立版 PowerPointTrace.exe 放在固定目录运行并选择 1。右键课件选择「用 PowerPoint 打开并跟踪」，Windows 11 可能需要「显示更多选项」。选择一个入口设置即可，移动文件前先移除。独立版选择 2 可移除菜单。不会修改默认关联。

控制台记录本机观测时间、启动进程、已核实的课件状态和放映页、可读弹窗以及 Windows Application 新事件。红底显示已识别的错误，黄色提示读取失败或警告。未核实的文档关联有单独标记。按 L 查看本地日志，Q 或回车结束跟踪，保留 PowerPoint。日志包含本机路径和原文。窗口轮询可能遗漏瞬时消息，无法还原 PowerPoint 内部没有对外提供的调用链。

### 后台自动监视

- 支持 `.pptx`、`.pptm`、`.ppsx`、`.ppsm`、`.potx` 和 `.potm`。旧版二进制 `.ppt` 需先在 PowerPoint 中另存为上述格式，后台才能读取其媒体结构。
- 打开课件时，后台读取每页视频引用并用 FFprobe 检查真实容器和音视频编码。外部链接丢失、媒体无法读取、或媒体不符合 PowerPoint 推荐的 MP4 / H.264 / AAC 组合时才提示。扫描过程不显示进度窗口，也不会修改课件。
- 放映监视通过当前页媒体形状或课件扫描结果确认视频页。播放器从播放或暂停转为未就绪时，EveTech 会单独提示播放状态异常。能读取 PowerPoint 原生媒体错误对话框时会显示原文，未确认关联页码时省略页码。
- 开启「设置 → 后台监视」中的 PowerPoint 监视后，EveTech 同时读取打开、修复、保存、导出、打印和加载项等原生报错。发现新报错时显示可滚动原文，并保存到本机「诊断记录」。未知报错仍保留原文；PowerPoint 内部控件未公开的内容可能读不到。
- 只在当前放映页确实含视频时检查音量。同一次放映中，同一页只提醒一次。音量滑条调整 Windows 默认媒体输出的系统总音量，默认提醒阈值为 25%，可在「设置 → 后台监视」修改。
- 第一条提示从屏幕右侧滑入右下角。新提示从右下方进入，同步把已有提示向上推。旧提示可以部分或完全移出顶部，不占用相邻屏幕。下方提示关闭后，仍在显示期内的旧提示会向下滑回。提示不抢 PowerPoint 的键盘焦点。
- 媒体故障会写入本地「诊断记录」，包括已知课件名、页码、检测依据，以及读到的 PowerPoint 原始报错或接口错误码。在「设置 → 后台监视」可调整报错弹窗停留时间（1–60 秒，默认 12 秒），保存后从下一条显示的弹窗生效。底边白线从左向右填满后，弹窗从右侧滑出。鼠标移入报错提示时暂停计时，移开后继续。
- 监视期间订阅 Windows Application 中的 PowerPoint 崩溃或无响应事件，按报告 ID 查找可访问的已有 Windows 错误报告。出现实际播放异常且能确认关联的 PowerPoint 进程时，可采集最多 8 秒 ETW。是否可采集取决于本机 Windows 权限。可在设置中关闭短时追踪。
- 开机自启使用当前用户的 Windows“启动”文件夹，不需要管理员权限。移动免安装文件夹后，请启动一次新的 `EveTech.exe`，再到设置中重新保存开机自启选项。

### 低配置教室电脑

- 自动课件检测一次只处理一份课件，课件内重复使用的视频只探测一次。后台 FFprobe 以较低的进程优先级运行，给正在使用的程序留出 CPU 时间。
- 每 5 秒用开源 `psutil` 读取一次系统内存。连续两次达到 85% 或可用内存低于 800 MiB 时提醒，弹窗用百分比和进度条显示占用。关闭后冷却两分钟，持续高占用才会再次提醒。也可以点击「1 小时内不再提醒」，此选择在重启 EveTech 后仍有效。
- 课前关闭 PowerPoint，再点「优化内存」和「确认优化」，并允许 Windows 管理员授权。短时运行的辅助进程依次处理全局工作集、文件缓存、已修改页、待机页、低优先级待机页、注册表整理和物理页合并。这些操作会影响前台程序，重新加载内存页可能使程序短时变慢。检测到 PowerPoint 后跳过剩余操作。 [旧 PCL 社区版内存优化源码](https://github.com/PCL-Community/PCL-CE/blob/7b5c912ffa29ef5554d069e7605d3faa99238c4a/PCL.Core/App/Tools/MemSwapService.cs)
- 优化结果保留到手动关闭。弹窗显示整机可用内存和占用率的前后实测值，以及每项操作是否成功、跳过或失败。可以从同一弹窗打开 Windows 任务管理器。

### PPT 视频

只想查看课件里的视频时，打开「PPT 视频诊断 → 检索课件视频」，选择课件。表格按幻灯片顺序显示页码、文件名、来源和状态；选中一行点「播放所选视频」，或双击该行，即可在 EveTech 内预览本地视频。网络链接不打开，失效链接不能播放。预览不会修改课件，也不能替代 PowerPoint 放映试播。想快速加载课件时，也可以直接点视频播放器卡片里的「选择 PPT 并加载…」，它会打开同一份课件视频清单。

「课件搬运包」按钮会把选中的课件和本机找到的外链视频复制到新文件夹，并只修改副本里的相对链接；原课件保持不变。包内附带 `manifest.json` 和 `使用说明.txt`，未找到的视频会明确列出。首版只打包课件和外链视频，不包含音频、字体和其他附件；请把整个文件夹一起复制到教室电脑，而不是只复制 PPT。

选择点击无反应、报错、画面异常或有画面无声音，选中课件和出问题的幻灯片视频。原视频可作为补充，也可以在没有课件时单独检测。向导会根据已识别的引用和回答调整问题。

- PPTX 通过幻灯片与媒体的关系表区分嵌入和外部链接；页码按课件中保存的幻灯片顺序显示。
- 外部本地视频不存在时，先在桌面、下载、文档与 U 盘按同名/相近文件名找回，可一键把课件里的链接指回找到的文件（自动备份原课件为 `.bak`）；嵌入媒体丢失或关系损坏则需用原视频重新插入。
- 兼容性以实际容器与码流为依据。PowerPoint 推荐 MP4 + H.264 + AAC。检测兼容组合后，仍需在教室电脑试播。 [Microsoft 支持](https://support.microsoft.com/en-us/powerpoint/video-and-audio-file-formats-supported-in-powerpoint)
- 执行建议并保存课件后，点「重新检测」查看变化。放映后选「已恢复」或「仍有故障」。复测记录保留首次证据和最近一次结果。
- 支持本机 PPTX 结构检查。旧版 PPT 或加密课件可先在 PowerPoint 打开，再另存为可读取的 PPTX。网页、UNC 及可识别的映射共享链接显示为尚未检测。嵌入媒体大于 512 MB 时，可导出到本地后用「原始视频」探测。

### 本机修复中心

「本机修复中心」集中显示本机最近改写过的课件、修复前备份和当时替换的视频。每条记录都保存课件的修复后校验值和备份校验值；恢复前会检查课件是否在修复后又被修改，发现变化就停止恢复，避免覆盖老师的新内容。备份被发现改动或课件正在打开时也会拒绝恢复。所有记录保存在原有 `evetech.sqlite3` 的 `repairs` 表，不写入诊断记录或日志。

「批量重链」选择一个视频和多个 PPTX 课件，只会修复文件名相同的缺失外链视频，每个课件单独保留 `.bak` 备份。匹配不到同名缺失引用的课件会跳过并列出原因。

### WPS 演示

- 文件结构检查、视频诊断、加载 PPT、课件搬运包、外链修复和原生传输直接处理 Open XML 课件，不依赖 PowerPoint 本体；WPS 保存的 `.pptx` 同样可用。
- 打开测试依次尝试 `PowerPoint.Application`、`KWPP.Application`、`Kwpp.Application`、`WPS.Application`，结论会注明是否由 WPS 应答，不会把 WPS 的结果冒充成 Microsoft PowerPoint 的结论。
- 放映接口实测和后台监视会尝试连接 WPS 的自动化接口。WPS 能提供放映窗口接口时可读取当前页码和音量；某些版本或接口不可用时退回文件级扫描，UI 会提示改用「人工确认画面」。
- 声音诊断会识别 WPS 演示的音频会话；内存优化在 WPS 演示运行时也会跳过，避免打断上课。
- WPS 原生 `.dps` / `.dpt` 文件当前不会直接解析，请在 WPS 中另存为 `.pptx` 后再检测或打包。

### FFprobe

完整免安装包已经包含 LGPL 共享版 FFprobe 及其运行库。自行构建时也可以从 FFmpeg 下载页获取与电脑架构匹配的构建。将 `ffprobe.exe` 及共享构建所需 DLL 放在 EveTech 的 `tools` 子目录中，或在「设置 → 媒体检测」选择它。 [FFmpeg 下载](https://ffmpeg.org/download.html)

### 声音与教室设备

- 「声音诊断」通过 Core Audio 读取默认媒体输出、系统静音和音量、输出设备及 PowerPoint 音频会话。在 PowerPoint 播放有声内容时复测，更容易识别应用音量与实际会话的输出端点。声音设置和混音器按钮直接打开对应 Windows 页面。 [Core Audio 接口](https://learn.microsoft.com/en-us/windows/win32/coreaudio/core-audio-interfaces)
- 「课前巡检」读取活动显示目标、Windows 网络连接分类、PowerPoint 安装或进程状态，以及 Windows 识别到的摄像头及触控设备。屏幕信号、实际出声、成像和触控效果需要在教室确认。Windows 报告的 Internet 状态属于操作系统检测结果。

### 整机音效

**实时增强**　进入「声音诊断 → 整机音效」，选择正在播放的双声道设备。已有音效需手动打开「实时增强」。初次比较建议使用平直均衡，暂时关闭「固定音色修正」和「低音增强」。调低系统音量，点击「应用到整机」。首次使用将内置的 EveTechDSP1.dll 复制到 Equalizer APO 的 VSTPlugins 目录，可能需管理员确认。取消、缺失或校验失败时不会改写配置。

- 低音质感补充低频谐波，人声清晰增强咬字，动态平衡分别调节低、中、高频强弱。默认值依次为 55%、40%、50%。「重置增强」仅恢复这三项并开启增强草稿。峰值保护始终随实时增强开启，前瞻约 1.5 毫秒，组件输出的采样峰值上限约为 −1 dBFS。其他下游音效仍可能造成削波。
- 切换实时增强会停止持续同步，需重新确认应用。多声道设备只保留静态处理。原有的外放滤波现在叫「固定音色修正」。与实时增强同开时保留用于生成谐波的低频信号，单独开启时保留原来的 88 Hz 高通。
- 「音效总开关」同时停用或恢复所有已保存的 EveTech 输出配置，包括离线设备。关掉时停止同步，把参数保存在 APO 注释中，保留其他软件和原有 APO 设置。再次开启会恢复上次写入的参数。首次开启需确认当前设备的配置。切换前先降低音量，避免移除衰减后音量突然增大。
- 「收起音效」只折叠面板。「停止同步」保留当前效果。「恢复原设置」仅删除选中设备的配置。降级前请逐台恢复原设置。旧版本不识别实时配置，已复制的插件文件可保留。

在「声音诊断 → 整机音效」选择教室实际使用的播放设备。经典和液态玻璃共用同一套参数，曲线、滑块与文字跟随当前主题。可以拖动 12 个频点或用方向键微调，双击单点归零。预设和「重置」只改变均衡器曲线。「导入 / 导出」读写本地 JSON 参数，不包含设备名或可执行命令。

1. 在「接入指南」中点击「安装 Equalizer APO」，确认管理员权限并安装随附的 [Equalizer APO](https://sourceforge.net/projects/equalizerapo/)，在 Device Selector 或 Configurator 中为目标**播放**设备启用它，按提示重启。在 Windows 声音设置中开启此设备的音频增强。安装程序启动前会校验 SHA-256。
2. 刷新设备，选好曲线、低音增强、平衡和前级增益。建议保持「自动预留余量」开启。这是根据当前参数估算的静态衰减，无法消除上游音频或其他插件已经产生的削波。
3. 先调低外放音量，再点「应用到整机」并确认。默认只写入一次。勾选持续同步后，操作停顿约 450 毫秒再合并写入。切换设备、离开页面、收起面板或关闭自动预留时停止同步，保留最后一次写入。一键校准需另行确认，会播放测试音并用麦克风测量。
4. 在 PPT 或浏览器中实际播放核对。配置只影响所选播放设备，其他 Windows 用户也会受到影响。独占输出、禁用增强或绕过 APO 的驱动可能无效。左右平衡只对双声道输出生效。

每台设备单独保存一段配置。首次写入时在 APO 配置目录保留原始文件 `config.evetech.bak`。「恢复原设置」移除所选设备的 EveTech 配置段，其他内容保留。已断开的设备也可以移除配置。若配置在外部被改动，先刷新检查，EveTech 会拒绝覆盖修改过的管理段。

「频响预估」在 20 Hz 到 20 kHz 之间展示均衡、固定音色修正、120 Hz 低架滤波和前级增益的合成曲线。按 48 kHz 采样率、左右平衡之前的信号计算，移动指针或触摸图表可读出每个采样点的频率和增益。曲线不包含实时增强、其他 APO 插件、音箱和教室声学特性。

### 配置 AI 辅助分析

1. 已经下载 Ollama 模型时，先运行 Ollama，再打开「设置 → AI 服务」，点「添加模型提供商」，模板选「Ollama 本机」。确认地址 `http://127.0.0.1:11434`，展开「自定义设置」，在「模型目录」点「获取可用模型」后保存；在页面顶部「当前使用」选择模型。本机模式可以直接调用已下载的模型，无需登录或填写 API 密钥。首次加载可能较慢。 [Ollama Windows 文档](https://docs.ollama.com/windows)
2. 配置云端或自定义 API 时，点「添加模型提供商」，选择 DeepSeek、[MiniMax 国内站](https://platform.minimax.cn/docs/api-reference/text-openai-api) 或 [MiniMax 国际站](https://platform.minimax.io/docs/api-reference/text-openai-api)，或选择「自定义 API」。模板会填入显示名称、地址和默认模型。自定义提供商可选择 OpenAI Chat Completions、OpenAI Responses、Anthropic Messages 或 Ollama 本机协议；地址可填完整接口地址，也可填对应基址。填写同一站点的 API 密钥后保存，并在页面顶部选择当前模型。
3. 模型目录可逐个编辑模型 ID、显示名称、上下文窗口、最大输出 token 数、输入类型和推理等级；输入类型决定该模型能否用于截图或图片问答。页面顶部「当前使用」用于切换当前模型。支持模型列表接口的服务可在模型目录点「获取可用模型」追加模型，也可改回模板默认模型；不支持列表接口的服务可手动添加模型。
4. API 密钥可在编辑页输入并随提供商保存。普通密钥会用 Windows 数据保护（DPAPI）加密存放在当前用户的数据目录，重启程序后仍可使用；已保存的密钥只显示掩码，编辑页提供「清除已保存的 API 密钥」。修改 API 地址或协议、删除提供商会清除该提供商的旧密钥。DeepSeek 官方地址没有已保存密钥时，也可由启动时的 `EVETECH_AI_KEY` 提供；六位快捷码解锁的密钥仍只保留本次运行。
5. 在诊断结果页点「分析复杂情况」。选择通道和已执行的操作，检查预览，再点「确认发送并分析」。请求包括列入允许清单的检测状态、编码枚举、数值、选择题回答和少数错误码。课件、视频、路径、设备名和原始日志留在本机。
6. AI 回复以纯文本建议显示。按建议处理后可回到结果页复测。未配置 AI 时仍可完成本地诊断。

EveTech 的检测为只读。修复由教师通过 PowerPoint 或 Windows 设置执行。

### 截图问 AI

1. 点桌鹅，在气泡中选择 **Circle Screen**。也可以右键托盘图标选择「截图问 AI」，或点主窗口顶部的「截图问 AI」。
2. 在指针所在的显示器上拖出范围。拖动选区内部可移动，拖动四角可调整大小。确认选区后再圈画，可撤销、清空圈画或重新截图。
3. 输入问题，点「发送截图和问题」。确认预览、服务地址和模型后发送，回答会留在窗口里。

圈屏需要支持图片输入的模型。在「设置 → AI 服务」的模型选项中勾选「图片」输入类型，并选择支持视觉的 DeepSeek、Ollama 或其他服务模型。使用官方 DeepSeek 时可保留默认地址和模型，填写并保存 API 密钥；六位快捷码解锁的密钥只在本次运行有效。截图在确认前保留于内存中。 [Ollama 图片输入文档](https://docs.ollama.com/capabilities/vision) · [DeepSeek 图片输入文档](https://api-docs.deepseek.com/guides/vision/)

### Desktop Goose and touch keyboard

- 下载器默认直接从 [Samperson 的 itch.io](https://samperson.itch.io/desktop-goose) 下载 Windows v0.31，校验后放在本机 `EveTech/tools/DesktopGoose` 中。选择「模块列表 → 桌鹅 → 启用桌鹅 → 保存设置」。在非活动时段，可用「调试模式」验证。已有有效的原版目录会优先保留。
- 公开 ZIP 和增量包只提供 EveTech 助手与 Mod。桌鹅下载失败时仍能打开主程序，在「模块列表 → 桌鹅」点「一键下载安装桌宠」或「导入桌鹅 ZIP…」。单独更新不会删除用户下载的桌鹅。
- EveTech launches the original `GooseDesktop.exe` from a separate, verified copy. Approve the original **Mod Enabler Warning** when the process starts. The classroom Mod keeps the original drawing and Wander task, and excludes random pranks. Your separately installed copy and its settings stay intact.
- If Windows reports a downloaded file is blocked, select **Download & Set Up** or **Import Goose ZIP…** to install a verified copy. After setup, the EveTech tray menu has **Enable Desktop Goose** and a **Desktop Goose** submenu with **Ask Goose**, **Pause Desktop Goose**, and **Desktop Pet Settings…**.
- The goose roams quietly during school breaks, eye exercises, group exercises, and lunch break. It walks offscreen when the next class starts. The schedule applies on weekdays by default. **Debug mode: ignore the school schedule** lets the goose roam any time, including weekends.
- Select **Preview Goose** in **Desktop Pet** to see it for 30 seconds on the display with the Settings window. The status below the button shows whether the helper answered and reports any pause, full-screen, or setup issue.
- When a PowerPoint slideshow starts, the goose walks to its straw nest and crouches with its feet tucked in. Drag the nest to move the resting goose with it. Click to wake the goose without taking keyboard focus from PowerPoint. After 30 seconds without interacting with the goose or nest, the goose walks back to the nest's current position. **Pause Desktop Goose** hides the nest and the goose.
- Choose a provider and current model under AI settings. The desktop app handles custom API requests and only sends the final answer back to the Mod. Custom services have separate local histories per endpoint. The selected service receives the current question and relevant prior exchanges for that endpoint. Web search remains available with the default DeepSeek profile. Click the goose, select **Ask Goose** in the tray, or press `Ctrl+Alt+G` to open the bubble. Choose **Type Question** for a text answer delivered in Goose Not-epad, or **Circle Screen** to capture a region and read the answer there. If the goose is hidden, the text answer stays in the bubble. [DeepSeek content safety](https://api-docs.deepseek.com/guides/safety/)
- **Show the touch keyboard when editing text** works with Desktop Goose turned off. EveTech requests the native Windows touch keyboard as soon as it detects a foreground text caret. For custom editors it also checks UI Automation for an editable field. EveTech never requests dismissal when focus changes, monitoring stops, or the app exits. Windows and the user control dismissal. [Windows touch keyboard](https://support.microsoft.com/en-us/windows/hardware/input-devices/enable-and-disable-the-touch-keyboard-in-windows)

### 桌面壁纸

在「设置 → 桌面壁纸」选择「应用极光」，由已安装的 Lively 桌面版播放随包提供的极光 2.3。若使用 Lively 的微软商店版，可导出 ZIP 后拖进壁纸库。要在放映时暂停渲染，可在 Lively 的性能设置里选择全屏时暂停。

「启动 Bing 壁纸」会打开已安装的微软 Bing 壁纸应用，由该应用更新每日图片。可选在 EveTech 随 Windows 登录时启动它。也可从同一页面打开 Windows 的背景设置并启用 Windows 聚焦。

## 构建 EXE

构建脚本额外生成控制台版 PowerPointTrace.exe，并复制到应用的 tools 目录。仅调试右键入口时也可以直接运行 python ppt_trace.py。集成版与独立版共用 evetech/ppt_menu.py、ppt_trace.py 和 ppt_console.py。注册时会记住当前程序的绝对路径。


先安装支持 C++17 的 x64 MinGW-w64，确保 g++ 位于 PATH。构建脚本会先运行 python tools/build_dsp.py 生成音效组件及嵌入模块。源码调试实时增强也需要先执行这一步。

在 Windows 的源码目录运行以下命令。脚本生成 PyInstaller **目录式**应用，`dist\EveTech\EveTech.exe` 与同级 `_internal` 需一起使用。

```powershell
& .\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build-exe.ps1 `
  -FFprobeBundle C:\path\to\ffmpeg-lgpl-shared
```

这里的执行策略参数仅用于该次构建进程。`-FFprobeBundle` 接受已解压的 FFmpeg 目录，脚本会复制 `ffprobe.exe`、同目录 DLL 和许可证。可使用 `-Python`、`-Destination` 和 `-BuildDirectory` 覆盖路径。再次构建时可选择新的目标目录。将整个 `dist\EveTech` 压缩后分发。面向校内批量部署时，可由学校按自身流程为构建签名。 [Qt 的 PyInstaller 打包文档](https://doc.qt.io/qtforpython-6/deployment/deployment-pyinstaller.html)

To build the Desktop Goose helper, add `-DesktopGooseFolder C:\path\to\DesktopGoose-v0.31`. The script builds against the original Mod SDK with the .NET Framework C# compiler and installs the helper in `tools`. The same build produces the standalone `dist\EveTechGooseSetup.exe` downloader. The original Desktop Goose program and assets are distributed through the author's official download.

打包脚本还会做两件事：用 `tools\make_version_info.py` 依据 `evetech.VERSION` 生成版本资源（右键 exe → 属性 可看到版本号，不会与代码里的版本号走偏），并写入 `evetech-package.json`，供「从文件更新」识别包版本。

## 构建统一下载器

在 Windows x64 上按上文构建主程序，准备好 FFprobe 和桌鹅助手及 Mod。构建脚本从 SourceForge 下载并校验 Equalizer APO 1.4.2 的安装程序及对应源码，缓存路径为 `~/.cache/evetech`。请用干净的构建目录，不要从带有用户数据或桌鹅原件的运行目录打包。

```powershell
python tools/release.py --source dist/EveTech --output release --base-url https://github.com/yhy-202612/classfix/releases/download/v1.9.22/
Copy-Item dist/sources/EqualizerAPO-src-1.4.2.zip release/
python tools/build_setup.py release
```

每次发布请把版本号和下载地址一起更新。在生成完整包之后构建下载器，使用 Windows 自带 .NET Framework 编译器。将下载器、完整 ZIP、对应 APO 源码、更新清单和校验文件一起发布到同一 GitHub Release。每版下载器都绑定该版本的完整包，不能替换同名 ZIP。

## 发布与更新

程序自带更新能力，发布只需要产出一个压缩包和一份清单：

```powershell
& .\.venv\Scripts\python.exe tools\release.py `
  --source dist\EveTech --output release --notes release-notes.md
```

`tools\release.py` 会把目录打成 `EveTech-<版本>-Windows-x64.zip`、计算 SHA256 并生成 `update.json`。GitHub 发布时，将 ZIP 和清单都上传到标记为最新的 EveTech Release，使用 `--base-url` 指定该版本的 GitHub 下载目录。旧官网的清单继续作为 GitHub 访问失败时的备用通道。

用户侧的三种升级方式：

| 方式 | 用法 | 适用场景 |
|---|---|---|
| 自动检查 | 启动时静默检查（每天一次），有新版时托盘与状态栏提示；或在「设置 → 软件更新」点「检查更新」 | 能联网的机器 |
| 从文件更新 | 把 zip 拷到机器上，设置页点「从文件更新…」选中它 | 教室机器不能联网 |
| 手动替换 | 解压后覆盖原程序目录 | 程序入口被占用、替换失败时兜底 |

安全边界：只接受 HTTPS 下载地址（本机回环地址例外，方便自测）、强制核对 SHA256、压缩包内只允许单层目录、所有路径都做穿越检查；升级只替换程序目录，诊断记录与设置留在 `%LOCALAPPDATA%\EveTech`，不会被覆盖。

## 开发与发布（精简流程）

日常改动用一条命令验证，只跑 20 秒内的门槛，不跑全量测试、不截图、不预先构建：

```powershell
python tools/ship.py test                                   # 门槛：1～3 秒
python tools/ship.py test --tests tests/test_wallpaper.py   # 需要时再点跑相关用例
```

需要交付时用一条命令走完测试、构建、打包、发布：

```powershell
python tools/ship.py all --previous 1.9.12 --base-dir "$env:LOCALAPPDATA\Programs\EveTech" --notes 说明.md
```

`ship.py` 各步也可单独运行：`build`（PyInstaller 目录式构建）、`package`（全量包＋增量＋重建清单）、`publish`（提交差异文件 → 草稿 → 上传约 3.5 MB 增量 → GitHub 重建完整包并校验 → 打标签正式发布）。发布只提交与 `main` 有差异的文件；完整包不再从本机上传。

## 测试

```powershell
# 路径仅在 FFmpeg 和 FFprobe 未加入 PATH 时需要
$env:EVETECH_TEST_FFMPEG = 'C:\ffmpeg\bin\ffmpeg.exe'
$env:EVETECH_TEST_FFPROBE = 'C:\ffmpeg\bin\ffprobe.exe'
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

测试涵盖原生导航、诊断向导、后台课件扫描、PowerPoint 播放状态分支、右下角提示、系统音量调整、开机启动快捷方式、外链修复复测、重开后记录、真实 FFprobe、Windows Core Audio、课前巡检和本机模拟 AI 接口。编码集成测试在无法找到两个媒体工具时跳过。AI 测试需要允许本机回环连接。

没有 Windows 机器时，可以用影子测试跑「后台监视 + 右下角提示」的判定逻辑（会替换 Windows 专有的音量读取与开机自启，其余走真实源码）：

```bash
pip install PySide6-Essentials
QT_QPA_PLATFORM=offscreen python3 tools/test_monitor_linux.py
```

可对目录式发布包做冒烟测试。以下命令启动窗口、执行实机巡检并输出 JSON 后退出：

```powershell
$report = Join-Path (Get-Location) 'evetech-smoke.json'
$run = Start-Process .\dist\EveTech\EveTech.exe -ArgumentList "--smoke-test `"$report`"" -PassThru -Wait
$run.ExitCode
```

## 代码结构

| 模块 | 职责 |
|---|---|
| `evetech/ui/` | Qt Widgets 页面、向导、后台任务与结果展示 |
| `evetech/pptx.py` | 只读 PPTX 引用解析和本地 FFprobe 探测 |
| `evetech/find.py` | 缺失视频的本机查找与课件链接改指（改前备份、改后校验） |
| `evetech/flow.py` | 症状分支、依据、排序、建议与反馈后的复测路径 |
| `evetech/audio.py` | Windows 音频输出、音量和 PowerPoint 会话 |
| `evetech/preflight.py`、`evetech/pnp.py` | 显示、网络、PowerPoint 与即插即用设备 |
| `evetech/monitor.py`、`evetech/ui/overlay.py` | PowerPoint 后台监视与右下角放映提示 |
| `evetech/startup.py`、`evetech/ui/tray.py` | 当前用户开机自启与系统托盘常驻 |
| `evetech/ai.py` | 证据摘要、可配置接口与响应处理 |
| `evetech/update.py` | 版本比较、更新清单、下载校验、安全解压与替换脚本 |
| `evetech/storage.py` | SQLite 历史与设置 |
| `tests/` | 单元、Windows 集成与 Qt 操作测试 |

## 更新记录

### 1.9.22

- 桌鹅、截图问答和本地诊断的自选 API 共用模型设置。经典与液态玻璃界面支持 MiniMax 国内站、国际站、DeepSeek、自定义 API 和 Ollama。图片问答需要模型支持视觉输入。
- 第三方密钥留在主程序，换服务地址时不沿用原密钥。过滤模型思考内容，并要求模型用自然段作答，不使用标题和列表。

### 1.9.21

- 开启「编辑文字时弹出触控键盘」后，前台出现系统文本光标就请求显示 Windows 触摸键盘。自绘输入框通过 Windows 辅助功能接口补充识别。
- 切换焦点、停用功能和退出程序时，EveTech 不主动收起键盘。保留 Windows 自身的收起行为，不再启动其他键盘。
- 关闭桌鹅也可以独立使用触摸键盘，无需启动桌鹅聊天窗口。

### 1.9.20

- 报错、音量、播放和内存弹窗统一从底部往上叠放，最新一条保持在右下角。允许旧提示越过屏幕顶部，屏幕高度不再阻塞新提示。
- 连续报错按到达顺序滑入。第七条及后续报错无需等待前六条到期。移出顶部的报错继续计时，原文可在本机诊断记录中查看。

### 1.9.19

- 开启「设置 → 后台监视 → 监视 PowerPoint」后，EveTech 在托盘运行期间独立检查报错对话框，不需要先进入放映或成功打开课件。打开失败时显示可能原因、处理步骤和原文。读不到具体原因时会提示如何进一步核实。经典与液态玻璃模式都支持调整报错停留时间。
- 选择「选择课件进一步检查…」会进入「PPT 视频诊断 → 课件打不开或打开就报错」。手动选择文件并点击「开始打开测试」后才会开始检测。后台监视不自动打开或改写课件。
- 读取范围限于 PowerPoint 进程的可见报错对话框。对部分自绘对话框尝试使用 Windows UI 自动化接口读取静态文字。原文、可能原因和建议留在本地「诊断记录」。无法读取的自绘提示、过快关闭的对话框和无弹窗的退出可能无法捕获。

### 1.9.18

- 恢复 AI 服务设置，支持单独控制触控键盘，优化桌鹅拖动和内存提醒关闭行为。

### 1.9.17

- 统一报错、音量、视频播放和内存提醒的图标、字体与操作区。报错默认显示两行，读到 PowerPoint 原文或接口错误码后展开，长原文可滚动查看。
- 新提示从右侧滑入已有提示上方，避免新提醒推走正在使用的音量条。关闭后下移补位，空间不足时排队，移到另一块屏幕后继续计时。
- 约 12 秒的报错进度条支持悬停暂停。音量、播放和内存操作保留手动关闭。

### 1.9.16

- 增加壁纸详细信息与五列预览，记住上次选择。下载器遇到已有安装时可以打开原版本或选择新目录。

### 1.9.15

- 增加统一下载器，支持校验本地完整 ZIP 和直接从作者站点获取桌鹅。
- 整机音效接入指南可启动随附的 Equalizer APO 安装程序。保留 WebView2 玻璃界面。
- 经典模式统一字体，修复频响副标题换行错位。

### 1.9.14

- 液态玻璃界面改用系统 WebView2 渲染，安装包不再内置 Chromium：完整包从约 219 MB 降到约 100 MB。
- 命令与状态经 WebView2 消息通道往返；桌鹅、壁纸管理等模块仍直接在玻璃层内操作。
- 修复玻璃层「已就绪但设置页尚未连信号」导致样式停在扁平回退的问题。
- 系统缺少 WebView2 运行时（或非图形会话）时自动使用经典界面，不再回退到内置引擎。

### 1.9.13

- 桌鹅与壁纸管理适配到液态玻璃网页层：两个模块的页面就在玻璃壳内渲染，切换时不再跳回原生窗口。
- 网页层可投影并回写文本输入框与停步参数数值框；密码框不投影，登录手机号与验证码只写不读。
- 安装进度、壁纸库刷新后会主动通知网页层重绘。

### 1.9.12

- 液态玻璃模式下，主导航和设置分区先让滑块移到选择位置，再滑动页面。跨页时沿途显示中间页，快速反向点按从当前画面接续。
- 在滑块移动时提前绘制页面和玻璃阴影，保留无 WebGL 设备的阴影和滑动反馈。路过的页面不触发诊断或保存。
- 经典模式更新导航、分区、开关、表单和卡片。五套配色可直接点选预览，支持复制本地诊断目录，窄窗口自动精简账号栏。
- 保留 1.9.11.2 的桌鹅和壁纸管理原生页面切换。

### 1.9.11.2

- 修复玻璃界面下打开「桌鹅」「壁纸管理」仍显示旧设置内容：切到这两个原生模块时把窗口从网页层切回原生层，回到其它页面再切回网页层。

### 1.9.11.1

- 修复玻璃界面下「桌鹅」「壁纸管理」点不开：导航曾折回设置页并互相递归，现在与其它模块一样直接打开各自页面。

### 1.9.11

- 「壁纸」模块升级为「壁纸管理」：分「我的壁纸」和「壁纸软件」两部分，列出极光天幕、Bing 每日壁纸和本机 Lively 壁纸库，点「应用」即可切换。
- 壁纸软件区显示 Lively 与 Bing 的安装和运行状态，经确认后可用 WinGet 下载安装或卸载，也可打开软件或官网手动处理。
- 新增暂停/恢复动态壁纸、添加本地 Lively 壁纸文件夹、刷新状态；应用和暂停都会刷新状态反馈。

### 1.9.10

- 设置保留「外观」「后台监视」「AI 服务」「更新」四个分区；桌鹅和壁纸回到独立模块，从模块列表进入，默认不显示在左侧快捷入口。
- 修正液态玻璃设置页的显示顺序：「外观与数据」标题位于主题预览和外观控件之前，「后台监视」标题位于监视开关与阈值设置之前；主窗口左下角显示当前版本。
- Windows 内置测试音通过系统接口播放，过短的缓存测试音会重新生成；修复 Qt 按钮点击时误把勾选状态当作业务参数的问题。
- 新增 `tools/quick_check.py`，为离线设置检查与可选的打包启动检查设定共用的 18 秒等待预算。

### 1.9.9

- 液态玻璃模式的主窗口改为单个本地 Web 页面，顶部四个主入口、侧栏和六个设置分区共用原版 GlassTabs。诊断、记录、账号和模块操作仍由 Python 执行。
- 切页取消同步截图。前后页面在同一条轨道上移动，移除旧页面前保持动画结束位置。快速连点时以最后选择的页面为准。
- 保留全窗主题扩散、经典模式、原生文件选择与系统确认窗口。没有 WebGL 的设备也可使用滑动选中效果。

### 1.9.8

- 修正切换外观时第一帧可能闪白的问题。波纹层就绪前保留原画面，保留全窗扩散、折射和粒子动效。

### 1.9.7

- 设置分为外观、后台监视、桌鹅、AI 服务、壁纸、更新六页。点顶部滑块或左右轻扫即可翻页，切页保留未保存的输入。
- 主导航、模块列表和诊断页共用玻璃控件和横向切页动效。保留经典样式。
- 主题菜单随窗口空间调整方向和高度。缩短应用外观时的等待，保留全窗波纹与粒子。切页或调整窗口大小可以打断过渡。

### 1.9.6

- 「账号与积分」从设置页独立为分页，点击右上角账号信息卡进入。分页内的「积分用途」卡可收起展开，列出消耗积分的 AI 诊断项，支持跳转到对应分页或直接开始分析；未满足条件（如尚未指定 PPT）的项目置灰并标注原因。
- 新增「PPT 跟踪」模块并默认启用：显示正在放映的课件与页码，汇总视频诊断、声音诊断、诊断记录等模块对它的针对性操作，可直接执行；不可用的操作会标注原因，也可在分页里关闭跟踪。
- 「PPT 视频诊断」首屏分左右两栏：左栏「课件视频查找」保留课件检索，并记住最近 5 个查找的课件；右栏「视频播放器」默认用独立进程的 EveTech 播放器打开视频（可调 0.5×~2× 倍速、拖动进度），也可改用系统默认程序或自选程序，并记住最近 5 个播放的视频。
- 放映进入含视频的幻灯片时，右下角出现「第 N 页有视频」黑色提示卡：点「使用 EveTech 播放」用原生播放器单独窗口播放，点「其他播放器…」可自选程序打开；同一页每次放映只提示一次，关闭即收起。
- 声音诊断新增「声音测试…」：默认播放随包的 10 秒 CC0 测试音乐（RADIO HUMMINGBIRD《true feelings》开头，带淡入淡出），也可自选音频文件；用 Windows 输出峰值把扬声器电平显示为实时进度条，结束时给出「检测到输出 / 输出很弱 / 未检测到明显输出」的结论。找不到音乐资产时回退为生成的提示音。软件只确认有音频输出，实际响声仍需人耳确认。
- 非标准目录启动且已存在安装时，弹窗提供「打开已安装的 EveTech」「重装为当前版本」（仅当前版本更高时出现；旧程序保留为同目录备份）和「继续运行当前副本」。
- 「原因与建议」按重要程度着色：红＝优先处理、橙＝需要确认、蓝＝参考建议，并带同色标签，声音诊断等所有诊断页与历史记录一致。

### 1.9.5

- 新增「模块列表」页：汇总全部模块并可直接打开。
- 「模块列表 → 自定义分页」可选择左侧快捷入口显示哪些模块，至少保留一个；默认仍为故障急救、PPT 视频诊断、声音诊断和课前巡检四个模块，选择会保存在本机。
- 桌鹅与壁纸从设置页分离为独立模块，默认不进左侧快捷入口，可在自定义分页中添加；设置页里的旧入口改为打开对应模块。

### 1.9.4

- 「PPT 视频诊断」新增课件视频检索表格，按页码显示来源和可用状态，可直接播放内嵌或本地链接视频，支持暂停、停止及拖动进度。
- 打包版前台启动时自检程序位置，经确认可复制完整程序到当前用户标准程序目录后启动，保留原副本及诊断数据，不覆盖已有安装。

### 1.9.3

- 在设置中接入原站的主题下拉、设置搜索、操作菜单、音量滑块、复选框、动作按钮和保存通知。
- 应用配色时，原站的中心波纹跨过整个 EveTech 窗口。沿用原站示例的方向、颜色和时序。

### 1.9.2

- 主页面与诊断记录支持触屏单指滚动，保留正常点按。
- 桌鹅可用性动态检测；一键下载安装显示进度，安装与启用分开，不跳过 Desktop Goose 的 Mod 授权。
- 启用壁纸时若缺少 Lively 或 Bing 壁纸，确认后可通过 WinGet 安装并重试。
- 启动时区分实例锁的权限错误和实际冲突；确认后仅可关闭已识别的同账户旧实例。

### 1.9.1

- 根据 Liquid Glass UI 的界面重做银灰与曜黑配色、导航框架、分段滑动透镜和控件。设置仍是启动页，五套配色可从外观中切换。
- 设置首页的分区导航、PowerPoint 监视开关和首屏操作按钮直接使用原站 GlassTabs、Switch 与 GlassButton，通过本地 Qt WebChannel 调用 EveTech。经典样式可切回原生控件。
- 本地示例目录按原站文档的方式排列，预览与源码可切换。

### 1.9.0

- 启动后直接打开设置，工作台改成纯控件布局。加入雾蓝、深海、松林、暖砂、石墨五套主题。
- 「外观与数据 → 交互效果示例」打开本地示例目录，可操作和查看上游各示例的源码。
- 调整桌鹅聊天风格，可自然接梗或表达不同意见，日常回复控制在一两句。
- 学术题逐步讲解。旧聊天内容仅在理解追问或当前问题确有需要时引用，联网时可查不熟悉的网络梗。
- 点击和关闭气泡时保留桌鹅的动作状态。桌鹅设置支持调节减速时长、前段制动力、驻足范围，也可选原版停步。

### 1.8.22

- 首页新增液态玻璃折射透镜，导航选中状态与设置开关平滑移动。支持深浅配色，可在「设置 → 外观与数据」切回经典样式。
- 桌鹅问答优先用一个字、一个词或一句话。学术推导保留必要步骤，题意不清的作文请求只回 `why`。

### 1.8.21

- 视频探测换回静态 FFprobe：只依赖系统 DLL，不再需要 VC++ 运行库；安装包从 108 MB 回到约 74 MB。
- 覆盖更新会清理旧版本残留的运行时文件（python312/313、libssl/libcrypto、api-ms-win-* 垫片），升级后目录与干净安装一致。
- PowerPoint 报错读取移到后台线程，主线程轮询不再被窗口扫描占用；PowerPoint 未运行时扫描间隔降到 3 秒。

### 1.8.20

- 扩展 PowerPoint 报错追踪，支持可读取的非媒体报错、原文滚动提示和本机诊断记录。
- 桌鹅闲聊尽量用一字回应，学术题保留必要步骤，作文要求不明确时先回 `why`。

### 1.8.19

- 在设置中添加极光天幕 2.3、Lively 壁纸导出、Bing 壁纸启动和 Windows 聚焦入口。
- 启动时的自动更新检查优先读取 EveTech 的 GitHub 发布清单。

### 1.8.18

- 桌鹅驻足时，制动逐渐减小到零。收脚时间随入停速度变化，约为 1–1.5 秒。

### 1.8.17

- 调轻桌鹅驻足前的制动和摩擦。走得较快时，原版的脚步动画能多迈一步再站稳。

### 1.8.16

- 桌鹅按当前速度和摩擦力减速，站稳后再停留约 4–7 秒。
- Windows 任务栏的分组窗口预览不会触发鹅窝。

### 1.8.15

- 桌鹅游荡停顿期间稳住当前位置和朝向。停顿结束后，继续由原版游荡任务选择下一段路线。
- 「截图问 AI」和桌鹅的圈屏选区不会触发全屏入窝。

### 1.8.14

- 浏览器和播放器等普通全屏窗口会在对应显示器上呼出鹅窝。退出全屏后按课程表恢复活动。
- 桌鹅游荡时每次停留约 4–7 秒。沿用原版的步态、速度和转向。

### 1.8.13

- 桌鹅以鹅的身份用提问者的语言回答不同话题。日常问题简答，学术问题讲清步骤和依据。
- DeepSeek 使用 V4.1 Flash 1017、高强度推理和官方联网搜索，回答附上引用的网址。Ollama 按当前模型的支持情况开启思考。
- 桌鹅聊天共用一份历史，历史随应用重启保留。每次提问带上最近六轮及最多两轮相关的早期对话。历史保存在数据目录的 `goose-chat.jsonl`。使用 DeepSeek 提问会将本次问题和选中的历史片段发给 DeepSeek。

### 1.8.12

- 打开桌鹅聊天时，暂停桌鹅渲染窗口接收输入，气泡负责按钮和文本框。
- 开启触摸键盘后，聊天输入框直接显示 EveTech 屏幕键盘。离开文本框或关闭气泡时收起。

### 1.8.11

- 聊天气泡打开后由气泡接收点击，支持关闭、输入、圈屏和 Esc。
- 触摸键盘的 x64 助手在同一线程处理焦点、显示和隐藏，并把键盘区域回传给桌鹅。
- 开始放映时结束临时预览。放映结束后，桌鹅按课程表恢复活动，允许出场时从窝边继续走动。

### 1.8.10

- 修好 1.8.9 的编译错误（`Update()` 转发写在了内层 `InputPane` 之外）：`TouchKeyboard` 现在持有 `InputPane` 实例并转发采样，编译零 warning。
- bounds 仍然为 0 的第二个原因：`Process.MainWindowHandle` 在进程内首次读取可能是 0（窗口刚建/属子窗口），先 `Refresh()` 再读；仍为 0 时改用 `EnumWindows` 按 pid 找可见顶层窗口（不再依赖 `FindWindow("OSKMainClass")`，真机实测类名查找返回 0）。
- 兜底找到的 osk 窗口若确实由本次启动拉起，会认领其 pid，使 `Owns()` 成立，键盘抢前台后焦点自动还给输入框。

### 1.8.9

- 修好 1.8.8 遗留的「键盘位置回传恒为 0」：helper 只读了 `Bounds`，而真正采样窗口矩形的 `Update()` 只有鹅的 UI 定时器在调，helper 进程里没人调，于是回传永远为空矩形。现在 helper 自己按 200ms 驱动采样；`osk` 窗口的定位也加了按进程名取 `MainWindowHandle` 的兜底（真机实测该句柄非 0，而按窗口类名查找会失败）。
- bounds 回传附带来源标记（`owned` / `proc` / `none`），便于下次定位到底是进程对象没拿到还是窗口没找到。

### 1.8.8

- 修好「键盘弹出来就关不掉 + 键盘位置恒为 0」：之前只记 osk 的 pid，而 pid 要么是中间宿主、要么认领不到，导致关闭时找不到目标（Kill 落空），矩形定位也依赖按窗口类名 FindWindow，取不到就恒空。现在直接持有 osk 的进程对象，关闭时按对象 Kill、定位时用它自己的主窗口句柄，类名查找只作兜底。
- 隐藏请求不再被「启动期 8 秒宽限」吞掉：宽限只在还没拿到进程对象时生效，否则靠窗口类名判定的键盘一旦抢走前台，用户点任何窗口都收不起来。
- 收尾兜底不再经 cmd 调 taskkill（会多一个控制台进程、个别机器上还会弹窗抢焦点），直接调用 taskkill 并隐藏窗口。

### 1.8.7

- 修好 1.8.6 的「64 位键盘服务没被装进桌鹅运行目录」：安装运行时时只复制了官方文件与 mod，`GooseDesktop.exe` 同目录没有 `EveTechGoose.exe`，32 位一侧启动失败且异常被吞掉，键盘依然不弹。现在准备运行目录时会一并复制这个 64 位 helper（旧目录缺该文件时只退化为不做键盘兜底，不影响桌鹅本身）。
- 32 位一侧改为后台线程连接键盘服务，不再在 UI 线程上等 5 秒（会卡住桌鹅）。
- 键盘服务启动失败会写 `%TEMP%\evetech-keyboard-bridge.log`，不再静默失败。

### 1.8.6

- 修好「桌鹅开着时点了输入框还是不弹键盘」。1.8.5 把独立宿主改成了 x64（helper 模式已验证可拉起屏幕键盘），但默认运行方式是官方 GooseDesktop（32 位）加载 mod，键盘逻辑仍在 32 位进程里，osk 与 TabTip 依旧起不来。本版在 32 位一侧只做转发：启动同目录的 64 位 EveTechGoose.exe 作为键盘服务，由它执行真正的键盘显示/收起，并把键盘矩形回传给桌鹅用于气泡避让；鹅关闭或设置关闭时服务随之退出。
- `build.ps1` 的注释改为纯 ASCII：PowerShell 5.1 会把无 BOM 的脚本按 ANSI 解码，中文注释会直接导致构建失败。

### 1.8.5

- 修好「有触摸屏的电脑点了输入框还是不弹虚拟键盘」。根因：桌面鹅宿主此前被编译成 32 位（csc 对 exe 默认 anycpu32bitpreferred），而触摸键盘 TabTip、屏幕键盘 osk、InputPane 都是 64 位组件——32 位进程访问 `System32` 会被 WOW64 重定向到 `SysWOW64`，跨位数的 COM 调用也起不来。本版宿主改为按 x64 编译，直接调用系统组件，不再需要 cmd 中转（cmd start 在部分机器上会弹 #32770 错误对话框抢走焦点，反而把启动取消掉）。
- 键盘启动阶段给 8 秒焦点宽限：拉起过程中短暂抢前台不再被当成「用户离开输入框」，避免刚启动就被自己取消。
- 触摸键盘（TabTip）的启动路径改用 64 位 Common Files，32 位兜底形态下也能找对文件。

### 1.8.4

- Follow writable focus in EveTech and other applications. Switching between editors keeps the keyboard up, and leaving an editor closes it.

### 1.8.3

- 修好「点了输入框却不弹虚拟键盘」。原实现只走 Windows 触摸键盘；在没装触摸屏驱动、InkSupport 未激活或触摸键盘被策略禁用的教室电脑上，接口会返回成功但屏幕上什么都不出现。现在一秒内看不到键盘就自动切到经典屏幕键盘（osk.exe），并把焦点还给正在编辑的输入框；关掉输入框或关闭该功能时会一并收起屏幕键盘，聊天气泡也会给屏幕键盘让位。

### 1.8.2

- 重画草窝的交错稻草和枝叶。鹅走进窝后蹲低、收脚，拖窝会带着鹅。轻点唤醒，桌鹅闲置半分钟后走回移动后的窝。
- 回答便签恢复 1.8.0 的外观。

### 1.8.1

- 桌宠设置、聊天气泡、便签和鹅窝改用黑、白和鹅嘴的橙黄色。气泡贴着鹅嘴展开，鹅窝在放映开始和结束时淡入淡出。
- 从桌鹅打开的圈屏采用橙色选区和可在明暗背景上辨认的双色画笔。短动画跟随 Windows 的「动画效果」设置。

### 1.8.0

- 新增本机 Ollama 通道。可以刷新已下载的模型，并用于桌鹅文字提问、诊断分析和视觉模型的圈屏问答。

### 1.7.2

- The goose stays above the Not-epad while dragging it, so its beak remains visible at the edge of the window.

### 1.7.1

- **Type Question** uses the original Desktop Goose Not-epad task. The goose walks off-screen, fetches the text reply, and drags the original Not-epad window onto the desktop. The reply is selectable and can be copied after delivery.
- **Circle Screen** displays its answer in the screenshot window.

### 1.7.0

- Runs the original Desktop Goose v0.31 host with an EveTech classroom Mod and its original renderer and Wander task.
- Redesigned the compact goose chat. Circle Screen supports move, corner resize and explicit selection confirmation before annotation.

### 1.6.12

- Fixes an issue on Windows where a running Desktop Goose helper could stop receiving preview commands while idle. EveTech now uses a local named pipe restricted to the current Windows user.

### 1.6.11

- Desktop Goose preview appears immediately on the Settings display. The button reports startup, confirmation, timeout, or an early helper exit.

### 1.6.10

- Fixed assembly resolution for the verified Goose API when it is installed outside the EveTech folder. Goose preview starts independently of the DeepSeek client. Startup errors include the failed step and the affected file when available.

### 1.6.9

- Added **Download & Set Up**, **Import Goose ZIP…**, and a standalone Desktop Goose downloader.
- Desktop Goose startup errors report the Windows/.NET error code and show how to reinstall when downloaded files are blocked.

### 1.6.8

- Added **Preview Goose** and visibility status messages. The folder picker recognizes the original archive's outer folders, and framed maximized windows no longer count as full screen.

### 1.6.7

- The goose walks into its nest when a PowerPoint slideshow starts.

### 1.6.6

- 新增截图问 AI。支持区域截取、圈画标注、撤销和发送前确认。
- Added a draggable **Goose Nest** during PowerPoint slideshows.

### 1.6.5

- Added **Enable Desktop Goose** to the main tray menu, synced with Desktop Pet in Settings.
- Turning off Desktop Goose also closes its chat and releases the Ask Goose shortcut. The touch keyboard runs independently.
- Desktop Pet setup and save messages are in English.

### 1.6.4

- 项目更名为 EveTech。Windows 主程序、安装目录、版本资源和发布包使用新名称。
- Desktop Pet settings, tray actions, chat, and answer cards are in English. Debug mode lets the goose roam any time while still honoring slideshows, full-screen windows, and manual pause.
- Retained the touch keyboard fix. Existing ClassFix settings and diagnosis records remain available.

### 1.5.2

- 打开验证结束时只关闭本次打开的临时课件副本，保留 PowerPoint 中的其他课件及提示设置。

### 1.5.1

- 修复扫描告警盖掉放影音量弹窗，以及同一页的视频识别来源切换时意外收起音量弹窗。用户拖完滑块后才允许自动收起。
- 右下角按外部链接失效、嵌入媒体缺失、媒体读取、编码兼容性风险和 PowerPoint 播放异常分别提示。能捕获时显示 PowerPoint 原始报错。

### 1.5.0

#### 新增：真的打开一次

新增「打开验证」：不再只看文件结构，而是让本机 PowerPoint 真把这个课件打开一次，给出页数、耗时与失败原因。
打不开时按原因分类：文件损坏或格式不符、受保护的视图拦住、文件被别的程序占用、PowerPoint 组件注册坏了、进程意外终止，每条都附一种做法。
打开成功但页数比文件里登记的少，会明确提示「PowerPoint 丢弃了部分页面」，避免课堂上翻到某一页才发现缺页。
打开成功但个别页或形状渲染出错，也会单独列出，提前知道哪一页可能黑屏。

#### 新增：安全模式对比

同一个课件再用 PowerPoint 安全模式（/safe）打开一次，用来分清「是加载项拖累」还是「文件本身有问题」。
安全模式能开、正常模式打不开，基本可判定为加载项；两种都打不开，按文件损坏处理。

#### 新增：把 PowerPoint 自己的报错读出来

读取 Windows 事件日志里 PowerPoint 的崩溃记录，以及 Windows 错误报告（WER）里保存的崩溃模块与异常码。
检测前后对比 Office 的「禁用加载项 / 启动项 / 文档恢复」记录，新增即说明这次打开被 PowerPoint 拉黑或反复进入恢复。

#### 修复

只装了 WPS 的电脑不再白等 25 秒：安全模式对比仅 Microsoft PowerPoint 支持，检测到 WPS 时直接跳过并写明原因。
本机没有 PowerPoint、由 WPS 应答打开请求时，结论会明确标注「这是 WPS 的判断」，不会冒充 PowerPoint 的结论。
修复托盘「监视」开关拨动时报错、开关状态不同步的问题。
补齐 pywin32 依赖：缺少它会让所有课件都被判成「打不开」，属于发布级阻断。

#### 兼容性

本地记录、设置、登录态仍保存在 %LOCALAPPDATA%\ClassFix，覆盖升级不丢数据。
1.4.x 可以在线升级到 1.5.0；不能联网的机器把发布包拷过去用「从文件更新」。

### 1.4.1

- 修复：1.3.x 升到 1.4 时自动替换会中止、必须手动双击 `ClassFix-update-*.bat` 才装得上。根因是替换脚本用 `timeout /t 1` 等待旧进程退出，而脚本本身以无控制台方式启动（stdin 已重定向），`timeout` 会立刻报 “Input redirection is not supported” 并退出，等待逻辑形同虚设；改用 `ping -n 2 127.0.0.1` 计时，不依赖 stdin。
- 修复：「立即重启并更新」原来只调 `QApplication.quit()`，监视器与托盘还在，进程迟迟不退，替换脚本等到超时就中止。现在走主窗口的完整退出流程（停监视器、隐藏托盘），并在确认框里告知「自动替换没开始时可手动双击更新脚本」。
- 修复：机器上还挂着旧版本（如 1.1.x）托盘实例时，新版启动会因单实例守卫**静默退出**，用户看到的是「装好了但双击没反应」。现在会明确提示「已在运行，请先在托盘右键退出旧版」。
- 新增：上次自动更新失败时，启动后主动告知（状态栏 + 托盘气泡），不再无声失败。
- 新增：替换脚本在重启前校验新 exe 是否存在，启动失败会写入 `ClassFix-update.log`。

- 修复：只装 WPS 的教室电脑点「实测放映接口」不再被判「不是 Microsoft PowerPoint」而拒测，改为真建临时文稿放映一次，按「能否放映」给出结论；WPS 下提示改读页码/音量需人工确认。
- 新增：差异（增量）更新。发布包可附带补丁清单，程序按本地文件指纹挑选补丁，只下载变化的部分；差异超过全量包 50% 或 24 MB、运行库指纹不一致、补丁校验失败时自动回落全量下载。
- 新增：课件里视频引用失效时给出整篇汇总（不选视频也会提示），下拉每一条标注「本机找不到源文件 / 媒体已在课件内 / 网络或共享路径」，唯一缺失时自动选中。
- 新增：本机找回。对失效的外部链接按文件名在桌面、下载、文档、U 盘与其它磁盘搜索同名或相近视频，可一键把课件链接指回找到的文件；改前备份为 `.bak`、改后逐项校验，课件正被 PowerPoint 打开时拒绝写入。
- 测试：新增差异更新 36 项、本机找回 10 项、诊断页 3 项单测。

### 1.2.0

- 新增：程序内自动更新。设置页新增「软件更新」，可检查更新、下载并自动替换重启；启动时静默检查每天一次，有新版时用托盘气泡与状态栏提示，不打断上课。
- 新增：「从文件更新」，离线机器把发布包交给程序即可升级；支持选择任意版本的包，比当前旧时先确认。
- 新增：打包产物带版本资源（`--version-file`），右键 exe → 属性 可见版本号；包内写入 `classfix-package.json`。
- 新增：`tools/release.py` 一键产出发布包与 `update.json`，`tools/make_version_info.py` 由源码版本号生成版本资源。
- 安全：更新清单与下载地址必须是 HTTPS（仅本机回环允许 http）、强制校验 SHA256、压缩包只允许单层目录且逐项检查路径穿越、替换脚本用固定模板生成不留注入面。
- 兼容：升级只替换程序目录，诊断记录与设置保存在 `%LOCALAPPDATA%\ClassFix`，不会被覆盖；离线/无网机器不受影响。
- 测试：新增 24 项更新模块单测（版本比较、清单校验、下载与校验、安全解压、脚本生成、离线包识别）。

### 1.1.7

- 修复（重要）：只有 WPS Office 的电脑会被课前巡检误判成「已装了 PowerPoint」。WPS 会把注册表里 `App Paths\POWERPNT.EXE` 指向自己的 `wps.exe`，旧逻辑只检查这个文件在不在，于是报「找到 PowerPoint 安装文件」；本课的放映监视依赖的是 PowerPoint 的放映接口，在 WPS 上语义并不相同。现在会核对可执行文件名，检测到替代程序时明确提示「请确认使用 Microsoft PowerPoint，而不是 WPS 演示」。
- 修复：PowerPoint 退出后，「本次放映已提示过本页」的记录没有重置，重新打开同一课件的同一页不再提醒音量。
- 构建：`build-exe.ps1` 带 `-FFprobeBundle` 却在目录里找不到 `LICENSE.txt` 时会打印警告；`THIRD-PARTY.md` 补充分发前必须附 FFmpeg 许可文本的说明。
- 测试：新增 4 条 PowerPoint 判定用例（注册表读取与进程枚举打桩，不依赖 Windows，可在任何平台回归）。
- 文档：FFmpeg 许可口径改为「以包内 ffprobe 的实际构建为准」。`ffprobe -L` 才是权威，`-version` 不含许可行；已验证的 gyan.dev 构建是 GPLv3-or-later，因此分发包内附 GPLv3 全文而不是 LGPL。

### 1.1.6

- 修复：翻到同一课件的纯文字页、或放映另一份课件时，仍按「扫描到的最早视频页」弹出音量提示，且页码是错的。现在只有在当前放映页确实含视频时才提示。
- 修复：换页后系统音量已恢复正常，上一页的音量提示却不消失（换页时提前清零了内部状态，导致「收起提示」信号没有发出）。
- 改善：同一次放映中同一页只提醒一次，来回翻页不再反复弹窗；退出放映后重置。
- 改善：多屏放映时，提示位置与课件页码只取第一个可读的放映窗口，避免弹到另一块屏或引用另一份课件的页码。
- 改善：音量提示与格式提示互相隐藏，不再同时叠在右下角。
- 测试：新增 5 条用例覆盖上述行为，并新增 `tools/test_monitor_linux.py`，可在非 Windows 机器上跑后台监视逻辑回归（13 项）。
- 测试：修正视频页下拉框用例的时序竞态（stage 变化后要等控件真正可见），Windows 上不再偶发 `StopIteration`。

### 1.1.5

- 后台可在 PowerPoint 未提供播放器对象（视频尚未点击）时，仅凭媒体形状判定视频页并做预防性音量检查。
- 崩溃或强制退出残留的实例锁可以自动恢复，不再永久无法启动。
- 右下角提示改为自绘深色面板并加入上滑动画；音量提示与格式提示不再重叠。
