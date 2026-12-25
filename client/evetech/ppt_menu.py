"""An opt-in, per-user, single-file Explorer verb. Never change the Open verb."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys

EXTENSIONS = (".ppt", ".pptx", ".pptm", ".pps", ".ppsx", ".ppsm")
VERB = "用 PowerPoint 打开并跟踪"
OPTION = "--ppt-trace"
OWNER = "EveTech.PptTrace"
ROOT = r"Software\Classes\SystemFileAssociations"


def command():
    exe = Path(sys.executable).absolute()
    if getattr(sys, "frozen", False):
        if exe.name.lower() != "powerpointtrace.exe":
            exe = exe.parent / "tools" / "PowerPointTrace.exe"
        args = [str(exe)]
    else:
        # pythonw.exe cannot supply an interactive console.
        if exe.name.casefold() == "pythonw.exe":
            exe = exe.with_name("python.exe")
        args = [str(exe), str(Path(__file__).resolve().parents[1] / "ppt_trace.py")]
    if any('"' in s or '%' in s for s in args):
        raise ValueError("请将程序移至路径不含百分号的目录再注册。")
    return subprocess.list2cmdline(args + [OPTION]) + ' "%1"'


def _path(ext):
    return rf"{ROOT}\{ext}\shell\{OWNER}"


def _current(reg, ext):
    try:
        key = reg.OpenKey(reg.HKEY_CURRENT_USER, _path(ext))
    except FileNotFoundError:
        return None
    with key:
        try:
            owner = reg.QueryValueEx(key, "Owner")[0]
        except FileNotFoundError:
            owner = ""
        if owner != OWNER:
            raise ValueError(f"{ext} 右键项不属于本程序，已停止。")
        try:
            with reg.OpenKey(key, "command") as child:
                return reg.QueryValueEx(child, "")[0]
        except FileNotFoundError:
            return ""


def installed():
    if sys.platform != "win32":
        return False
    import winreg
    expected = command()
    return all(_current(winreg, ext) == expected for ext in EXTENSIONS)


def _write(reg, ext, value):
    root = reg.HKEY_CURRENT_USER
    path = _path(ext)
    if value is None:
        for name in (path + r"\command", path):
            try:
                reg.DeleteKey(root, name)
            except FileNotFoundError:
                pass
        return
    with reg.CreateKey(root, path) as key:
        for name, data in (("Owner", OWNER), ("MUIVerb", VERB), ("MultiSelectModel", "Single")):
            reg.SetValueEx(key, name, 0, reg.REG_SZ, data)
        with reg.CreateKey(key, "command") as child:
            reg.SetValueEx(child, "", 0, reg.REG_SZ, value)


def configure(enable):
    import winreg
    before = {ext: _current(winreg, ext) for ext in EXTENSIONS}
    target = command() if enable else None
    if enable and getattr(sys, "frozen", False):
        exe = Path(sys.executable)
        if exe.name.casefold() != "powerpointtrace.exe" and not (
                exe.parent / "tools" / "PowerPointTrace.exe").is_file():
            raise FileNotFoundError("缺少 tools/PowerPointTrace.exe，请补齐程序文件。")
    touched = []
    try:
        for ext, old in before.items():
            if old != target:
                touched.append(ext)
                _write(winreg, ext, target)
                if _current(winreg, ext) != target:
                    raise OSError(f"未能验证 {ext} 的右键菜单。")
    except OSError:
        for ext in reversed(touched):
            _write(winreg, ext, before[ext])
        raise
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
