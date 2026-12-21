"""Explorer launch path. Keep Qt and the main app's single-instance gate out of it."""
import ctypes
from datetime import datetime
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

from . import ppt_menu, ppt_trace
from .opencheck import powerpoint_exe
from .storage import data_directory

# Office messages and filenames are untrusted terminal input. Retain line breaks
# with a continuation marker; never emit ANSI controls from the source text.
_CONTROLS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


def clean(text):
    raw = str(text).replace("\r\n", "\n").replace("\r", "\n")
    return _CONTROLS.sub(lambda m: ascii(m[0])[1:-1], raw).replace("\n", "\n    │ ")


class Console:
    def __init__(self):
        import msvcrt
        from ctypes import wintypes as w

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.SetConsoleTitleW("PowerPoint · 实时跟踪")
        self.output = open("CONOUT$", "w", encoding="utf-8", errors="replace", buffering=1)
        self.handle = w.HANDLE(msvcrt.get_osfhandle(self.output.fileno()))
        self.color = kernel.SetConsoleTextAttribute
        self.color.argtypes = (w.HANDLE, w.WORD)
        info = (w.WORD * 11)()
        if not kernel.GetConsoleScreenBufferInfo(self.handle, info):
            raise ctypes.WinError(ctypes.get_last_error())
        self.normal = info[4]

    def write(self, level, line):
        # High-contrast error background works with both dark and light themes.
        self.color(self.handle, {"错误": 0x4F, "警告": 0x0E, "提示": 0x0B}.get(level, self.normal))
        try:
            self.output.write(line + "\n")
            self.output.flush()
        finally:
            self.color(self.handle, self.normal)


class Journal:
    def __init__(self, console):
        self.console = console
        self.lock = threading.Lock()
        self.file = None
        self.folder = data_directory() / "PowerPointLogs"
        self.closed = False
        name = datetime.now().strftime("%Y%m%d-%H%M%S-%f") + f"-{os.getpid()}.log"
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self.file = (self.folder / name).open("x", encoding="utf-8-sig", errors="replace")
            self("信息", "日志", self.file.name)
        except OSError as exc:
            self("警告", "日志", f"仅显示在控制台，未保存文件 · {exc}")

    def __call__(self, level, source, text):
        with self.lock:
            if self.closed:
                return
            now = datetime.now().astimezone().isoformat(sep=" ", timespec="milliseconds")
            line = f"{now}  [{level}]  {source}  {clean(text)}"
            if self.file:
                try:
                    self.file.write(line + "\n")
                    self.file.flush()
                except OSError as exc:
                    self.file = None
                    self.console.write("警告", "日志写入失败 · " + clean(exc))
            self.console.write(level, line)

    def close(self):
        with self.lock:
            self.closed = True
            if self.file:
                self.file.close()


def deck_path(value):
    path = Path(value)
    if path.suffix.lower() not in ppt_menu.EXTENSIONS or not path.name:
        raise ValueError("请选择单个 PPT、PPTX、PPTM、PPS、PPSX 或 PPSM 课件。")
    if not path.is_file():
        raise FileNotFoundError(f"课件不存在或无法访问 · {path}")
    return path.absolute()


def launch(path, exe):
    # A Windows argument vector is quoted by subprocess. No command shell,
    # no file association fallback, and no control signals sent to Office.
    if not exe or Path(exe).name.lower() != "powerpnt.exe" or not Path(exe).is_absolute():
        raise FileNotFoundError("未找到 Microsoft PowerPoint。请检查 Office 安装。")
    # A frozen app's private DLL search path must not leak into Office.
    frozen = getattr(sys, "frozen", False)
    if frozen:
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        return subprocess.Popen([str(exe), str(path)], cwd=str(Path(exe).parent),
                                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    finally:
        if frozen:
            ctypes.windll.kernel32.SetDllDirectoryW(sys._MEIPASS)


def key_pressed():
    import msvcrt
    return msvcrt.getwch().lower() if msvcrt.kbhit() else ""


def trace(path, log, key=key_pressed):
    stat = path.stat()
    modified = datetime.fromtimestamp(stat.st_mtime).astimezone().isoformat(timespec="milliseconds")
    log("信息", "课件", f"{path}\n字节数={stat.st_size}  修改时间={modified}")
    log("提示", "操作", "Q 或回车结束跟踪，保留 PowerPoint 运行。L 打开日志目录。")
    exe = powerpoint_exe()
    if not exe:
        raise FileNotFoundError("没有找到 Microsoft PowerPoint，未调用其他演示软件。")
    scope = ppt_trace.Scope(str(path), time.time())
    stop = threading.Event()
    threads = []

    def start(name, worker, *args):
        def run():
            try:
                worker(scope, stop, *args, log)
            except Exception as exc:
                log("警告", name, "该项跟踪中断 · " + ppt_trace.error_detail(exc))
        thread = threading.Thread(target=run, daemon=True, name=name)
        thread.start()
        threads.append(thread)

    try:
        subscribed, scanning = threading.Event(), threading.Event()
        start("事件订阅", ppt_trace.watch_events, subscribed)
        start("对话框读取", ppt_trace.dialog_reader, scanning)
        for ready, source in ((subscribed, "事件订阅"), (scanning, "对话框读取")):
            if not ready.wait(.8):
                log("警告", source, "初始化未完成，可能遗漏启动初期的事件。")
        prior = ppt_trace.existing_instance()
        if prior:
            scope.prior = prior[0]
            scope.bind(*prior)
            log("提示", "已运行实例", f"PID={prior[0]} · 尚未确认课件归属")
        scope.since = time.time()
        log("信息", "启动请求", exe)
        child = launch(path, exe)
        born = ppt_trace.process_start(child.pid)
        if born is not None:
            scope.bind(child.pid, born)
        log("信息", "启动进程", f"PID={child.pid} · 等待课件路径确认，已有实例可能接管。")
        scope.launched.set()
        start("COM 读取", ppt_trace.watch_com)
        began = time.monotonic()
        pending = True
        while not stop.wait(.1):
            code = child.poll() if child is not None else None
            if code is not None:
                log("警告" if code else "信息", "启动进程",
                    f"PID={child.pid} 已退出  ExitCode=0x{code & 0xffffffff:08X} · 继续监听")
                child = None
            if pending and time.monotonic() - began > 8:
                pending = False
                if scope.host is None:
                    log("警告", "状态", "尚未从自动化接口确认目标课件。请查看 PowerPoint 窗口或弹窗。")
            ch = key()
            if ch in ("q", "\r", "\n", "\x1b"):
                break
            if ch == "l":
                try:
                    os.startfile(str(log.folder))
                except OSError as exc:
                    log("警告", "日志", exc)
    finally:
        stop.set()
        for thread in threads:
            thread.join(.35)


def main(args):
    if sys.platform != "win32":
        return 2
    try:
        console = Console()
    except OSError as exc:
        ctypes.windll.user32.MessageBoxW(None, str(exc), "无法创建跟踪控制台", 0x10)
        return 1
    log = Journal(console)
    try:
        if len(args) != 1:
            raise ValueError("请右键选择一份课件。")
        trace(deck_path(args[0]), log)
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        log("错误", "跟踪启动或运行失败", ppt_trace.error_detail(exc))
        log("提示", "操作", "按回车或 Q 关闭。")
        while key_pressed() not in ("\r", "q", "\x1b"):
            time.sleep(.1)
        return 1
    finally:
        log("信息", "结束", "已停止本次跟踪。")
        log.close()
