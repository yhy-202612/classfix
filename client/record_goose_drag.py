"""Desktop Goose integration recording on a disposable GitHub Windows runner."""
import ctypes
import math
import os
from pathlib import Path
import subprocess
import time

import imageio_ffmpeg
import win32api
import win32gui
import win32process
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import Qt
from evetech.desktop_goose import DesktopGoose, AIConfig

assert os.environ.get("GITHUB_ACTIONS") == "true"
app = QApplication([])
cx, cy = win32api.GetSystemMetrics(0)//2, win32api.GetSystemMetrics(1)//2
print("Runner screen centre", cx, cy)
assert cx >= 360 and cy >= 220
panel = QWidget(None, Qt.FramelessWindowHint)
panel.setGeometry(cx-360, cy-220, 720, 440)
panel.setStyleSheet("background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #203046,stop:1 #363051);")
panel.show()
app.processEvents()
settings = {"desktop_goose_folder": str(Path(os.environ["EVETECH_DATA_DIR"])/"desktop-goose"/"v0.31"),
            "desktop_goose_enabled":"1", "desktop_goose_debug_always_show":"1"}
g = DesktopGoose(settings, lambda: AIConfig("", ""), executable=Path("desktop_goose/dist/EveTechGoose.exe").resolve())
g.status.connect(print)
g.wander_status.connect(print)

def wait(seconds):
    end = time.perf_counter()+seconds
    while time.perf_counter()<end:
        app.processEvents()
        time.sleep(.003)

def body():
    candidates = []
    def visit(hwnd, arg):
        if not win32gui.IsWindowVisible(hwnd) or win32process.GetWindowThreadProcessId(hwnd)[1]!=g.process.processId():
            return
        x,y,r,b = win32gui.GetWindowRect(hwnd)
        if win32gui.GetWindowText(hwnd) == "Mod Enabler Warning":
            # Only approve the pinned v0.31 host we started, with our one test mod.
            win32gui.PostMessage(hwnd, 0x111, 6, win32gui.GetDlgItem(hwnd, 6))
        if r-x==192 and b-y==192:
            candidates.append((x+96,y+96))
    win32gui.EnumWindows(visit,None)
    return candidates[0] if candidates else None

def travel(x, y, seconds, arc=0, fling=False):
    a,b = win32api.GetCursorPos()
    start = time.perf_counter()
    while True:
        u = min(1,(time.perf_counter()-start)/seconds)
        t = u if fling else .5-.5*math.cos(math.pi*u)
        win32api.SetCursorPos((round(a+(cx+x-a)*t),round(b+(cy+y-b)*t+arc*math.sin(math.pi*t))))
        if u>=1:
            break
        wait(.006)

timer = ctypes.windll.winmm
timer.timeBeginPeriod(1)
record = None
pressed = False
try:
    g.refresh()
    for i in range(300):
        wait(.06)
        pos = body()
        if pos and 60<pos[0]<2*cx-60 and 35<pos[1]<2*cy-35:
            break
    else:
        raise RuntimeError(("No visible goose",pos))
    print("Drag start",pos)
    win32api.SetCursorPos(pos)
    wait(.015)
    win32api.mouse_event(2,0,0,0,0)
    pressed = True
    wait(.08)
    travel(-153,46,.68)
    wait(.2)
    assert win32gui.GetForegroundWindow() == int(panel.winId()) or win32gui.IsWindowVisible(int(panel.winId()))
    record = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(),"-hide_banner","-loglevel","error",
        "-f","gdigrab","-framerate","60","-draw_mouse","1","-offset_x",str(cx-320),"-offset_y",str(cy-180),
        "-video_size","640x360","-i","desktop","-an","-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p",
        "-crf","14","-movflags","+faststart","-y","drag.mp4"],stdin=subprocess.PIPE)
    wait(.95)
    travel(177,-37,1.2,-55)
    travel(-173,25,.55,25)
    travel(199,58,.36,-78)
    travel(-184,-64,.47,51)
    travel(-138,75,.39)
    travel(160,-68,.63)
    travel(153,67,.24)
    travel(-160,15,.39,-56)
    travel(42,18,.8,42)
    wait(.23)
    win32api.mouse_event(4,0,0,0,0)
    pressed=False
    wait(.12)
    drop=body()
    print("Drag end",drop)
    assert drop and math.dist(drop,(cx+42,cy+18))<32, "Goose did not follow pointer"
    wait(.35)
    win32api.SetCursorPos(body())
    wait(.015)
    win32api.mouse_event(2,0,0,0,0)
    pressed=True
    wait(.06)
    travel(-180,-23,.62)
    wait(.19)
    travel(44,-23,.28,fling=True)
    win32api.mouse_event(4,0,0,0,0)
    pressed=False
    wait(.05)
    early = body()
    wait(.22)
    late = body()
    print("Released at", (cx+44,cy-23), "coast", early, late)
    travel(295,164,.3)
    wait(.55)
    assert early and late and late[0] > early[0]+20, "No inertia after release"
finally:
    if pressed:
        win32api.mouse_event(4,0,0,0,0)
    if record:
        record.communicate(b'q',timeout=12)
    g.shutdown()
    timer.timeEndPeriod(1)
assert record.returncode == 0 and Path("drag.mp4").stat().st_size > 10000
