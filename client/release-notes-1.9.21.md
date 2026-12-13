# EveTech 1.9.21

- 保留现有触控键盘开关。前台出现系统文本光标就请求显示 Windows 原生触摸键盘，不再等连续两次确认。浏览器等自绘输入框通过 Windows 辅助功能接口补充识别。
- 光标闪烁不会反复触发。离开输入框、停用功能或退出 EveTech 时不主动收起键盘，由 Windows 和用户控制。移除自动启动其他键盘的逻辑。
- 关闭桌鹅后可直接运行键盘助手。需要 Windows 系统提供可用的触摸键盘。
- 支持从 1.9.20 增量更新。首次安装可用 [EveTechSetup.exe](https://github.com/yhy-202612/classfix/releases/download/v1.9.21/EveTechSetup.exe) 或下载完整 ZIP。下载器可从 [作者的 itch.io 页面](https://samperson.itch.io/desktop-goose) 获取 Desktop Goose。随包 Equalizer APO 1.4.2 x64 按 GPL v2 分发。[对应源码](https://github.com/yhy-202612/classfix/releases/download/v1.9.21/EqualizerAPO-src-1.4.2.zip) · [上游项目](https://sourceforge.net/projects/equalizerapo/files/1.4.2/)
