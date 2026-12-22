import ctypes as c, time
from ctypes import wintypes as w
from pathlib import Path
from PySide6.QtWidgets import QApplication, QWidget
from evetech.goose_install import install_goose
from evetech.desktop_goose import DesktopGoose, AIConfig
from PIL import ImageGrab
class Under(QWidget):
    count=0
    def mousePressEvent(self,event):
        self.count+=1
        print("Underneath received press",event.position())
app=QApplication([])
u=c.windll.user32
under=Under()
under.setWindowTitle("Foreground document")
under.setStyleSheet("background:#191919")
under.showMaximized()
under.activateWindow()
# Only the three runtime files SHA-256 matched to our verified official ZIP.
import hashlib, urllib.request, os
stock=Path(os.environ['RUNNER_TEMP'])/'stock'
for name,expected in {
    "GooseDesktop.exe":"943fd1ea44266c5d7fa02f2b292db095a4e6ba8027a1f6c73fd60d1165e63aff",
    "GooseModdingAPI.dll":"efa31df7ab1394092395365805f913dd023cdcd21796603f133641524fb9ad79",
    "Assets/Sound/NotEmbedded/Honk1.mp3":"56a240ddfbb494a6cb5c02a1271b5cc9a79217c53b481d9d3240b4973808d65b",
}.items():
    url='https://raw.githubusercontent.com/NguyAnhQuan/DesktopGoose/a50eaa175e6b48d7b421368358d7d60e358cc453/'+name
    data=urllib.request.urlopen(url,timeout=15).read(500000)
    if hashlib.sha256(data).hexdigest()!=expected: raise ValueError(name)
    dest=stock/name
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(data)

print("Verified original desktop goose")
goose=DesktopGoose({'desktop_goose_folder':str(stock),'desktop_goose_enabled':'1','desktop_goose_debug_always_show':'1','touch_keyboard_enabled':'0'},lambda:AIConfig('','',''),executable=Path('test-input/EveTechGoose.exe').resolve())
goose.status.connect(print)
def wait(ms):
    limit=time.monotonic()+ms/1000
    while time.monotonic()<limit:
        app.processEvents()
        time.sleep(.007)
def windows():
    rows=[]
    @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def visit(h,_):
        pid=w.DWORD()
        u.GetWindowThreadProcessId(h,c.byref(pid))
        if pid.value and pid.value==goose.process.processId() and u.IsWindowVisible(h):
            r=w.RECT()
            title=c.create_unicode_buffer(120)
            u.GetWindowTextW(h,title,120)
            u.GetWindowRect(h,c.byref(r))
            rows.append((h,title.value,r.left,r.top,r.right-r.left,r.bottom-r.top))
        return True
    u.EnumWindows(visit,0)
    return rows
def ready():
    for h,t,*_ in windows():
        if t=='Mod Enabler Warning':
            u.PostMessageW(h,0x111,6,0)
    return goose._ready
def until(fn,timeout=10):
    start=time.monotonic()
    while time.monotonic()-start<timeout:
        wait(40)
        val=fn()
        if val: return val
    raise RuntimeError(str(fn)+str(windows()))
def point():
    for h,title,x,y,width,height in windows():
        if width==height==192 and 55<x+96<u.GetSystemMetrics(0)-55 and 60<y+96<u.GetSystemMetrics(1)-80:
            return x+96,y+96
def chat():
    return next((r for r in windows() if r[1]=='EveTech · Ask Goose'),None)
def click(x,y):
    u.SetCursorPos(x,y)
    u.mouse_event(2,0,0,0,0)
    u.mouse_event(4,0,0,0,0)
    wait(450)
try:
    goose.refresh()
    until(ready,45)
    under.activateWindow()
    u.SetForegroundWindow(int(under.winId()))
    wait(250)
    goose.preview(int(under.winId()))
    wait(850)
    x,y=until(point)
    print("Original visible",windows())
    im=ImageGrab.grab(include_layered_windows=True)
    assert max(min(px[:3]) for px in im.crop((x-18,y-15,x+19,y+16)).getdata())>208
    click(*until(point))
    _,_,left,top,_,_=until(chat)
    assert not under.count
    print("PASS: original goose opened chat on a direct tap over a document")
    wait(400)
    click(left+315,top+36)
    until(lambda: not chat())
    wait(400)
    x,y=until(point)
    dx=145 if x< u.GetSystemMetrics(0)//2 else -145
    u.SetCursorPos(x,y)
    u.mouse_event(2,0,0,0,0)
    wait(60)
    for i in range(1,11):
        u.SetCursorPos(x+dx*i//10,y)
        wait(22)
    wait(170)
    after=point()
    u.mouse_event(4,0,0,0,0)
    wait(400)
    print("Drag",(x,y),after,windows())
    assert after and abs(after[0]-(x+dx))<30 and not chat() and not under.count
    print("PASS: drag on actual goose after dismissing chat")
    click(x,y)
    assert under.count==1
    print("PASS: previous location went to foreground app")
finally:
    goose.shutdown()
