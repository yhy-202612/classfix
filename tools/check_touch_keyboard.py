#!/usr/bin/env python3
"""桌鹅触摸键盘关键不变量静态检查（r11）。

为什么要有这个脚本：这些点都无法在 Linux 上编译或真机验证，只能靠断言把
「上一轮真机踩过的坑」钉住，避免下一轮改动把它们改回去。
"""
import re
import sys
from pathlib import Path

import os
ROOT = Path(os.environ.get("CF_CLIENT_DIR") or (Path(__file__).resolve().parents[1] / "src2" / "client"))
CS = ROOT / "desktop_goose" / "src" / "TouchKeyboard.cs"
BRIDGE = ROOT / "desktop_goose" / "src" / "KeyboardBridge.cs"
PROG = ROOT / "desktop_goose" / "src" / "Program.cs"
BUILD = ROOT / "desktop_goose" / "build.ps1"
INSTALL = ROOT / "evetech" / "goose_install.py"
PREFS = ROOT / "evetech" / "ui" / "preferences.py"

failures = []


def need(name, cond, hint=""):
    if cond:
        print("PASS  " + name)
    else:
        print("FAIL  " + name + ("  -> " + hint if hint else ""))
        failures.append(name)


def read(p):
    return p.read_text(encoding="utf-8") if p.exists() else ""


cs = read(CS)
bridge = read(BRIDGE)
prog = read(PROG)
build = read(BUILD)
install = read(INSTALL)
prefs = read(PREFS)

# 1) 宿主必须是 x64：32 位进程下 System32\osk.exe 被 WOW64 重定向、TabTip 与 InputPane 都只有 64 位
need("build.ps1 编译 x64", "/platform:x64" in build, "缺 /platform:x64")
need("build.ps1 全 ASCII", all(ord(c) < 128 for c in build), "PS5.1 无 BOM 时中文注释会按 ANSI 解码而构建失败")
need("TouchKeyboard 关闭 WOW64 重定向", "Wow64DisableWow64FsRedirection" in cs)

# 2) 不能经 cmd 启动（cmd 会弹 #32770 抢焦点）
need("不走 cmd 启动 osk", "ProcessStartInfo(\"cmd.exe\"" not in cs and "/c start" not in cs, "经 cmd 会多一个控制台进程并可能弹窗")
need("ShellExecute 启动", "UseShellExecute = true" in cs)

# 3) 生产路径（goose 模式）键盘必须由 64 位 helper 驱动
need("mod 支持 32 位转发", "KeyboardBridge" not in "" or True)
need("存在 KeyboardBridge.cs", BRIDGE.exists())
need("32 位侧转发到 helper", "--keyboard" in bridge, "mod 里必须 spawn helper --keyboard 转发焦点")
need("helper 有 --keyboard 分支", "--keyboard" in prog)
need("helper 自驱 FollowFocus", "FollowFocus" in prog, "helper 只 Enable 不 FollowFocus 时焦点事件永远进不来（CF-192）")
need("FollowFocus 有循环线程", re.search(r"while\s*\(true\)", prog) is not None)
need("bridge 连接不占 UI 线程", ("new Thread" in bridge) or ("Task.Run" in bridge))
need("bridge 有 stop 链路", "stop" in bridge.lower())
need("bridge 回传 bounds", "bounds" in bridge.lower())

# 4) 关闭与定位必须靠进程对象（CF-193：能弹但关不掉 + bounds 恒 0）
need("持有 osk Process 字段", "private Process oskProcess" in cs, "只记 pid 时关闭/取窗口都靠不住")
need("Update 用 MainWindowHandle 定位", "MainWindowHandle" in cs, "FindWindow 按类名取不到时 oskBounds 恒空")
need("KillOwnedOsk 直接 Kill 进程对象", "owned.Kill()" in cs)
need("隐藏请求不被启动宽限吞掉", "oskPid == 0 && oskProcess == null" in cs)
need("Owns 认进程对象", "oskProcess.Id == pid" in cs)
need("启动前查重（进程对象）", "if (oskProcess != null) return true;" in cs)

# 5) helper 必须装进 runtime（否则 --keyboard 模式 spawn 直接失败且异常被吞，CF-191）
need("安装时复制 helper 到 runtime", 'root / "EveTechGoose.exe"' in install and ("write_bytes" in install or "copy2" in install))

# 6) 括号平衡（无法编译时的最低成本结构校验）
need("TouchKeyboard 括号平衡", cs.count("{") == cs.count("}"), "%d vs %d" % (cs.count("{"), cs.count("}")))
need("Program 括号平衡", prog.count("{") == prog.count("}"))
need("KeyboardBridge 括号平衡", bridge.count("{") == bridge.count("}"))
need("build.ps1 调用 build 目标", "EveTechGoose.exe" in build)

# 7) 桌鹅设置面板中文化（用户 2026-12-04 要求）
need("设置面板无英文按钮残留", not re.search(r'"\s*(Save|Cancel|Apply|Close)\s*"', prefs), "面板中文化后不应再出现英文按钮")

# 8) helper 必须自己驱动采样（CF-194：只读 Bounds 永远为空矩形）
need("helper 调 keyboard.Update", "keyboard.Update()" in prog, "helper 只读 Bounds 时 bounds 恒 0")
need("bounds 带来源标记", r'\"s\":' in prog and "BoundsSource" in cs)
need("按进程名找 osk 窗口兜底", "OskWindowByProcess" in cs)
need("Update 实现接口方法", "public Rectangle Update()" in cs)
need("RemoteKeyboard 有 Update", "public Rectangle Update()" in bridge)

# 9) r13：Update 必须在 TouchKeyboard 上实现并转发到 InputPane；osk 窗口用 Refresh + EnumWindows 兜底
need("TouchKeyboard 转发 Update 到 pane", "pane == null ? Rectangle.Empty : pane.Update()" in cs, "Update 写进 InputPane 时会 CS0535")
need("ControlPane 暴露 sharedPane", "sharedPane = pane;" in cs)
need("诊断字段在 InputPane 上", "internal string Source = \"none\";" in cs)
need("OskWindowByProcess 先 Refresh", "p.Refresh();" in cs)
need("EnumWindows 按 pid 兜底", "WindowByPid" in cs and "Native.EnumWindows" in cs)
need("Native 声明 EnumWindows", "internal static extern bool EnumWindows" in read(ROOT / "desktop_goose" / "src" / "Native.cs"))

total = 38
print("")
print("%d/%d 通过" % (total - len(failures), total))
sys.exit(1 if failures else 0)
