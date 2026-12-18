# 第三方组件

EveTech 的目录式发布包使用未修改的 Python、PySide6 Essentials / Addons、Shiboken6、psutil、comtypes、pycaw 和 PyInstaller 运行时。Qt DLL 与 Qt for Python 二进制模块作为独立文件放在 `_internal` 内。可从同版本源码重新构建，或在与其兼容的 Qt for Python 环境运行随附的 EveTech 源码。

- Python 3.13.15 · [源码与许可证](https://www.python.org/downloads/release/python-31315/)
- Qt 6.8.3 · [源码](https://download.qt.io/archive/qt/6.8/6.8.3/single/) · [许可证](https://doc.qt.io/qt-6.8/licensing.html)
- PySide6 Essentials / Addons、Shiboken6 6.8.3 · [源码](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.8.3-src/) · [许可与致谢](https://doc.qt.io/qtforpython-6/licenses.html)
- psutil 7.2.2 · [源码与许可证](https://github.com/giampaolo/psutil)
- comtypes 1.5.0 · [源码与许可证](https://github.com/enthought/comtypes)
- pycaw 20251023 · [源码与许可证](https://github.com/AndreMiras/pycaw)
- PyNaCl 1.6.2 · [源码与许可证](https://github.com/pyca/pynacl) · 使用 libsodium 的 Argon2id 和 SecretBox 在本机解锁专用配置。
- pywin32 · [源码与许可证](https://github.com/mhammond/pywin32) · Windows 的课件打开验证与事件日志读取，Python 3.13 打包使用 308。
- PyInstaller 6.22.3 · [源码与许可证](https://github.com/pyinstaller/pyinstaller)
- Liquid Glass · 设置首页和随包示例使用上游 React 组件，固定到 `81a9f3aa223391c22fc56289734bfc2e73143d9c`。© 2026 Bilal Abdullah Gürşen。上游采用 [MIT 许可证](licenses/liquid-glass-MIT.txt)，打包依赖署名见 [LICENSES.txt](examples/LICENSES.txt)。 [源代码](https://github.com/bilalgursen/liquid-glass/tree/81a9f3aa223391c22fc56289734bfc2e73143d9c)

- QR Code generator library (Python) · Copyright (c) Project Nayuki · [MIT 许可证与源码](https://github.com/nayuki/QR-Code-generator) · 以 MIT 许可随客户端提供精简后的 `evetech/qrcodegen.py`，用于在本机生成文件传输二维码；不调用第三方二维码服务。
- 声音测试音乐《true feelings》（RADIO HUMMINGBIRD，文件 `assets/sound-test-music.wav`）· [Wikimedia Commons 来源](https://commons.wikimedia.org/wiki/File:RADIO_HUMMINGBIRD_-_161_-_true_feelings.ogg) · [CC0 1.0 公有领域贡献](https://creativecommons.org/publicdomain/zero/1.0/) · 原音频截取开头 10 秒并做淡入淡出、转为 PCM WAV；来源与许可说明见 `assets/sound-test-music.txt`。
- FFprobe / FFmpeg · [source and license](https://ffmpeg.org/legal.html) · 是否适用 LGPL 还是 GPL **以实际打包进去的 ffprobe 为准**，判断方式是运行 `tools\ffprobe.exe -L`：本机验证过的 gyan.dev essentials_build 为 `--enable-gpl --enable-version3`，即 GPLv3-or-later，对应发布包内必须附 GPLv3 全文（命名为 `tools\FFmpeg-LICENSE.txt`）。换成不带 `--enable-gpl` 的 LGPL 构建时才改附 LGPL-2.1 全文。

带 `-FFprobeBundle` 构建时，脚本会把 `tools\ffprobe.exe`（及同目录的 `*.dll`）复制进发布包，并在子目录里找到 `LICENSE.txt` 时一并放成 `tools\FFmpeg-LICENSE.txt`。若该目录没有许可文本，构建会打印警告：**对外分发前必须自行补上 FFmpeg 的许可文本**（参考 https://ffmpeg.org/legal.html），否则即违反 LGPL/GPL 的署名与许可要求。

- [Equalizer APO 1.4.2](https://sourceforge.net/projects/equalizerapo/files/1.4.2/) · Jonas Thedering，GNU GPL v2。随包提供未经修改的 x64 安装程序及许可证。相同版本的源码 `EqualizerAPO-src-1.4.2.zip` 与应用完整包在[同一发布页](https://github.com/yhy-202612/classfix/releases)提供。
- [Desktop Goose v0.31](https://samperson.itch.io/desktop-goose) · Samperson。原件由最终用户从作者页面获取，公开包中只包含 EveTech 助手和 Mod。
