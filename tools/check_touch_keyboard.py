#!/usr/bin/env python3
"""触摸键盘兜底的静态不变量检查（沙箱里无法跑 C#，用它守住这 6 条语义）。

背景：1.8.2 及以前，InputPane.SetVisible 返回 S_OK 而屏幕上什么都不出现——
接口"成功"不等于用户看见。这组断言把那次事故的教训固化成机器检查。

用法：python3 tools/check_touch_keyboard.py [TouchKeyboard.cs 路径]
"""
import os
import re
import sys

DEFAULT = "client/desktop_goose/src/TouchKeyboard.cs"


def body_of(src, signature, last=False):
    """取某个方法/块的函数体（按大括号配平）。last=True 取最后一处（同名方法有多个重载时）。"""
    i = src.rfind(signature) if last else src.find(signature)
    if i < 0:
        return ""
    j = src.find("{", i)
    if j < 0:
        return ""
    depth = 0
    for k in range(j, len(src)):
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
            if depth == 0:
                return src[j:k + 1]
    return src[j:]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    src = open(path, encoding="utf-8").read()
    ctrl = body_of(src, "internal Rectangle Update()")
    show = body_of(src, "private bool StartOnScreenKeyboard")
    close = body_of(src, "private void CloseOwnedOnScreenKeyboard")
    touch = body_of(src, "private Rectangle TouchBounds")
    launch = body_of(src, "private void LaunchOsk")
    dispose = body_of(src, "public void Dispose()", last=True)
    enable = body_of(src, "public void Enable(bool value)")
    checks = []

    def check(name, ok, detail=""):
        checks.append((name, ok, detail))

    check("根据可见窗口复核显示请求", "if (!Pending)" in ctrl and "transition.ElapsedMilliseconds" in ctrl)
    check("兜底延迟按触摸能力分档", "fallbackDelay = TouchCapable()" in src and ">= fallbackDelay" in ctrl)
    # 三个条件缺一不可：否则有触摸屏的机器会多弹一个 osk，或 osk 已开时重复启动
    triple = all(x in ctrl for x in ("TouchBounds(legacy)", "WindowBounds(osk)", "!touchBounds.IsEmpty || !oskBounds.IsEmpty"))
    check("切换 osk 前同时排除「触摸键盘可见 / 已显示 / osk 已在」", triple,
          "缺 LegacyVisible 会在触摸键盘正常时多弹一个 osk")
    check("启动 osk 后把焦点还给输入框", "GetForegroundWindow() == osk" in ctrl and "SetForegroundWindow(oskEditor)" in ctrl,
          "不还焦点时按键会打到 osk 自己身上")
    check("InputPane 释放时收起 osk",
          "KillOwnedOsk(" in dispose or "CloseOwnedOnScreenKeyboard(" in dispose)
    check("关闭键盘功能时即使没有记录输入框也投隐藏请求",
          "if (!value)" in enable and "Request(lastEditor, false)" in enable)
    check("osk 直接 ShellExecute 启动（宿主 x64，不经 cmd）",
          "UseShellExecute = true" in launch and "cmd.exe" not in launch,
          "1.8.5 起宿主按 x64 编译，ShellExecute 可直接解析 System32；cmd start 会弹 #32770 抢焦点导致启动被取消")
    goose_dir = os.path.dirname(os.path.dirname(os.path.abspath(path)))
    build_path = os.path.join(goose_dir, "build.ps1")
    build = open(build_path, encoding="utf-8-sig").read() if os.path.exists(build_path) else ""
    check("宿主编译为 x64",
          "/platform:x64" in build and "/target:winexe" in build,
          "csc 对 exe 默认 anycpu32bitpreferred，64 位系统上也跑成 32 位 → osk/TabTip/ITipInvocation 全是 64 位组件，调用必败")
    check("TabTip 启动优先取 64 位 Common Files", "CommonProgramW6432" in src,
          "32 位进程的 CommonProgramFiles 指向 Program Files (x86)，TabTip 只在 64 位目录")
    check("启动期焦点宽限（8 秒内不把焦点抖动当隐藏请求）",
          "changedAt" in ctrl and "8000" in ctrl and "focusLost" in ctrl,
          "osk/TabTip 拉起过程会短暂抢前台，曾被判成用户离开输入框 → 启动被自己取消")

    # 32 位 mod（官方 GooseDesktop 里）不能自己管键盘：必须转发给同目录的 x64 helper。
    src_dir = os.path.dirname(os.path.abspath(path))
    def sibling(name):
        p = os.path.join(src_dir, name)
        return open(p, encoding="utf-8-sig").read() if os.path.exists(p) else ""
    program = sibling("Program.cs")
    bridge = sibling("KeyboardBridge.cs")
    app = sibling("GooseApplication.cs")
    check("按进程位数选择键盘实现（32 位走转发）",
          "KeyboardPane.Create" in app and "IntPtr.Size == 8" in bridge and "RemoteKeyboard" in bridge,
          "mod 被 32 位 GooseDesktop 加载时，TouchKeyboard 仍在 32 位进程里，osk/TabTip 起不来（CF-190 实测）")
    check("x64 helper 提供 --keyboard 服务入口",
          "--keyboard" in program and "RunKeyboardServer" in program,
          "转发端需要同目录 EveTechGoose.exe 以 --keyboard 启动，否则 RemoteKeyboard 连不上")
    check("转发端启动同目录 helper 并回传键盘矩形",
          "EveTechGoose.exe" in bridge and "--keyboard" in bridge and "bounds" in bridge,
          "气泡需要键盘矩形避让，helper 必须每 200ms 回传")
    check("转发端断开时通知 helper 退出",
          "stop" in bridge and "Dispose" in bridge,
          "鹅关闭后 helper 不能继续持有 osk/TabTip")
    server = body_of(program, "private static void RunKeyboardServer")
    check("x64 helper 自己驱动 FollowFocus",
          "FollowFocus()" in server and "Thread.Sleep" in server,
          "FollowFocus 是 Request 的唯一入口；helper 里没有 GooseApplication 的 180ms policy 循环，不自驱则 osk 永不启动（CF-192）")
    check("转发端连接在后台线程（不阻塞 UI）",
          "new Thread" in bridge and "Connect(name)" in bridge and "Connect(2000)" not in bridge.replace("client.Connect(2000)", ""),
          "GooseApplication 构造在 UI 线程上，同步 Connect(5000) 会把桌鹅卡住 5 秒（CF-191 现场）")
    check("helper 缺失时写日志而不是静默失败",
          "evetech-keyboard-bridge.log" in bridge and "failed" in bridge,
          "spawn 异常被空 catch 吞掉后只剩 5 秒超时，无法定位（CF-191）")
    goose_install = os.path.join(os.path.dirname(os.path.dirname(src_dir)), "evetech", "goose_install.py")
    install_src = open(goose_install, encoding="utf-8").read() if os.path.exists(goose_install) else ""
    check("安装 runtime 时复制 64 位 helper",
          "EveTechGoose.exe" in install_src and "pairs.append" in install_src,
          "只复制 stock + mod，GooseDesktop 同目录没有 helper，32 位一侧必然连不上（CF-191）")
    check("build.ps1 不含中文注释（PowerShell 5.1 按 ANSI 解码无 BOM 文件）",
          all(ord(ch) < 128 for ch in build) if build else False,
          "中文字符在无 BOM 的 ps1 里会被按 ANSI 解码，直接导致构建失败（CF-190 实测 line 28）")
    check("osk.exe 存在性判断在禁用 WOW64 重定向区间内",
          "Wow64DisableWow64FsRedirection" in launch and "File.Exists" in launch,
          "32 位宿主里 System32\\osk.exe 会被重定向到 SysWOW64，File.Exists 恒为假")
    check("osk 真实 pid 按 OSKMainClass 窗口认领",
          "GetWindowThreadProcessId(osk" in ctrl or "oskPid = windowPid" in ctrl,
          "cmd start 返回的是 cmd 的 pid，直接拿来 Kill 会杀错进程")
    check("osk 启动失败保留请求重试", "oskAttempts" in ctrl, "一次失败不应永久没有键盘")
    check("osk 启动有重启抑制（时间 + 本周期一次）",
          "lastOskStart" in show and "2000" in show and "oskStarted" in show,
          "每 tick 重复启动会形成进程风暴（实测 1.3 个/秒、40 秒 52 个）")
    check("osk 在线程池启动（不重入 UI Timer tick）",
          "ThreadPool.QueueUserWorkItem" in src and "private void LaunchOsk" in src,
          "ShellExecute 在 UI 线程泵消息会重入 90ms tick，曾触发 0xc00000fd 栈溢出")
    check("关闭 osk 不只依赖 WM_CLOSE（UIPI 会拒）",
          "KillOwnedOsk(" in close and ".Kill()" in src,
          "osk 经 ShellExecute 静默提权，普通权限 PostMessage(WM_CLOSE) 会被拒（lastError=5）")
    check("触摸键盘可见性需同时满足「有触摸硬件 + 窗口真实可见」",
          "TouchCapable()" in touch and "WindowBounds(legacy)" in touch and "IsEmpty" in touch,
          "无触摸设备时 Location() 会误报区域，直接采信会把刚拉起的 osk 关掉")
    banned = [(r"\?\.", "空条件运算符 ?."), (r"\bnameof\s*\(", "nameof"),
              (r'\$"', "字符串插值"), (r"\bout\s+var\b", "out var")]
    viol = [desc + " @L%d" % (src[:re.search(p, src).start()].count("\n") + 1)
            for p, desc in banned if re.search(p, src)]
    check("按 C# 5 语法编译（/langversion:5）", not viol, "；".join(viol))

    bad = [c for c in checks if not c[1]]
    for name, ok, detail in checks:
        print(("PASS  " if ok else "FAIL  ") + name + (("  -> " + detail) if (detail and not ok) else ""))
    print("\n%d 通过 / %d 失败" % (len(checks) - len(bad), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
